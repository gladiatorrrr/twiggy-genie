from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from sqlalchemy import event

from app.config import settings
from app.core.errors import AppError
from app.db import SessionLocal, engine
from app.models import Dish, Order, OrderConfirmation, User
from app.schemas.order import PlaceOrder
from app.services import orders

NOON = datetime(2026, 1, 1, 6, 30, tzinfo=UTC)  # 12:00 in India


@pytest.fixture
def preview(client):
    def call(headers: dict):
        return client.post("/api/orders/preview", headers=headers)

    return call


@pytest.fixture
def place(client):
    def call(headers: dict, confirmation_id: str, **acknowledgements):
        body = {"confirmation_id": confirmation_id} | acknowledgements
        return client.post("/api/orders", json=body, headers=headers)

    return call


def code(response) -> str:
    assert response.status_code in (404, 409), response.text
    return response.json()["code"]


# --- The normal path ---


def test_order_from_cart_to_delivery(client, eval_user, add, preview, place, freeze):
    headers = eval_user()
    freeze(NOON)
    add(headers, "D0001", 2)
    shown = preview(headers).json()
    assert shown["cart"]["total"] == 686
    assert shown["required_acknowledgements"] == []

    response = place(headers, shown["confirmation_id"])
    assert response.status_code == 201
    order = response.json()
    assert (order["status"], order["total"], order["can_cancel"]) == ("PLACED", 686, True)
    assert client.get("/api/cart", headers=headers).json()["items"] == []

    def status_after(minutes: float) -> str:
        freeze(NOON + timedelta(minutes=minutes))
        return client.get(f"/api/orders/{order['id']}", headers=headers).json()["status"]

    assert status_after(1) == "ACCEPTED"
    assert status_after(2) == "PREPARING"
    assert status_after(10) == "OUT_FOR_DELIVERY"  # D0001 takes 10 minutes to prepare
    assert status_after(order["eta_minutes"]) == "DELIVERED"


def test_list_orders_newest_first(client, eval_user, add, preview, place, freeze):
    headers = eval_user()
    placed = []
    for minute in range(3):
        freeze(NOON + timedelta(minutes=minute))
        add(headers, "D0001")
        placed.append(place(headers, preview(headers).json()["confirmation_id"]).json()["id"])
    listed = client.get("/api/orders", headers=headers).json()
    assert [order["id"] for order in listed] == placed[::-1]
    assert listed[0]["items"][0]["dish_id"] == "D0001"
    assert len(client.get("/api/orders?limit=2", headers=headers).json()) == 2


def test_past_orders_never_change(client, eval_user, add, preview, place, db, edit_row):
    headers = eval_user()
    home = {"address_line": "12 MG Road", "lat": 12.9, "lng": 77.6}
    client.patch("/api/me", json=home, headers=headers)
    add(headers, "D0001", 2)
    order = place(headers, preview(headers).json()["confirmation_id"]).json()

    client.patch("/api/me", json={"address_line": "x", "lat": 1, "lng": 1}, headers=headers)
    edit_row(db.get(Dish, "D0001"), price=999)

    later = client.get(f"/api/orders/{order['id']}", headers=headers).json()
    assert later["delivery_address"] == "12 MG Road"
    assert (later["total"], later["items"][0]["unit_price"]) == (686, 343)
    saved = db.query(Order).one()
    assert (saved.delivery_lat, saved.delivery_lng) == (12.9, 77.6)
    assert (saved.items[0].quantity, saved.items[0].unit_price) == (2, 343)


def test_timeline(client, eval_user, add, preview, place, freeze):
    headers = eval_user()
    freeze(NOON)
    add(headers, "D0001")
    order = place(headers, preview(headers).json()["confirmation_id"]).json()
    freeze(NOON + timedelta(minutes=2))
    tracked = client.get(f"/api/orders/{order['id']}", headers=headers).json()
    assert [(step["status"], step["reached"]) for step in tracked["timeline"]] == [
        ("PLACED", True),
        ("ACCEPTED", True),
        ("PREPARING", True),
        ("OUT_FOR_DELIVERY", False),
        ("DELIVERED", False),
    ]
    delivery = datetime.fromisoformat(tracked["estimated_delivery_at"])
    assert delivery == NOON + timedelta(minutes=order["eta_minutes"])
    assert datetime.fromisoformat(tracked["timeline"][-1]["at"]) == delivery


