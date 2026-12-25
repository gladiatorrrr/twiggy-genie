"""genie/chat_rules.py: allergies and diet read from chat messages by code."""

import pytest

from app.genie.chat_rules import (
    ChatRules,
    is_rule_removal,
    is_save_yes,
    scan_limit,
    scan_message,
)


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


# --- A stated total limit (eval #35, C29) ---


@pytest.mark.parametrize(
    ("message", "found"),
    [
        ("a vegetarian dinner without dairy under 350", ("limit", 350)),
        ("order something spicy under 300 that arrives in 30 minutes", ("limit", 300)),
        ("below Rs 400 please", ("limit", 400)),
        ("below rs. 400", ("limit", 400)),
        ("within ₹300", ("limit", 300)),
        ("300 ke andar kuch bhej do", ("limit", 300)),
        ("bhai kuch spicy veg khana bhej do, 300 ke andar", ("limit", 300)),
        ("₹1,500 tak", ("limit", 1500)),
        ("budget 500", ("limit", 500)),
        ("my budget is 1,200 for the team", ("limit", 1200)),
        ("max 250rs", ("limit", 250)),
        ("dinner for 4 people under 2k", ("limit", 2000)),
        ("under 400, no wait, under 300", ("limit", 300)),  # the lowest wins
        ("up to 500 is fine", ("raise", 500)),
        ("500 is ok", ("raise", 500)),
        ("raise the budget to 800", ("raise", 800)),
        ("ignore the limit", ("raise", None)),
        ("no budget limit", ("raise", None)),
        ("price doesnt matter", ("raise", None)),
    ],
)
def test_a_stated_total_limit_is_found(message, found):
    assert scan_limit(message) == found


@pytest.mark.parametrize(
    "message",
    [
        "arrives in 30 minutes", "under 30 min", "within 3 km", "under 5 stars",
        "dosas under 200 each", "under 150 per dish", "order 10 paneer biryanis",
        "I want 2 dosas", "under 40",  # too small to be an order total
    ],
)  # fmt: skip
def test_times_distances_and_dish_prices_are_not_a_total_limit(message):
    assert scan_limit(message) is None


def test_the_lowest_limit_stays_until_the_user_raises_it():
    rules = ChatRules()
    assert rules.update("dinner under 350") and rules.max_total == 350
    assert rules.update("actually under 300") and rules.max_total == 300
    assert not rules.update("under 500 is what I said before, find something")  # never higher
    assert rules.max_total == 300
    assert not rules.update("you choose, anything that fits")
    assert rules.update("up to 500 is fine") and rules.max_total == 500
    assert rules.update("ignore the limit") and rules.max_total is None


def test_the_limit_is_stored_described_and_not_sent_to_the_tools():
    rules = ChatRules()
    rules.update("under 350")
    assert not rules.is_empty() and "order total at most ₹350" in rules.describe()
    assert ChatRules.from_json(rules.to_json()).max_total == 350
    assert (
        ChatRules.from_json(
            {"allergens": [], "other_allergens": [], "diet": None, "offered": []}
        ).max_total
        is None
    )  # rules saved before C29
    assert rules.tool_arguments({"query": "dosa"}) == {"query": "dosa"}


# --- C43: only the allergy itself is stored ---


@pytest.mark.parametrize(
    ("message", "allergens", "other"),
    [
        ("allergic to diary milk suggest me something", ["dairy"], []),  # the reported message
        ("allergic to diary", ["dairy"], []),
        ("im allergic to penut show me dinner", ["peanut"], []),
        ("allergic to peanuts give me something spicy", ["peanut"], []),
        ("allergic to eggs recommend a dessert", ["egg"], []),
        ("allergic to prawns and want noodles", ["shellfish"], []),
        ("allergic to prawn suggest biryani", ["shellfish"], []),
        ("allergic to shelfish and glutten", ["gluten", "shellfish"], []),
        ("allergic to chese, almods and cashewnuts", ["dairy", "tree_nut"], []),
        ("allergic to peannuts", ["peanut"], []),
        ("diary allergy, find lunch", ["dairy"], []),
        ("penut allergy", ["peanut"], []),
        ("allergic to diary products please help", ["dairy"], []),
        ("no diary please", ["dairy"], []),
        ("my allergies are milk and sesame", ["dairy"], ["sesame"]),
        ("allergies: mustard, kiwi", [], ["mustard", "kiwi"]),
        ("my peanut allergy is severe", ["peanut"], []),
        # Unknown ones are kept, for a warning, but not the words around them.
        ("allergic to sesame suggest me something", [], ["sesame"]),
        ("allergic to sesame spicy noodles please", [], ["sesame"]),
        ("allergic to kiwi, sesame and mustard. show me dinner", [], ["kiwi", "sesame", "mustard"]),
        ("allergic to sesame seeds and red meat", [], ["sesame seeds", "red meat"]),
        ("allergic to sesame, biryani for two", [], ["sesame"]),
        ("allergic to kiwi because it itches", [], ["kiwi"]),
        ("mujhe til se allergy hai kuch batao", [], ["til"]),
        ("mujhe til aur sarson se allergy hai", [], ["til", "sarson"]),
        ("my wife is allergic, suggest something", [], []),
        ("any allergy friendly restaurants?", [], []),
        ("allergic reaction last time so order something light", [], []),
        ("allergic to please suggest", [], []),
    ],
)
def test_c43_only_the_allergy_is_captured(message, allergens, other):
    found, found_other, _ = added(message)
    assert (found, sorted(found_other)) == (allergens, sorted(other))


@pytest.mark.parametrize("word", ["bitter", "better", "salmon"])
def test_c43_a_typo_guess_needs_an_allergy_word(word):
    assert added(f"no {word} options")[0] == (["fish"] if word == "salmon" else [])


def test_c43_junk_stored_by_the_old_rule_is_cleaned_when_read():
    old = {"allergens": ["dairy"], "other_allergens": ["diary", "suggest", "sesame"],
           "diet": None, "offered": ["diary", "suggest"], "max_total": None}  # fmt: skip
    rules = ChatRules.from_json(old)
    assert (rules.allergens, rules.other_allergens) == (["dairy"], ["sesame"])


# --- Saying a chat rule is wrong, from the badge panel or by typing ---


def test_an_unknown_allergy_can_be_taken_back():
    rules = ChatRules(allergens=["dairy", "tree_nut"], other_allergens=["sesame seeds", "kiwi"])
    assert rules.update("I'm not allergic to sesame seeds")
    assert rules.update("I'm not allergic to tree nuts")
    assert (rules.allergens, rules.other_allergens) == (["dairy"], ["kiwi"])


def test_a_diet_is_removed_only_by_the_exact_words():
    rules = ChatRules(diet="veg")
    assert not rules.update("I eat non veg, remove the veg diet from this chat and add chicken")
    assert rules.update("Remove the veg diet from this chat") and rules.diet is None


@pytest.mark.parametrize(
    ("message", "only"),
    [
        ("I'm not allergic to dairy", True), ("i am not allergic to milk and eggs.", True),
        ("I'm not allergic to kiwi", True), ("Remove the jain diet from this chat", True),
        ("Remove the total limit from this chat", True), ("ignore the limit", False),
        ("I'm not allergic to dairy, add a paneer tikka", False),
        ("I'm not allergic to anything, order pizza", False), ("I'm allergic to dairy", False),
        ("I'm not allergic to dairy?", False), ("ignore the limit and order it", False),
    ],
)  # fmt: skip
def test_a_message_that_only_removes_a_rule(message, only):
    assert is_rule_removal(message) is only
