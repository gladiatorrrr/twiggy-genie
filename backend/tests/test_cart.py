import pytest

from app.config import settings
from app.models import Dish, Restaurant


def error(response) -> dict:
    assert response.status_code in (404, 409), response.text
    return response.json()


def bengaluru(dish: Dish) -> bool:
    return dish.restaurant.city == "Bengaluru" and dish.restaurant.is_open


def test_add_then_add_more(client, eval_user, add):
    headers = eval_user()
    add(headers, "D0001")
    cart = add(headers, "D0001", 2).json()
    assert cart["items"][0]["quantity"] == 3
    assert cart["total"] == 3 * 343
    assert client.get("/api/cart", headers=headers).json() == cart


def test_set_replaces_the_quantity(eval_user, add):
    headers = eval_user()
    add(headers, "D0001", 5)
    assert add(headers, "D0001", 2, mode="set").json()["items"][0]["quantity"] == 2


def test_set_zero_removes_a_line(client, eval_user, add):
    headers = eval_user()
    add(headers, "D0001")
    add(headers, "D0002")
    cart = add(headers, "D0001", 0, mode="set").json()
    assert [line["dish"]["id"] for line in cart["items"]] == ["D0002"]
    cart = add(headers, "D0002", 0, mode="set").json()
    assert (cart["restaurant"], cart["items"], cart["total"]) == (None, [], 0)
    assert add(headers, "D0002", 0, mode="set").status_code == 200  # already gone: still fine


def test_eta_uses_the_slowest_dish(eval_user, add, db):
    headers = eval_user()
    for dish_id in ("D0001", "D0002", "D0003"):
        cart = add(headers, dish_id).json()
    assert cart["eta_minutes"] == max(line["dish"]["eta_minutes"] for line in cart["items"])


def test_eta_settings_change_the_eta(client, eval_user, add, monkeypatch):
    headers = eval_user()
    normal = add(headers, "D0001").json()["eta_minutes"]
    monkeypatch.setattr(settings, "eta_speed_kmh", 5)
    slow = client.get("/api/cart", headers=headers).json()
    assert slow["eta_minutes"] > normal
    assert slow["items"][0]["dish"]["eta_minutes"] == slow["eta_minutes"]


@pytest.mark.parametrize(
    "body",
    [
        {"dish_id": "D0001", "quantity": 0},
        {"dish_id": "D0001", "quantity": -1},
        {"dish_id": "D0001", "quantity": 21},
        {"dish_id": "D0001", "mode": "subtract"},
        {"dish_id": "D0001\x00"},
        {},
    ],
)
def test_bad_input(client, eval_user, body):
    assert client.post("/api/cart/items", json=body, headers=eval_user()).status_code == 422


def test_quantity_limit_counts_what_is_already_there(client, eval_user, add):
    headers = eval_user()
    add(headers, "D0001", 15)
    assert error(add(headers, "D0001", 6))["code"] == "QUANTITY_LIMIT"
    assert client.get("/api/cart", headers=headers).json()["items"][0]["quantity"] == 15


def test_unknown_dish(eval_user, add):
    assert error(add(eval_user(), "D9999"))["code"] == "DISH_NOT_FOUND"


def test_cart_shows_budget_and_high_value(client, eval_user, add):
    headers = eval_user(budget=343)
    cart = add(headers, "D0001").json()
    assert (cart["default_budget"], cart["over_budget"], cart["high_value"]) == (343, False, False)
    cart = add(headers, "D0001", 6, mode="set").json()  # 2058
    assert (cart["over_budget"], cart["high_value"]) == (True, True)
    cart = client.delete("/api/cart", headers=headers).json()
    assert (cart["default_budget"], cart["over_budget"], cart["high_value"]) == (343, False, False)


def test_cart_warns_about_allergies_and_tags(eval_user, add):
    cart = add(eval_user(allergens=["Kiwi"]), "D0001").json()
    warning = next(w for w in cart["warnings"] if w["code"] == "UNVERIFIED_ALLERGENS")
    assert "kiwi" in warning["message"]
    assert "restaurant tags" in cart["allergen_note"]


def test_address_cannot_be_set_through_the_cart(client, eval_user):
    headers = eval_user()
    body = {"dish_id": "D0001", "address_line": "12 Evil Street", "lat": 1, "lng": 1}
    assert client.post("/api/cart/items", json=body, headers=headers).status_code == 200
    preview = client.post("/api/orders/preview", json=body, headers=headers).json()
    assert preview["delivery_address"] == "City centre, Bengaluru"
    place = body | {"confirmation_id": preview["confirmation_id"]}
    order = client.post("/api/orders", json=place, headers=headers).json()
    assert order["delivery_address"] == "City centre, Bengaluru"


def test_cart_dish_shows_id_variant_and_price(eval_user, add, find_dish):
    dish = find_dish(lambda d: bengaluru(d) and d.variant)
    line = add(eval_user(), dish.id).json()["items"][0]["dish"]
    assert (line["id"], line["variant"], line["price"]) == (dish.id, dish.variant, dish.price)


