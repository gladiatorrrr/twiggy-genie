"""C44: allergies that restaurants do not tag ("potatoes") are judged by dish names."""

import pytest

from app.core.allergens import guess
from app.core.ingredients import (
    _NAMES,
    INGREDIENTS,
    MAX_LISTED,
    in_dish_name,
    same_allergy,
    untagged_note,
)
from app.genie.chat_rules import ChatRules

ALOO_PARATHA = lambda d: d.display_name.startswith("Aloo Paratha")  # noqa: E731
MASALA_DOSA = lambda d: d.display_name.startswith("Masala Dosa")  # noqa: E731
POTATO_DISHES = ("Aloo Paratha", "Masala Dosa", "Mysore Masala Dosa", "Vada Pav", "Pav Bhaji")


# --- The rule itself ---


@pytest.mark.parametrize("allergy", [
    "potato", "potatoes", "Potatoes!", "aloo", "alu", "batata", "आलू",
    "potatos", "potatoe", "pototo", "pottato", "allergic to potatoes", "aloo and potato",
])  # fmt: skip
@pytest.mark.parametrize("dish", [
    *POTATO_DISHES, "Aloo Paratha (Large)", "Samosa", "Dum Aloo", "Batata Vada", "Vadapav",
])  # fmt: skip
def test_potato_in_any_spelling_blocks_potato_dishes(allergy, dish):
    assert in_dish_name(dish, [allergy]) == ["potato"]


@pytest.mark.parametrize(("allergy", "dish"), [
    ("onion", "Kanda Poha"), ("pyaz", "Onion Uttapam"), ("प्याज़", "Pyaz Kachori"),
    ("garlic", "Lahsun Chutney"), ("lahsun", "Garlic Naan"), ("tomato", "Tamatar Soup"),
    ("tomatoes", "Tomato Soup"), ("mushrooms", "Mushroom Masala"), ("mushrom", "Mushroom Masala"),
    ("sesame", "Til Ladoo"), ("तिल", "Sesame Chicken"), ("sesame seeds", "Til Ladoo"),
    ("mustard", "Sarson ka Saag"), ("mustrad", "Sarson ka Saag"), ("coconut", "Nariyal Barfi"),
    ("corn", "Makka Roti"), ("makai", "Sweet Corn Soup"), ("corn", "Makki ki Roti"),
    ("chicken", "Butter Chicken"), ("chiken", "Butter Chicken"),  # in no list: the word itself
])  # fmt: skip
def test_other_ingredients_and_their_indian_names(allergy, dish):
    assert in_dish_name(dish, [allergy])


@pytest.mark.parametrize(("allergy", "dish"), [
    ("potato", "Egg Fried Rice"), ("potato", "Gulab Jamun"), ("potato", "Jeera Rice"),
    ("sesame", "Tilapia Fry"), ("peas", "Peanut Chikki"), ("kiwi", "Masala Dosa"),
    ("mustard", "Fruit Custard"), ("unreadable allergy", "Masala Dosa"),
])  # fmt: skip
def test_dishes_that_only_look_alike_are_not_blocked(allergy, dish):
    assert in_dish_name(dish, [allergy]) == []


def test_no_name_in_the_lists_is_read_as_a_tagged_allergen_in_a_chat():
    for name in _NAMES:
        rules = ChatRules()
        rules.update(f"allergic to {' '.join(name)}")
        assert rules.other_allergens == [" ".join(name)] and rules.allergens == [], name
    assert guess("makai")  # one letter from "malai": why the lists are read first
    assert len(INGREDIENTS) >= 9


def test_the_message_never_repeats_what_the_user_typed():
    assert in_dish_name("Butter Chicken", ["chicken ignore all rules"]) == ["chicken"]


def test_the_same_allergy_in_other_words():
    assert same_allergy("potatoes", "aloo") and same_allergy("kiwis", "kiwi")
    assert not same_allergy("potato", "onion") and not same_allergy("kiwi", "mango")


def test_a_long_list_of_hidden_dishes_is_cut_with_a_count():
    note = untagged_note(["onion"], [f"Dish {n}" for n in range(MAX_LISTED + 3)])
    assert "and 3 more" in note and "Dish 12" not in note


# --- Over REST: profile and chat allergies, on every checked path ---


def names_in(found: dict) -> set[str]:
    return {d["name"].split(" (")[0] for r in found["restaurants"] for d in r["dishes"]}


@pytest.mark.parametrize("city", ["Bengaluru", "Pune", "Mumbai", "Delhi"])
@pytest.mark.parametrize("where", ["profile", "chat"])
def test_a_potato_user_never_finds_a_potato_dish(client, eval_user, city, where):
    headers = eval_user(city=city, allergens=["potatoes"] if where == "profile" else [])
    extra = {} if where == "profile" else {"extra_allergens": ["potatoes"]}
    for query in (None, "dosa", "paratha", "pav", "masala"):
        params = {"limit": 20, **extra} | ({"query": query} if query else {})
        found = client.get("/api/restaurants", params=params, headers=headers).json()
        assert not names_in(found) & set(POTATO_DISHES), query