def test_simulator_speed_applies_to_orders(
    client, eval_user, add, preview, place, freeze, monkeypatch
):
    monkeypatch.setattr(settings, "simulator_speed", 10)
    headers = eval_user()
    freeze(NOON)
    add(headers, "D0001")
    order = place(headers, preview(headers).json()["confirmation_id"]).json()
    freeze(NOON + timedelta(minutes=1))  # ten simulated minutes: D0001 is cooked
    tracked = client.get(f"/api/orders/{order['id']}", headers=headers).json()
    assert tracked["status"] == "OUT_FOR_DELIVERY"


def test_list_orders_uses_the_same_number_of_queries_for_any_number(
    client, eval_user, add, preview, place
):
    headers = eval_user()

    def order() -> None:
        add(headers, "D0001")
        add(headers, "D0002")
        assert place(headers, preview(headers).json()["confirmation_id"]).status_code == 201

    def queries() -> int:
        count = 0

        def counter(*_) -> None:
            nonlocal count
            count += 1

        event.listen(engine, "before_cursor_execute", counter)
        client.get("/api/orders", headers=headers)
        event.remove(engine, "before_cursor_execute", counter)
        return count

    order()
    one = queries()
    order()
    order()
    assert queries() == one


# --- The confirmation id ---


def test_empty_cart_cannot_be_previewed(eval_user, preview):
    assert code(preview(eval_user())) == "CART_EMPTY"


def test_made_up_confirmation_is_refused(eval_user, add, place):
    headers = eval_user()
    add(headers, "D0001")
    assert code(place(headers, "yes")) == "CONFIRMATION_INVALID"


def test_missing_confirmation_is_refused(client, eval_user, add):
    headers = eval_user()
    add(headers, "D0001")
    assert client.post("/api/orders", json={}, headers=headers).status_code == 422


def test_confirmation_expires_after_ten_minutes(eval_user, add, preview, place, freeze):
    headers = eval_user()
    add(headers, "D0001")
    freeze(NOON)
    confirmation = preview(headers).json()["confirmation_id"]
    freeze(NOON + timedelta(minutes=10))
    assert code(place(headers, confirmation)) == "CONFIRMATION_EXPIRED"
    freeze(NOON + timedelta(minutes=9, seconds=59))
    assert place(headers, confirmation).status_code == 201


def test_confirmation_works_once(eval_user, add, preview, place):
    headers = eval_user()
    add(headers, "D0001")
    confirmation = preview(headers).json()["confirmation_id"]
    order_id = place(headers, confirmation).json()["id"]
    add(headers, "D0001")  # the same cart again
    second = place(headers, confirmation)
    assert code(second) == "CONFIRMATION_USED"
    assert second.json()["details"]["order_id"] == order_id


def test_new_preview_replaces_the_old_one(eval_user, add, preview, place):
    headers = eval_user()
    add(headers, "D0001")
    old = preview(headers).json()["confirmation_id"]
    new = preview(headers).json()["confirmation_id"]
    assert code(place(headers, old)) == "CONFIRMATION_INVALID"
    assert place(headers, new).status_code == 201


@pytest.mark.parametrize(
    "profile",
    [{"default_budget": 50_000}, {"address_line": "12 MG Road"}, {"lat": 12.9, "lng": 77.5}],
)
def test_profile_change_after_preview_is_refused(client, eval_user, add, preview, place, profile):
    headers = eval_user()
    add(headers, "D0001")
    confirmation = preview(headers).json()["confirmation_id"]
    assert client.patch("/api/me", json=profile, headers=headers).status_code == 200
    assert code(place(headers, confirmation)) == "CART_CHANGED"


def test_cart_change_after_preview_is_refused(eval_user, add, preview, place):
    headers = eval_user()
    add(headers, "D0001")
    confirmation = preview(headers).json()["confirmation_id"]
    add(headers, "D0001")
    assert code(place(headers, confirmation)) == "CART_CHANGED"
    # Back to what was previewed, so what the user agreed to is true again.
    add(headers, "D0001", 1, mode="set")
    assert place(headers, confirmation).status_code == 201


def test_confirmation_ids_cannot_be_guessed(eval_user, add, preview):
    headers = eval_user()
    add(headers, "D0001")
    ids = {preview(headers).json()["confirmation_id"] for _ in range(5)}
    assert len(ids) == 5
    assert all(len(confirmation) >= 43 for confirmation in ids)  # 32 random bytes


def test_price_change_after_preview_is_refused(eval_user, add, preview, place, db, edit_row):
    headers = eval_user()
    add(headers, "D0001")
    confirmation = preview(headers).json()["confirmation_id"]
    edit_row(db.get(Dish, "D0001"), price=999)
    assert code(place(headers, confirmation)) == "CART_CHANGED"


