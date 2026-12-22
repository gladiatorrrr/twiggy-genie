"""GET /api/orders/{id}/events: live order status as server-sent events."""

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models import Order
from app.services import order_events

NOON = datetime(2026, 1, 1, 6, 30, tzinfo=UTC)


def parse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.splitlines() if not line.startswith(":")
        )
        if "event" in fields:
            events.append((fields["event"], json.loads(fields["data"])))
    return events


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(settings, "order_events_seconds", 0.3)
    monkeypatch.setattr(settings, "order_events_poll_seconds", 0.02)


@pytest.fixture
def placed(client, eval_user, add, freeze):
    """An eval user's order (real-time speed) of D0001, placed at NOON."""
    headers = eval_user()
    freeze(NOON)
    assert add(headers, "D0001").status_code == 200
    preview = client.post("/api/orders/preview", headers=headers).json()
    order = client.post(
        "/api/orders", json={"confirmation_id": preview["confirmation_id"]}, headers=headers
    ).json()
    return headers, order["id"]


def stream(client, headers, order_id) -> tuple[object, str]:
    with client.stream("GET", f"/api/orders/{order_id}/events", headers=headers) as response:
        return response, response.read().decode()


def test_the_current_status_comes_first_then_reconnect(client, placed):
    headers, order_id = placed
    response, text = stream(client, headers, order_id)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse(text)
    assert [name for name, _ in events] == ["status", "end"]  # unchanged: sent once
    assert events[0][1]["status"] == "PLACED" and events[0][1]["id"] == order_id
    assert [step["status"] for step in events[0][1]["timeline"]][-1] == "DELIVERED"
    assert events[1][1] == {"reason": "reconnect", "status": "PLACED"}
    assert "id: PLACED" in text


def test_every_change_is_sent_until_delivered(client, placed, monkeypatch):
    headers, order_id = placed
    moments = iter(NOON + timedelta(minutes=m) for m in range(1, 300))
    now = [NOON]
    monkeypatch.setattr("app.core.clock.now", lambda: now[0])
    real_read = order_events.read

    def read_later(*args):
        now[0] = next(moments)  # a minute passes between polls
        return real_read(*args)

    monkeypatch.setattr(order_events, "read", read_later)
    monkeypatch.setattr(settings, "order_events_seconds", 30)
    events = parse(stream(client, headers, order_id)[1])
    statuses = [data["status"] for name, data in events if name == "status"]
    assert statuses == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert events[-1] == ("end", {"reason": "final", "status": "DELIVERED"})


def test_a_cancellation_elsewhere_is_seen(client, placed, monkeypatch):
    headers, order_id = placed
    real_read = order_events.read

    def cancel_then_read(*args):
        with SessionLocal() as db:
            db.get(Order, uuid.UUID(order_id)).cancelled_at = NOON
            db.commit()
        return real_read(*args)

    monkeypatch.setattr(order_events, "read", cancel_then_read)
    events = parse(stream(client, headers, order_id)[1])
    assert [data["status"] for _, data in events] == ["PLACED", "CANCELLED", "CANCELLED"]
    assert events[-1] == ("end", {"reason": "final", "status": "CANCELLED"})


def test_a_finished_order_sends_one_event_and_ends(client, placed, freeze):
    headers, order_id = placed
    freeze(NOON + timedelta(hours=3))
    events = parse(stream(client, headers, order_id)[1])
    assert [(name, data["status"]) for name, data in events] == [
        ("status", "DELIVERED"), ("end", "DELIVERED")
    ]  # fmt: skip


def test_quiet_streams_send_pings(client, placed, monkeypatch):
    monkeypatch.setattr(settings, "order_events_ping_seconds", 0.1)
    headers, order_id = placed
    assert ": ping" in stream(client, headers, order_id)[1]


def test_only_the_owner_can_watch(client, placed, eval_user):
    _, order_id = placed
    response = client.get(f"/api/orders/{order_id}/events", headers=eval_user())
    assert response.status_code == 404 and response.json()["code"] == "ORDER_NOT_FOUND"
    assert client.get(f"/api/orders/{order_id}/events").status_code == 401
    assert client.get(f"/api/orders/{uuid.uuid4()}/events", headers=eval_user()).status_code == 404
