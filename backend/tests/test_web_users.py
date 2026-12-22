"""Guest accounts ("Try instantly") and the simulator speed for each kind of user."""

from datetime import UTC, datetime, timedelta

import pytest

from app.config import settings

NOON = datetime(2026, 1, 1, 6, 30, tzinfo=UTC)
GUEST = {"diet": "veg", "allergens": ["peanut", "kiwi"], "city": "Bengaluru", "budget": 450}


@pytest.fixture
def guest(client):
    def create(**overrides) -> dict[str, str]:
        response = client.post("/api/auth/guest", json=GUEST | overrides)
        assert response.status_code == 201, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return create


@pytest.fixture
def order_at(client, add, freeze):
    """Place one D0001 (Bengaluru) at NOON and return a function that reads its status."""

    def place(headers: dict) -> callable:
        freeze(NOON)
        assert add(headers, "D0001").status_code == 200
        confirmation = client.post("/api/orders/preview", headers=headers).json()
        response = client.post(
            "/api/orders", json={"confirmation_id": confirmation["confirmation_id"]},
            headers=headers,
        )  # fmt: skip
        assert response.status_code == 201, response.text
        order_id = response.json()["id"]

        def status(minutes: float) -> str:
            freeze(NOON + timedelta(minutes=minutes))
            return client.get(f"/api/orders/{order_id}", headers=headers).json()["status"]

        return status

    return place


def test_a_guest_gets_a_fresh_account_with_that_profile(client, guest):
    first, second = guest(), guest()
    me = client.get("/api/me", headers=first).json()
    assert me["is_guest"] is True and me["is_eval_user"] is False
    assert (me["diet"], me["city"], me["default_budget"]) == ("veg", "Bengaluru", 450)
    assert me["allergens"] == ["peanut"] and me["other_allergens"] == ["kiwi"]
    assert client.get("/api/me", headers=second).json()["id"] != me["id"]


def test_a_guest_starts_with_an_empty_cart_and_no_orders(client, guest, add):
    first = guest()
    assert add(first, "D0001").status_code == 200
    second = guest()
    assert client.get("/api/cart", headers=second).json()["items"] == []
    assert client.get("/api/orders", headers=second).json() == []


def test_guest_input_is_validated(client):
    assert client.post("/api/auth/guest", json=GUEST | {"city": "Atlantis"}).status_code == 422
    assert client.post("/api/auth/guest", json=GUEST | {"diet": "keto"}).status_code == 422
    assert client.post("/api/auth/guest", json=GUEST | {"budget": 0}).status_code == 422


def test_guest_creation_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.time.time", lambda: 1_000_000.0)
    statuses = [client.post("/api/auth/guest", json=GUEST).status_code for _ in range(6)]
    assert statuses == [201] * 5 + [429]


def test_eval_users_keep_real_time(eval_user, order_at):
    status = order_at(eval_user())
    assert status(1) == "ACCEPTED"  # speed 1: accepted after one minute
    assert status(2) == "PREPARING"


def test_web_users_see_the_order_move_ten_times_faster(signup, order_at):
    status = order_at(signup(city="Bengaluru"))
    assert status(0.05) == "PLACED"
    assert status(0.15) == "ACCEPTED"  # ten simulated minutes in each real one
    assert status(1) == "OUT_FOR_DELIVERY"  # D0001 takes ten minutes to cook
    assert status(10) == "DELIVERED"


def test_guests_get_the_web_speed(guest, order_at):
    assert order_at(guest())(1) == "OUT_FOR_DELIVERY"


def test_the_speed_is_fixed_when_the_order_is_placed(signup, order_at, monkeypatch):
    status = order_at(signup(city="Bengaluru"))
    monkeypatch.setattr(settings, "simulator_speed_web", 1)  # does not move the placed order
    assert status(1) == "OUT_FOR_DELIVERY"