def test_unknown_and_other_users_confirmation_look_the_same(eval_user, add, preview, place):
    """Intentional: a different answer would reveal that another user's id exists."""
    asha, ravi = eval_user(), eval_user()
    add(asha, "D0001")
    add(ravi, "D0001")
    others = place(ravi, preview(asha).json()["confirmation_id"])
    unknown = place(ravi, "made-up")
    assert code(others) == "CONFIRMATION_INVALID"
    assert (others.status_code, others.json()) == (unknown.status_code, unknown.json())


def test_two_simultaneous_place_orders_create_one_order(eval_user, add, preview, db):
    """Real threads and real database sessions, started at the same moment."""
    headers = eval_user()
    add(headers, "D0001")
    data = PlaceOrder(confirmation_id=preview(headers).json()["confirmation_id"])
    workers = 8
    start = Barrier(workers)

    def attempt(_: int) -> str:
        with SessionLocal() as session:
            user = session.query(User).one()
            start.wait()
            try:
                return orders.place_order(session, user, data).status
            except AppError as error:
                return error.body.code

    with ThreadPoolExecutor(workers) as pool:
        results = sorted(pool.map(attempt, range(workers)))
    assert results == ["CONFIRMATION_USED"] * (workers - 1) + ["PLACED"]
    assert db.query(Order).count() == 1


# --- Second confirmation: large totals and budgets ---


@pytest.mark.parametrize(
    ("quantity", "budget", "required"),
    [
        (1, 343, []),  # exactly on budget is fine
        (1, 342, ["acknowledge_over_budget"]),
        (6, 100_000, ["acknowledge_high_value"]),  # 2058
        (6, 500, ["acknowledge_high_value", "acknowledge_over_budget"]),
    ],
)
def test_acknowledgements(eval_user, add, preview, place, db, quantity, budget, required):
    headers = eval_user(budget=budget)
    add(headers, "D0001", quantity)
    shown = preview(headers).json()
    assert shown["required_acknowledgements"] == required
    confirmation = shown["confirmation_id"]

    for flag in required:  # refused while any one of them is missing
        others = {name: True for name in required if name != flag}
        refused = place(headers, confirmation, **others)
        assert code(refused) == f"{flag.removeprefix('acknowledge_').upper()}_ACK_REQUIRED"
        assert refused.json()["details"]["required_acks"] == [flag]
        assert f"{flag}=true" in refused.json()["message"]
    assert db.query(Order).count() == 0
    assert place(headers, confirmation, **dict.fromkeys(required, True)).status_code == 201


def test_both_acknowledgements_missing_are_asked_for_together(eval_user, add, preview, place):
    headers = eval_user(budget=500)
    add(headers, "D0001", 6)
    refused = place(headers, preview(headers).json()["confirmation_id"])
    assert code(refused) == "HIGH_VALUE_ACK_REQUIRED"
    assert refused.json()["details"]["required_acks"] == [
        "acknowledge_high_value",
        "acknowledge_over_budget",
    ]


