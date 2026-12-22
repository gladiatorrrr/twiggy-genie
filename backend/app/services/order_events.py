"""A live view of one order, for GET /api/orders/{id}/events.

Status comes from the clock (see core/order_status.py), so nothing pushes changes. The stream reads
the order again every few seconds, sooner when the next step is due, and sends an event when the
status changes. It also sees a cancellation made elsewhere. Each stream ends after
order_events_seconds, under Vercel's function limit; the client then reconnects and gets the
current state at once. It ends for good when the order is delivered or cancelled.
"""

import time
import uuid
from collections.abc import AsyncIterator

import anyio
from anyio import to_thread

from app.config import settings
from app.core import clock
from app.core.order_status import OrderStatus
from app.core.sse import PING, sse
from app.db import SessionLocal
from app.models import User
from app.schemas.order import TrackResponse
from app.services.orders import track_order

FINAL = {OrderStatus.DELIVERED, OrderStatus.CANCELLED}


def read(user_id: uuid.UUID, order_id: uuid.UUID) -> TrackResponse:
    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user is not None
        return track_order(db, user, order_id)


def seconds_to_next_step(order: TrackResponse) -> float | None:
    upcoming = [step.at for step in order.timeline if not step.reached]
    return (min(upcoming) - clock.now()).total_seconds() if upcoming else None


async def order_events(
    user_id: uuid.UUID, order_id: uuid.UUID, first: TrackResponse
) -> AsyncIterator[str]:
    """first was read before the response started, so a wrong id is a plain 404, not a stream."""
    started = last_write = time.monotonic()
    order, sent = first, None
    while True:
        if order.status != sent:
            sent = order.status
            last_write = time.monotonic()
            yield sse("status", order.model_dump(mode="json"), event_id=order.status)
        if order.status in FINAL:
            yield sse("end", {"reason": "final", "status": order.status})
            return
        left = settings.order_events_seconds - (time.monotonic() - started)
        if left <= 0:
            yield sse("end", {"reason": "reconnect", "status": order.status})
            return
        if time.monotonic() - last_write >= settings.order_events_ping_seconds:
            last_write = time.monotonic()
            yield PING
        pause = min(settings.order_events_poll_seconds, left)
        due = seconds_to_next_step(order)
        if due is not None:
            pause = min(pause, max(due, 0) + 0.2)  # just after the next step is reached
        await anyio.sleep(max(pause, 0.05))
        order = await to_thread.run_sync(read, user_id, order_id)