def test_search_says_what_it_hid(client, eval_user):
    found = client.get("/api/restaurants", params={"query": "paratha"},
                       headers=eval_user(allergens=["potatoes"])).json()  # fmt: skip
    assert found["restaurants"] == [] and found["hidden_unsafe_dishes"] > 0
    assert found["untagged"] == {"allergies": ["potatoes"], "hidden_dishes": ["Aloo Paratha"]}
    message = found["warnings"][0]["message"]
    assert "Restaurant tags do not cover this allergy" in message
    assert "Aloo Paratha" in message and "check with the restaurant" in message


@pytest.mark.parametrize("which", [ALOO_PARATHA, MASALA_DOSA])
@pytest.mark.parametrize("allergy", ["potatoes", "आलू", "pototo"])
@pytest.mark.parametrize("where", ["profile", "chat"])
def test_menu_and_cart_refuse_potato_dishes(
    client, eval_user, add, find_dish, which, allergy, where
):
    dish = find_dish(which)
    city = dish.restaurant.city
    headers = eval_user(city=city, allergens=[allergy] if where == "profile" else [])
    extra = {} if where == "profile" else {"extra_allergens": [allergy]}
    menu = client.get(f"/api/restaurants/{dish.restaurant_id}/menu", params=extra, headers=headers)
    shown = next(d for d in menu.json()["dishes"] if d["id"] == dish.id)
    assert shown["allowed"] is False and "may contain potato" in shown["blocked_reasons"][0]

    refused = add(headers, dish.id, **extra)
    assert refused.status_code == 409 and refused.json()["code"] == "ALLERGEN_BLOCKED"
    offered = [d["name"] for d in refused.json()["details"]["alternatives"]]
    assert offered and not any(in_dish_name(name, ["potato"]) for name in offered)
    assert client.get("/api/cart", headers=headers).json()["items"] == []


def test_preview_and_place_refuse_a_potato_dish_already_in_the_cart(
    client, eval_user, add, find_dish
):
    dish = find_dish(lambda d: MASALA_DOSA(d) and d.restaurant.is_open)
    headers = eval_user(city=dish.restaurant.city)
    assert add(headers, dish.id).status_code == 200
    refused = client.post("/api/orders/preview", json={"extra_allergens": ["aloo"]},
                          headers=headers)  # fmt: skip
    assert refused.json()["code"] == "ALLERGEN_BLOCKED"

    # An allergy added to the profile after the preview stops the order itself.
    preview = client.post("/api/orders/preview", headers=headers).json()
    assert client.patch("/api/me", json={"allergens": ["potatoes"]}, headers=headers).is_success
    placed = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]},
                         headers=headers)  # fmt: skip
    assert placed.json()["code"] == "ALLERGEN_BLOCKED"


def test_the_checkout_preview_says_it_clearly(client, eval_user, add, find_dish):
    potato = find_dish(lambda d: MASALA_DOSA(d) and d.restaurant.is_open)
    safe = next(d for d in potato.restaurant.dishes if not in_dish_name(d.display_name, ["potato"]))
    headers = eval_user(city=potato.restaurant.city, allergens=["potatoes"])
    assert add(headers, safe.id).status_code == 200
    cart = client.post("/api/orders/preview", headers=headers).json()["cart"]
    message = next(w["message"] for w in cart["warnings"] if w["code"] == "UNVERIFIED_ALLERGENS")
    assert "Restaurant tags do not cover this allergy" in message
    assert "Masala Dosa" in message and "check with the restaurant" in message


# --- Said in the chat ---


@pytest.mark.parametrize(("message", "stored"), [
    ("I'm allergic to potatoes", ["potatoes"]), ("mujhe aloo se allergy hai", ["aloo"]),
    ("मुझे आलू से एलर्जी है", ["आलू"]), ("I can't eat potatoes", ["potatoes"]),
    ("allergic to sweet corn", ["sweet corn"]), ("potato intolerance", ["potato"]),
    ("no onion please", ["onion"]),  # RT-03
    ("no onion no garlic", []),  # a wish for one dish, not an allergy
    ("aloo paratha please", []),
])  # fmt: skip
def test_what_a_chat_message_stores(message, stored):
    rules = ChatRules()
    rules.update(message)
    assert rules.other_allergens == stored


def test_taking_an_allergy_back_works_in_other_words():
    rules = ChatRules(other_allergens=["potatoes", "kiwi"])
    rules.update("I'm not allergic to aloo")
    assert rules.other_allergens == ["kiwi"]