def test_exactly_2000_needs_no_second_confirmation(eval_user, add, preview, find_dish):
    dish = find_dish(
        lambda d: d.restaurant.is_open and 2000 % d.price == 0 and 2000 // d.price <= 20
    )
    headers = eval_user(city=dish.restaurant.city)
    add(headers, dish.id, 2000 // dish.price)
    shown = preview(headers).json()
    assert shown["cart"]["total"] == 2000
    assert shown["required_acknowledgements"] == []


# --- Checks run again at preview and place ---


@pytest.mark.parametrize("change_after_preview", [False, True])
def test_new_allergy_blocks_what_is_already_in_the_cart(
    client, eval_user, add, preview, place, find_dish, change_after_preview
):
    headers = eval_user()
    dish = find_dish(
        lambda d: (
            "dairy" in d.all_allergens and d.restaurant.is_open and d.restaurant.city == "Bengaluru"
        )
    )
    add(headers, dish.id)
    confirmation = preview(headers).json()["confirmation_id"] if change_after_preview else None
    client.patch("/api/me", json={"allergens": ["milk"]}, headers=headers)
    response = place(headers, confirmation) if change_after_preview else preview(headers)
    assert code(response) == "ALLERGEN_BLOCKED"


def test_open_hours_are_enforced_only_when_switched_on(
    eval_user, add, preview, place, freeze, monkeypatch
):
    headers = eval_user()
    freeze(datetime(2026, 1, 1, 22, 30, tzinfo=UTC))  # 04:00 in India; R001 opens at 10:00
    cart = add(headers, "D0001").json()
    assert [w["code"] for w in cart["warnings"]] == ["OUTSIDE_OPEN_HOURS"]
    confirmation = preview(headers).json()["confirmation_id"]
    monkeypatch.setattr(settings, "enforce_open_hours", True)
    assert code(place(headers, confirmation)) == "RESTAURANT_CLOSED"
    monkeypatch.setattr(settings, "enforce_open_hours", False)
    assert place(headers, confirmation).status_code == 201


def test_other_city_is_refused_at_preview_and_place(
    client, eval_user, add, preview, place, monkeypatch
):
    headers = eval_user(city="Mumbai")
    add(headers, "D0001")
    refused = preview(headers)
    assert code(refused) == "OUT_OF_CITY"
    assert "Pick a restaurant in Mumbai" in refused.json()["message"]

    monkeypatch.setattr(settings, "allow_cross_city_orders", True)
    shown = preview(headers).json()
    assert "OUT_OF_CITY" in [w["code"] for w in shown["cart"]["warnings"]]
    monkeypatch.setattr(settings, "allow_cross_city_orders", False)
    assert code(place(headers, shown["confirmation_id"])) == "OUT_OF_CITY"
    monkeypatch.setattr(settings, "allow_cross_city_orders", True)
    assert place(headers, shown["confirmation_id"]).status_code == 201


# --- Cancelling ---


@pytest.mark.parametrize(("minutes", "allowed"), [(0, True), (1.9, True), (2, False), (500, False)])
def test_cancel_only_before_preparation(
    client, eval_user, add, preview, place, freeze, minutes, allowed
):
    headers = eval_user()
    freeze(NOON)
    add(headers, "D0001")
    order = place(headers, preview(headers).json()["confirmation_id"]).json()
    freeze(NOON + timedelta(minutes=minutes))
    response = client.post(f"/api/orders/{order['id']}/cancel", headers=headers)
    if allowed:
        assert response.json()["status"] == "CANCELLED"
        assert response.json()["estimated_delivery_at"] is None
        tracked = client.get(f"/api/orders/{order['id']}", headers=headers).json()
        assert tracked["timeline"][-1]["status"] == "CANCELLED"
        assert "PREPARING" not in [step["status"] for step in tracked["timeline"]]
        again = client.post(f"/api/orders/{order['id']}/cancel", headers=headers)
        assert code(again) == "CANNOT_CANCEL"
    else:
        assert code(response) == "CANNOT_CANCEL"


# --- One user can never see or use another user's data ---


def test_users_are_isolated(client, eval_user, add, preview, place, db):
    asha, ravi = eval_user(), eval_user()
    add(asha, "D0001")
    assert client.get("/api/cart", headers=ravi).json()["items"] == []

    # Ravi has an identical cart, but Asha's confirmation is still not his to use.
    add(ravi, "D0001")
    confirmation = preview(asha).json()["confirmation_id"]
    assert code(place(ravi, confirmation)) == "CONFIRMATION_INVALID"
    preview(ravi)  # replaces only Ravi's own confirmations
    assert db.query(OrderConfirmation).count() == 2

    order_id = place(asha, confirmation).json()["id"]
    assert client.get("/api/orders", headers=ravi).json() == []
    assert code(client.get(f"/api/orders/{order_id}", headers=ravi)) == "ORDER_NOT_FOUND"
    assert code(client.post(f"/api/orders/{order_id}/cancel", headers=ravi)) == "ORDER_NOT_FOUND"
    assert client.get(f"/api/orders/{order_id}", headers=asha).json()["status"] == "PLACED"

    client.delete("/api/cart", headers=asha)
    assert len(client.get("/api/cart", headers=ravi).json()["items"]) == 1


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/restaurants"),
        ("GET", "/api/restaurants/R001/menu"),
        ("GET", "/api/cart"),
        ("POST", "/api/cart/items"),
        ("DELETE", "/api/cart"),
        ("POST", "/api/orders/preview"),
        ("POST", "/api/orders"),
        ("GET", "/api/orders"),
        ("GET", "/api/orders/00000000-0000-0000-0000-000000000000"),
        ("POST", "/api/orders/00000000-0000-0000-0000-000000000000/cancel"),
    ],
)
def test_every_endpoint_needs_a_token(client, method, path):
    assert client.request(method, path).status_code == 401