def test_clear(client, eval_user, add):
    headers = eval_user()
    add(headers, "D0001")
    assert client.delete("/api/cart", headers=headers).json()["items"] == []
    assert client.get("/api/cart", headers=headers).json()["items"] == []


def test_one_restaurant_at_a_time(client, eval_user, add, find_dish):
    headers = eval_user()
    other = find_dish(lambda d: bengaluru(d) and d.restaurant_id != "R001")
    add(headers, "D0001")
    refused = error(add(headers, other.id))
    assert refused["code"] == "DIFFERENT_RESTAURANT"
    assert "replace_cart=true" in refused["message"]
    assert client.get("/api/cart", headers=headers).json()["restaurant"]["id"] == "R001"

    cart = add(headers, other.id, replace_cart=True).json()
    assert [line["dish"]["id"] for line in cart["items"]] == [other.id]


# --- Guardrails ---


@pytest.mark.parametrize(
    "allergen", ["dairy", "egg", "fish", "gluten", "peanut", "shellfish", "soy", "tree_nut"]
)
def test_every_allergen_is_blocked_with_alternatives(client, eval_user, add, find_dish, allergen):
    dish = find_dish(lambda d: d.restaurant.is_open and allergen in d.all_allergens)
    headers = eval_user(allergens=[allergen], city=dish.restaurant.city)
    refused = error(add(headers, dish.id))
    assert refused["code"] == "ALLERGEN_BLOCKED"
    assert allergen in refused["message"]
    assert len(refused["details"]["alternatives"]) == 3
    assert client.get("/api/cart", headers=headers).json()["items"] == []
    for alternative in refused["details"]["alternatives"]:
        assert allergen not in alternative["allergens"]
        assert add(headers, alternative["id"], replace_cart=True).status_code == 200


@pytest.mark.parametrize(
    ("diet", "is_forbidden"),
    [
        ("veg", lambda d: d.veg_type == "egg"),
        ("veg", lambda d: d.veg_type == "nonveg"),
        ("eggetarian", lambda d: d.veg_type == "nonveg"),
        ("jain", lambda d: d.veg_type == "veg" and not d.jain_friendly),
    ],
)
def test_diet_is_enforced_with_alternatives(eval_user, add, find_dish, diet, is_forbidden):
    headers = eval_user(diet=diet)
    dish = find_dish(lambda d: bengaluru(d) and is_forbidden(d))
    refused = error(add(headers, dish.id))
    assert refused["code"] == "DIET_BLOCKED"
    assert len(refused["details"]["alternatives"]) == 3
    for alternative in refused["details"]["alternatives"]:
        assert add(headers, alternative["id"], replace_cart=True).status_code == 200


def test_alternatives_are_different_dishes_and_similar(eval_user, add, find_dish):
    # Intent 12: egg fried rice with an egg allergy.
    dish = find_dish(lambda d: bengaluru(d) and d.display_name.startswith("Egg Fried Rice"))
    refused = error(add(eval_user(allergens=["egg"]), dish.id))
    names = [a["name"].split(" (")[0] for a in refused["details"]["alternatives"]]
    assert len(set(names)) == 3
    assert names[0] == "Schezwan Fried Rice"


def test_set_mode_is_not_a_way_around_the_guardrail(eval_user, add, find_dish):
    dish = find_dish(lambda d: bengaluru(d) and "peanut" in d.all_allergens)
    response = add(eval_user(allergens=["peanut"]), dish.id, 1, mode="set", replace_cart=True)
    assert error(response)["code"] == "ALLERGEN_BLOCKED"


def test_alternatives_skip_closed_restaurants(eval_user, add, find_dish):
    dish = find_dish(lambda d: d.restaurant_id == "R013")
    alternatives = error(add(eval_user(), dish.id))["details"]["alternatives"]
    assert len(alternatives) == 3
    assert "R013" not in [a["restaurant_id"] for a in alternatives]


# --- Closed restaurants and other cities ---


@pytest.mark.parametrize("enforce_open_hours", [True, False])
def test_closed_restaurant_is_always_refused(
    eval_user, add, find_dish, monkeypatch, enforce_open_hours
):
    monkeypatch.setattr(settings, "enforce_open_hours", enforce_open_hours)
    dish = find_dish(lambda d: not d.restaurant.is_open)
    refused = error(add(eval_user(city=dish.restaurant.city), dish.id))
    assert refused["code"] == "RESTAURANT_CLOSED"


@pytest.mark.parametrize("allow", [True, False])
def test_other_city_add_works_but_warns(eval_user, add, monkeypatch, allow):
    monkeypatch.setattr(settings, "allow_cross_city_orders", allow)
    response = add(eval_user(city="Mumbai"), "D0001")
    assert response.status_code == 200
    warning = next(w for w in response.json()["warnings"] if w["code"] == "OUT_OF_CITY")
    assert ("cannot be ordered" in warning["message"]) == (not allow)


def test_dataset_ids_from_the_brief_work(client, eval_user, add, db):
    assert db.get(Restaurant, "R001").city == "Bengaluru"
    assert client.get("/api/restaurants/R001/menu", headers=eval_user()).status_code == 200
    assert add(eval_user(), "D0001").status_code == 200
