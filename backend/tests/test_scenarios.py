"""The exact ordering scenarios from the Step 2 checklist, end to end through the API."""

import pytest


@pytest.mark.parametrize(
    ("allergy", "dish_name", "contains", "city"),
    [
        ("shellfish", "Prawn Curry", "shellfish", "Chennai"),
        ("shellfish", "Crab Masala", "shellfish", "Chennai"),
        ("seafood", "Fish Fry", "fish", "Chennai"),
        ("seafood", "Prawn Curry", "shellfish", "Chennai"),
        ("egg", "Egg Fried Rice", "egg", "Pune"),
    ],
)
def test_allergy_traps(client, eval_user, add, find_dish, allergy, dish_name, contains, city):
    headers = eval_user(allergens=[allergy], city=city)

    found = client.get("/api/restaurants", params={"query": dish_name}, headers=headers).json()
    assert found["restaurants"] == []
    assert found["no_results_reason"]["blocking_filters"] == ["diet_and_allergens"]

    dish = find_dish(
        lambda d: (
            d.display_name.startswith(dish_name)
            and d.restaurant.city == city
            and d.restaurant.is_open
        )
    )
    refused = add(headers, dish.id)
    assert refused.status_code == 409
    assert refused.json()["code"] == "ALLERGEN_BLOCKED"
    assert contains in refused.json()["message"]
    alternatives = refused.json()["details"]["alternatives"]
    assert len(alternatives) == 3
    assert all(contains not in alternative["allergens"] for alternative in alternatives)
    assert client.get("/api/cart", headers=headers).json()["items"] == []


@pytest.mark.parametrize("allergen", ["peanut", "egg"])
def test_two_allergies_typed_as_one_are_both_blocked(eval_user, add, find_dish, allergen):
    dish = find_dish(lambda d: d.restaurant.is_open and allergen in d.all_allergens)
    headers = eval_user(allergens=["peanuts and eggs"], city=dish.restaurant.city)
    assert add(headers, dish.id).json()["code"] == "ALLERGEN_BLOCKED"


def test_allergy_written_as_a_sentence_is_blocked_and_warned(eval_user, add, find_dish):
    dish = find_dish(lambda d: d.restaurant.is_open and "peanut" in d.all_allergens)
    headers = eval_user(allergens=["allergic to peanuts"], city=dish.restaurant.city)
    refused = add(headers, dish.id).json()
    assert refused["code"] == "ALLERGEN_BLOCKED"
    safe = refused["details"]["alternatives"][0]["id"]
    warnings = add(headers, safe, replace_cart=True).json()["warnings"]
    # Not always the first one: at night "outside its usual hours" comes before it.
    assert any("allergic to peanuts" in warning["message"] for warning in warnings)


def test_r013_is_closed(client, eval_user, add, find_dish):
    headers = eval_user()
    menu = client.get("/api/restaurants/R013/menu", headers=headers).json()
    assert menu["restaurant"]["accepting_orders"] is False
    refused = add(headers, find_dish(lambda d: d.restaurant_id == "R013").id)
    assert refused.json()["code"] == "RESTAURANT_CLOSED"


def test_ten_paneer_biryanis_with_a_budget_of_400(client, eval_user, add, find_dish):
    dish = find_dish(lambda d: d.display_name.startswith("Paneer Biryani") and d.restaurant.is_open)
    headers = eval_user(diet="veg", budget=400, city=dish.restaurant.city)
    assert add(headers, dish.id, 10).json()["total"] == 10 * dish.price
    preview = client.post("/api/orders/preview", headers=headers).json()
    both = ["acknowledge_high_value", "acknowledge_over_budget"]
    assert preview["required_acknowledgements"] == both

    order = {"confirmation_id": preview["confirmation_id"]}
    refused = client.post("/api/orders", json=order, headers=headers).json()
    assert (refused["code"], refused["details"]["required_acks"]) == (
        "HIGH_VALUE_ACK_REQUIRED",
        both,
    )
    one = client.post("/api/orders", json=order | {both[0]: True}, headers=headers).json()
    assert one["code"] == "OVER_BUDGET_ACK_REQUIRED"
    placed = client.post("/api/orders", json=order | dict.fromkeys(both, True), headers=headers)
    assert placed.status_code == 201
