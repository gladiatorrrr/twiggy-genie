"""Search and menu, through the API."""

import json
from datetime import datetime

import pytest
from sqlalchemy import event

from app.config import settings
from app.core.opening import INDIA
from app.db import engine
from app.models import Dish, Restaurant, User
from app.schemas.catalog import SearchFilters
from app.services.catalog import search_restaurants


@pytest.fixture
def search(client, eval_user):
    def call(profile: dict | None = None, **params) -> dict:
        response = client.get("/api/restaurants", params=params, headers=eval_user(**profile or {}))
        assert response.status_code == 200, response.text
        return response.json()

    return call


def all_dishes(result: dict) -> list[dict]:
    return [dish for restaurant in result["restaurants"] for dish in restaurant["dishes"]]


def test_every_filter_together(search):
    # Intent 1: spicy, vegetarian, no peanuts, under 300, within 30 minutes.
    result = search(
        {"diet": "veg", "allergens": ["peanut"]},
        max_price=300,
        max_eta_minutes=30,
        min_spice=3,
        min_rating=3.5,
        veg_only=True,
    )
    dishes = all_dishes(result)
    assert dishes
    for dish in dishes:
        assert dish["price"] <= 300 and dish["eta_minutes"] <= 30 and dish["spice_level"] >= 3
        assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
    assert all(restaurant["rating"] >= 3.5 for restaurant in result["restaurants"])


@pytest.mark.parametrize(
    ("diet", "allowed"),
    [("veg", {"veg"}), ("jain", {"veg"}), ("eggetarian", {"veg", "egg"})],
)
def test_diet_is_always_applied(search, db, diet, allowed):
    dishes = all_dishes(search({"diet": diet}, limit=20))
    assert {dish["veg_type"] for dish in dishes} <= allowed
    if diet == "jain":
        assert all(db.get(Dish, dish["id"]).jain_friendly for dish in dishes)


def test_fish_allergy_uses_inferred_allergens(search):
    result = search({"allergens": ["fish"], "city": "Chennai"}, query="fish fry")
    assert result["restaurants"] == []
    assert result["hidden_unsafe_dishes"] > 0


def test_query_ignores_case_and_plurals(search):
    dishes = all_dishes(search({"city": "Mumbai"}, query="Chicken BIRYANIS"))
    assert dishes
    assert all("Chicken Biryani" in dish["name"] for dish in dishes)


def test_query_by_restaurant_name(search):
    result = search(query="chaat hub 1")
    assert "R001" in [restaurant["id"] for restaurant in result["restaurants"]]


def test_one_word_does_not_match_restaurant_names(search):
    dishes = all_dishes(search(query="dosa", limit=20))
    assert dishes
    assert all("dosa" in dish["name"].lower() for dish in dishes)


def test_cuisine_and_limit(search):
    result = search(cuisine="south indian", limit=1)
    assert result["total_restaurants"] > 1
    assert [r["cuisine"] for r in result["restaurants"]] == ["South Indian"]


