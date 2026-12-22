import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DbSession
from app.core.sse import STREAM_HEADERS
from app.schemas.order import (
    OrderResponse,
    PlaceOrder,
    PreviewRequest,
    PreviewResponse,
    TrackResponse,
)
from app.services import orders
from app.services.order_events import order_events

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
def preview(
    user: CurrentUser, db: DbSession, options: PreviewRequest | None = None
) -> PreviewResponse:
    """The body is optional: {"extra_allergens": [...], "extra_diet": "..."} only tighten."""
    return orders.preview_order(db, user, options.extra() if options else None)


@router.post("", status_code=201)
def place(data: PlaceOrder, user: CurrentUser, db: DbSession) -> OrderResponse:
    return orders.place_order(db, user, data)


@router.get("")
def list_all(
    user: CurrentUser, db: DbSession, limit: Annotated[int, Query(ge=1, le=50)] = 10
) -> list[OrderResponse]:
    return orders.list_orders(db, user, limit)


@router.get("/{order_id}")
def track(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> TrackResponse:
    return orders.track_order(db, user, order_id)


@router.get(
    "/{order_id}/events",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Server-sent events"}},
)
def events(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> StreamingResponse:
    """Live status. Events: status (the full order, sent on connect and on every change) and
    end (reason "final" when delivered or cancelled, or "reconnect": open the stream again).
    """
    first = orders.track_order(db, user, order_id)  # another user's order: a plain 404
    return StreamingResponse(
        order_events(user.id, order_id, first), media_type="text/event-stream",
        headers=STREAM_HEADERS,
    )  # fmt: skip


@router.post("/{order_id}/cancel")
def cancel(order_id: uuid.UUID, user: CurrentUser, db: DbSession) -> OrderResponse:
    return orders.cancel_order(db, user, order_id)
