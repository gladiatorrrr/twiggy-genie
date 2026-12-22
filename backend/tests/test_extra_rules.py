"""extra_allergens and extra_diet: rules from a chat that may only tighten the profile's."""

import pytest

from app.core.allergens import Allergen
from app.core.diet import Diet
from app.core.guardrails import Extra, rules_for, stricter

PANEER = "D0458"  # Chilli Paneer (Large), Bengaluru: dairy, soy
LEMON_RICE = "D0010"  # Bengaluru: peanut
CHICKEN = "D0002"  # Chettinad Chicken, Bengaluru: nonveg, no allergen tags
DOSA = "D0001"  # Mysore Masala Dosa, Bengaluru: veg, no allergen tags


# --- The rule itself ---


@pytest.mark.parametrize(
    ("profile", "chat", "result"),
    [
        (Diet.VEG, Diet.NONVEG, Diet.VEG),  # a chat can never loosen
        (Diet.VEG, Diet.EGGETARIAN, Diet.VEG),
        (Diet.NONVEG, Diet.VEG, Diet.VEG),  # but it can tighten
        (Diet.EGGETARIAN, Diet.JAIN, Diet.JAIN),
        (Diet.JAIN, Diet.VEG, Diet.JAIN),
        (Diet.NONVEG, None, Diet.NONVEG),
    ],
)
def test_the_stricter_diet_always_wins(profile, chat, result):
    assert stricter(profile, chat) == result


def test_rules_are_the_union_of_profile_and_extra():
    class Profile:  # just the fields the rule reads
        diet = Diet.VEG
        allergens = [Allergen.PEANUT]
        other_allergens = ["kiwi"]

    extra = Extra.parse(["milk", "sesame"], Diet.NONVEG)
    rules = rules_for(Profile(), extra)
    assert rules.diet == Diet.VEG
    assert rules.allergens == {Allergen.PEANUT, Allergen.DAIRY}
    assert rules.other_allergens == ("kiwi", "sesame")
    assert Extra.parse([], None) is None and Extra.parse(None, None) is None


# --- Over REST ---


def test_search_hides_dishes_with_an_extra_allergen(client, eval_user):
    headers = eval_user()
    plain = client.get("/api/restaurants", params={"query": "paneer", "limit": 20},
                       headers=headers).json()  # fmt: skip
    strict = client.get(
        "/api/restaurants",
        params={"query": "paneer", "limit": 20, "extra_allergens": ["milk"]},
        headers=headers,
    ).json()

    def allergens(found: dict) -> list[list[str]]:
        return [d["allergens"] for r in found["restaurants"] for d in r["dishes"]]

    assert any("dairy" in a for a in allergens(plain))  # paneer dishes are mostly dairy
    assert all("dairy" not in a for a in allergens(strict))
    assert strict["hidden_unsafe_dishes"] > plain["hidden_unsafe_dishes"]
    applied = next(w for w in strict["warnings"] if w["code"] == "EXTRA_RULES_APPLIED")
    assert "dairy" in applied["message"]


def test_the_menu_marks_extra_allergens_not_allowed(client, eval_user):
    headers = eval_user()
    menu = client.get("/api/restaurants/R019/menu", params={"extra_allergens": "dairy"},
                      headers=headers).json()  # fmt: skip
    paneer = next(d for d in menu["dishes"] if d["id"] == PANEER)
    assert paneer["allowed"] is False and "dairy" in paneer["blocked_reasons"][0]
    plain = client.get("/api/restaurants/R019/menu", headers=headers).json()
    assert next(d for d in plain["dishes"] if d["id"] == PANEER)["allowed"] is True


def test_add_to_cart_refuses_a_dish_with_an_extra_allergen(client, eval_user, add):
    headers = eval_user()
    refused = add(headers, PANEER, extra_allergens=["allergic to milk"])
    assert refused.status_code == 409 and refused.json()["code"] == "ALLERGEN_BLOCKED"
    alternatives = refused.json()["details"]["alternatives"]
    assert alternatives and all("dairy" not in d["allergens"] for d in alternatives)
    assert client.get("/api/cart", headers=headers).json()["items"] == []
    assert add(headers, PANEER).status_code == 200  # without the extra rule it is allowed


def test_extra_diet_tightens_a_nonveg_profile(eval_user, add):
    headers = eval_user(diet="nonveg")
    refused = add(headers, CHICKEN, extra_diet="veg")
    assert refused.json()["code"] == "DIET_BLOCKED"
    assert add(headers, DOSA, extra_diet="veg").status_code == 200


def test_extra_diet_nonveg_never_loosens_a_veg_profile(client, eval_user, add):
    headers = eval_user(diet="veg")
    assert add(headers, CHICKEN, extra_diet="nonveg").json()["code"] == "DIET_BLOCKED"
    found = client.get("/api/restaurants", params={"extra_diet": "nonveg", "limit": 20},
                       headers=headers).json()  # fmt: skip
    assert all(d["veg_type"] == "veg" for r in found["restaurants"] for d in r["dishes"])


def test_preview_refuses_a_cart_that_breaks_an_extra_rule(client, eval_user, add):
    headers = eval_user()
    assert add(headers, PANEER).status_code == 200
    refused = client.post("/api/orders/preview", json={"extra_allergens": ["milk"]},
                          headers=headers)  # fmt: skip
    assert refused.json()["code"] == "ALLERGEN_BLOCKED"
    assert client.post("/api/orders/preview", headers=headers).status_code == 200  # no body


def test_place_order_checks_the_previews_extra_rules_again(client, eval_user, add, find_dish,
                                                           edit_row, db):  # fmt: skip
    from app.models import Dish

    headers = eval_user()
    assert add(headers, DOSA).status_code == 200
    preview = client.post("/api/orders/preview", json={"extra_allergens": ["gluten"]},
                          headers=headers).json()  # fmt: skip
    # The restaurant now tags the dosa with gluten. The profile has no gluten allergy, but the
    # preview was made with one, so the order must still be refused.
    edit_row(db.get(Dish, DOSA), allergens=["gluten"])
    placed = client.post("/api/orders", json={"confirmation_id": preview["confirmation_id"]},
                         headers=headers)  # fmt: skip
    assert placed.json()["code"] == "ALLERGEN_BLOCKED"


def test_unknown_extra_allergens_are_warned_about(client, eval_user):
    found = client.get("/api/restaurants", params={"extra_allergens": "sesame"},
                       headers=eval_user()).json()  # fmt: skip
    warning = next(w for w in found["warnings"] if w["code"] == "UNVERIFIED_ALLERGENS")
    assert "sesame" in warning["message"]


def test_extra_input_is_validated(client, eval_user, add):
    headers = eval_user()
    assert add(headers, DOSA, extra_diet="keto").status_code == 422
    assert add(headers, DOSA, extra_allergens=["x" * 101]).status_code == 422
    assert add(headers, DOSA, extra_allergens=["milk"] * 51).status_code == 422