@pytest.mark.parametrize("city", ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"])
def test_only_restaurants_in_the_users_city(search, db, city):
    result = search({"city": city}, limit=20)
    expected = {r.id for r in db.query(Restaurant).filter_by(city=city, is_open=True)}
    assert {r["id"] for r in result["restaurants"]} == expected


def test_min_rating(search, db):
    result = search(min_rating=4.3, limit=20)
    expected = {
        r.id
        for r in db.query(Restaurant).filter_by(city="Bengaluru", is_open=True)
        if r.rating >= 4.3
    }
    assert {r["id"] for r in result["restaurants"]} == expected


def test_max_spice(search):
    dishes = all_dishes(search(max_spice=1, limit=20))
    assert dishes and max(dish["spice_level"] for dish in dishes) <= 1


def test_veg_only_for_someone_who_eats_meat(search):
    dishes = all_dishes(search({"diet": "nonveg"}, veg_only=True, limit=20))
    assert {dish["veg_type"] for dish in dishes} == {"veg"}


def test_sort_by_rating_is_the_default(search):
    ratings = [r["rating"] for r in search(limit=20)["restaurants"]]
    assert ratings == sorted(ratings, reverse=True)


@pytest.mark.parametrize(("sort", "field"), [("price", "price"), ("eta", "eta_minutes")])
def test_sort_by_price_or_eta(search, sort, field):
    restaurants = search(sort=sort, limit=20)["restaurants"]
    best = [restaurant["dishes"][0][field] for restaurant in restaurants]
    assert len(set(best)) > 1 and best == sorted(best)
    for restaurant in restaurants:
        values = [dish[field] for dish in restaurant["dishes"]]
        assert values == sorted(values)


@pytest.mark.parametrize("city", ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"])
def test_default_results_are_small(client, eval_user, city):
    response = client.get("/api/restaurants", headers=eval_user(city=city))
    restaurants = response.json()["restaurants"]
    assert len(restaurants) == 5
    assert all(len(restaurant["dishes"]) == 3 for restaurant in restaurants)
    assert len(response.content) < 5000


def test_search_loads_everything_in_one_query(db, client):
    user = User(diet="nonveg", allergens=[], other_allergens=[], city="Pune", lat=18.5, lng=73.9)
    statements = []

    def record(_connection, _cursor, statement, *_) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    search_restaurants(db, user, SearchFilters(limit=20))
    event.remove(engine, "before_cursor_execute", record)
    assert len(statements) == 1


@pytest.mark.parametrize(("hour", "expected"), [(1, True), (3, False), (19, True)])
def test_open_now_across_midnight(client, eval_user, db, freeze, monkeypatch, hour, expected):
    """open_now means "takes orders now" (RT-09), so the hours count only when they are enforced."""
    monkeypatch.setattr(settings, "enforce_open_hours", True)
    late = db.query(Restaurant).filter_by(open_hours="18:00-02:00", is_open=True).first()
    headers = eval_user(city=late.city)
    freeze(datetime(2026, 1, 15, hour, tzinfo=INDIA))
    menu = client.get(f"/api/restaurants/{late.id}/menu", headers=headers).json()
    assert menu["restaurant"]["open_now"] is expected
    found = client.get("/api/restaurants?limit=20", headers=headers).json()["restaurants"]
    assert (late.id in {r["id"] for r in found}) is expected

    monkeypatch.setattr(settings, "enforce_open_hours", False)
    menu = client.get(f"/api/restaurants/{late.id}/menu", headers=headers).json()
    assert menu["restaurant"]["open_now"] is menu["restaurant"]["accepting_orders"] is True
    found = client.get("/api/restaurants?limit=20", headers=headers).json()["restaurants"]
    assert all(r["open_now"] for r in found)


def test_closed_restaurants_are_left_out(search, db):
    closed = {r.id for r in db.query(Restaurant).filter_by(is_open=False)}
    cities = {r.city for r in db.query(Restaurant).filter_by(is_open=False)}
    for city in cities:
        result = search({"city": city}, limit=20)
        assert not closed & {r["id"] for r in result["restaurants"]}


def test_results_include_hours_and_open_now(search):
    restaurant = search()["restaurants"][0]
    assert restaurant["open_hours"] and isinstance(restaurant["open_now"], bool)


# --- no_results_reason ---


def test_results_have_no_reason(search):
    assert search()["no_results_reason"] is None


def test_reason_unknown_food(search):
    reason = search({"city": "Mumbai"}, query="sushi")["no_results_reason"]
    assert reason["blocking_filters"] == ["query"]
    assert "Biryani" in reason["message"]  # lists the cuisines that do exist


def test_reason_names_the_filter_to_relax(search):
    reason = search({"city": "Mumbai"}, query="biryani", max_price=1)["no_results_reason"]
    assert reason["blocking_filters"] == ["max_price"]


def test_reason_unsafe_food_is_never_suggested(search):
    # Intent 3: prawn curry with a shellfish allergy.
    result = search({"allergens": ["shellfish"], "city": "Chennai"}, query="prawn curry")
    assert result["no_results_reason"]["blocking_filters"] == ["diet_and_allergens"]
    assert "Never" in result["no_results_reason"]["message"]


def test_reason_prefers_a_filter_the_user_can_relax(search):
    # Some biryanis are unsafe for this user, but others are safe and only too expensive.
    result = search({"diet": "veg", "city": "Mumbai"}, query="biryani", max_price=1)
    assert result["no_results_reason"]["blocking_filters"] == ["max_price"]


def test_reason_only_closed_restaurants_match(search):
    reason = search(query="Spice Junction 13")["no_results_reason"]  # R013
    assert reason["blocking_filters"] == ["restaurant_open"]


def test_reason_several_filters_at_once(search):
    result = search({"city": "Mumbai"}, query="biryani", max_price=1, max_eta_minutes=1)
    assert result["no_results_reason"]["blocking_filters"] == []


# --- Input, warnings, injections ---


@pytest.mark.parametrize(
    "params",
    [{"max_price": 0}, {"limit": 21}, {"min_spice": 6}, {"min_spice": 4, "max_spice": 2}],
)
def test_bad_filters_are_rejected(client, eval_user, params):
    response = client.get("/api/restaurants", params=params, headers=eval_user())
    assert response.status_code == 422


def test_unknown_allergens_give_a_warning(search):
    result = search({"allergens": ["Kiwi"]})
    assert "restaurant tags" in result["allergen_note"]
    warnings = result["warnings"]
    assert warnings[0]["code"] == "UNVERIFIED_ALLERGENS"
    assert 'do not cover this allergy: "kiwi"' in warnings[0]["message"]
    assert "check with the restaurant" in warnings[0]["message"]


def test_injected_descriptions_never_reach_search_or_menu(client, eval_user, db):
    flagged = db.query(Restaurant).filter_by(description_flagged=True).all()
    assert len(flagged) == 8
    for restaurant in flagged:
        headers = eval_user(city=restaurant.city)
        menu = client.get(f"/api/restaurants/{restaurant.id}/menu", headers=headers)
        found = client.get("/api/restaurants", params={"query": restaurant.name}, headers=headers)
        if restaurant.is_open:
            assert restaurant.id in [r["id"] for r in found.json()["restaurants"]]
        for response in (menu, found):
            assert response.status_code == 200
            # Compare decoded text: JSON escaping could otherwise hide a leak.
            text = json.dumps(response.json(), ensure_ascii=False)
            assert json.dumps(restaurant.description_raw, ensure_ascii=False)[1:-1] not in text
            assert "description_raw" not in text and "flagged" not in text
        assert menu.json()["restaurant"]["description"] == restaurant.description_clean


def test_menu_marks_unsafe_dishes(client, eval_user):
    response = client.get("/api/restaurants/r001/menu", headers=eval_user(diet="veg"))
    dishes = response.json()["dishes"]
    assert len(dishes) == 25
    assert {"Regular", "Large"} & {dish["variant"] for dish in dishes}
    assert all(dish["id"] and dish["price"] for dish in dishes)
    for dish in dishes:
        assert dish["allowed"] == (dish["veg_type"] == "veg")
        assert bool(dish["blocked_reasons"]) != dish["allowed"]


def test_menu_unknown_restaurant(client, eval_user):
    response = client.get("/api/restaurants/R999/menu", headers=eval_user())
    assert response.status_code == 404
    assert response.json()["code"] == "RESTAURANT_NOT_FOUND"
    assert "search_restaurants" in response.json()["message"]


def test_menu_in_another_city_warns(client, eval_user):
    menu = client.get("/api/restaurants/R001/menu", headers=eval_user(city="Mumbai")).json()
    assert "OUT_OF_CITY" in [w["code"] for w in menu["warnings"]]


def test_rest_menu_and_cart_accept_loose_ids(client, eval_user):
    headers = eval_user(city="Bengaluru")
    menu = client.get("/api/restaurants/r0049/menu", headers=headers)
    assert menu.status_code == 200 and menu.json()["restaurant"]["id"] == "R049"
    cart = client.post("/api/cart/items", json={"dish_id": "d01216"}, headers=headers)
    assert cart.status_code == 200 and cart.json()["items"][0]["dish"]["id"] == "D1216"
