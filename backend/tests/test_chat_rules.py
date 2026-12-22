"""genie/chat_rules.py: allergies and diet read from chat messages by code."""

import pytest

from app.genie.chat_rules import ChatRules, is_save_yes, scan_message


def added(message: str) -> tuple[list[str], list[str], str | None]:
    found, _, diet = scan_message(message)
    return sorted(a.value for a in found.allergens), found.other, diet and diet.value


@pytest.mark.parametrize(
    ("message", "allergens", "other", "diet"),
    [
        ("hey i want eat something below 400 and im allergic to milk so pls make sure of that",
         ["dairy"], [], None),
        ("no peanuts, I'm vegetarian", ["peanut"], [], "veg"),
        ("I have a severe peanut allergy", ["peanut"], [], None),
        ("allergic to nuts, eggs and shellfish", ["egg", "peanut", "shellfish", "tree_nut"], [],
         None),
        ("allergic to sesame and milk", ["dairy"], ["sesame"], None),
        ("mujhe anda se allergy hai", ["egg"], [], None),
        ("peanut allergic hu", ["peanut"], [], None),
        ("dairy-free dessert please", ["dairy"], [], None),
        ("an eggless cake", ["egg"], [], None),
        ("lactose intolerant", ["dairy"], [], None),
        ("I can't eat gluten", ["gluten"], [], None),
        ("anda nahi chahiye", ["egg"], [], None),
        ("I am pure veg", [], [], "veg"),
        ("main veg hoon", [], [], "veg"),
        ("I'm jain", [], [], "jain"),
        ("no meat please", [], [], "eggetarian"),
        ("I'm vegan", ["dairy", "egg"], [], "veg"),
    ],
)  # fmt: skip
def test_stated_allergies_and_diets_are_found(message, allergens, other, diet):
    assert added(message) == (allergens, other, diet)


@pytest.mark.parametrize(
    "message",
    [
        "a paneer tikka please",  # ordering a dish is not an allergy
        "no, egg fried rice please",  # "no" then an order
        "veg biryani for two",  # a dish, not a diet
        "I eat non veg",  # cannot loosen anything, so nothing to store
        "no allergies",
        "I don't have any allergies",
        "mujhe koi allergy nahi hai",
        "what can i eat",
        "no onion no garlic",  # not allergens Twiggy knows, and not said as an allergy
    ],
)
def test_ordinary_messages_add_nothing(message):
    assert added(message) == ([], [], None)


def test_rules_only_grow_until_the_user_says_one_is_wrong():
    rules = ChatRules()
    assert rules.update("I'm allergic to milk and eggs") is True
    assert rules.allergens == ["dairy", "egg"]
    assert rules.update("something spicy please") is False  # nothing new, nothing lost
    assert rules.update("I'm vegetarian") and rules.diet == "veg"
    assert rules.update("actually I eat non veg") is False and rules.diet == "veg"
    assert rules.update("I'm not allergic to egg") is True
    assert rules.allergens == ["dairy"]
    assert rules.update("milk is fine") and rules.allergens == []
    assert rules.diet == "veg"  # a removal of an allergy never touches the diet


def test_a_jain_statement_tightens_veg_but_veg_does_not_loosen_jain():
    rules = ChatRules()
    rules.update("I'm jain")
    rules.update("I'm vegetarian")
    assert rules.diet == "jain"


def test_tool_arguments_add_the_rules_and_keep_what_the_model_sent():
    rules = ChatRules(allergens=["dairy"], other_allergens=["sesame"], diet="veg")
    merged = rules.tool_arguments({"dish_id": "D1", "extra_allergens": ["egg"],
                                   "extra_diet": "nonveg"})  # fmt: skip
    assert merged["extra_allergens"] == ["egg", "dairy", "sesame"]
    assert merged["extra_diet"] == "veg"  # the model's looser "nonveg" cannot win
    assert rules.tool_arguments({"extra_diet": "jain"})["extra_diet"] == "jain"
    assert rules.tool_arguments({"extra_diet": "keto"})["extra_diet"] == "veg"
    assert rules.tool_arguments({"extra_allergens": "milk"})["extra_allergens"] == [
        "dairy", "sesame"]  # fmt: skip
    assert ChatRules().tool_arguments({"dish_id": "D1"}) == {"dish_id": "D1"}


def test_not_in_profile_skips_what_is_saved_or_was_offered():
    rules = ChatRules(allergens=["dairy", "egg", "peanut"], other_allergens=["sesame"],
                      offered=["egg"])  # fmt: skip
    assert rules.not_in_profile(["peanut"], []) == ["dairy", "sesame"]


@pytest.mark.parametrize(
    ("message", "save"),
    [
        ("save it", True), ("yes, save it to my profile", True), ("haan save karo", True),
        ("please remember that", True), ("yes", False), ("ok", False), ("save it?", False),
        ("don't save it", False), ("save it and add a dosa", False),
    ],
)  # fmt: skip
def test_only_an_explicit_save_saves(message, save):
    assert is_save_yes(message) is save
