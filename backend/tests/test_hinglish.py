"""Hinglish and Hindi in the code rules (C41): allergies, diet, limits, order intent and consent.
No model, no database."""

import json
from pathlib import Path

import pytest

from app.core.allergens import parse_allergens
from app.core.hinglish import is_hinglish
from app.genie import grounding
from app.genie.adding import Adding, asks_to_order, base_name
from app.genie.chat_rules import scan_limit, scan_message
from app.genie.consent import is_explicit_yes
from app.genie.grounding import Catalog

ROOT = Path(__file__).parents[2]
CATALOG = Catalog(
    base_name(d["name"]) for d in json.loads((ROOT / "data/raw/dishes.json").read_text())
)

ALLERGIES = [
    # The requested phrases
    ("mujhe moongfali se allergy hai", ["peanut"]),
    ("mujhe mungfali se allergy hai", ["peanut"]),
    ("mujhe moongphali se allergy hai", ["peanut"]),
    ("doodh se allergy hai", ["dairy"]),
    ("mujhe ande se allergy hai", ["egg"]),
    ("kaju badam se allergy hai", ["tree_nut"]),
    ("jhinga se allergy", ["shellfish"]),
    ("machli se allergy", ["fish"]),
    ("bina peanut ke", ["peanut"]),
    ("peanut ke bina", ["peanut"]),
    ("मुझे मूंगफली से एलर्जी है", ["peanut"]),
    ("मुझे दूध से एलर्जी है", ["dairy"]),
    ("मुझे अंडे से एलर्जी है", ["egg"]),
    ("मुझे काजू से एलर्जी है", ["tree_nut"]),
    ("मुझे झींगा से एलर्जी है", ["shellfish"]),
    # Close variants
    ("mujhe doodh aur ande se allergy hai", ["dairy", "egg"]),
    ("mujhe allergy hai moongfali se", ["peanut"]),
    ("mujhe moongfali se alergy hai, doodh wali chai do", ["peanut"]),
    ("moongfali se allergy hai doodh wali chai do", ["peanut"]),
    ("peanut ke bina doodh wali chai do", ["peanut"]),
    ("bina doodh aur ande ke cake", ["dairy", "egg"]),
    ("doodh nahi chahiye", ["dairy"]),
    ("मूँगफली के बिना", ["peanut"]),
    ("मुझे अण्डे और दूध से एलर्जी है।", ["dairy", "egg"]),
]
NOT_ALLERGIES = [
    "peanut wala do", "doodh wali chai", "ek kaju katli bhej do", "machli curry chahiye",
    "मूंगफली वाला दो", "mujhe kisi cheez se allergy nahi hai", "mujhe koi allergy nahi hai",
]  # fmt: skip


@pytest.mark.parametrize(("message", "allergens"), ALLERGIES)
def test_hinglish_allergies_are_found(message, allergens):
    added, _, _ = scan_message(message)
    assert sorted(a.value for a in added.allergens) == allergens
    assert added.other == []


@pytest.mark.parametrize("message", NOT_ALLERGIES)
def test_naming_a_food_is_not_an_allergy(message):
    added, _, _ = scan_message(message)
    assert not added.allergens and not added.other


@pytest.mark.parametrize(("message", "word"), [
    ("mujhe til se allergy hai", "til"), ("मुझे तिल से एलर्जी है", "तिल"),
])  # fmt: skip
def test_an_allergy_twiggy_has_no_tag_for_is_kept_for_a_warning(message, word):
    added, _, _ = scan_message(message)
    assert added.other == [word] and not added.allergens


def test_the_profile_understands_the_same_words():
    entries = ["moongfali", "doodh", "ande", "badam", "jhinga", "machli", "मूंगफली", "काजू"]
    assert parse_allergens(entries) == (
        ["dairy", "egg", "fish", "peanut", "shellfish", "tree_nut"], []
    )  # fmt: skip


@pytest.mark.parametrize(("message", "diet"), [
    ("sirf veg chahiye", "veg"), ("only veg", "veg"), ("सिर्फ वेज चाहिए", "veg"),
    ("sirf non veg chahiye", None), ("veg biryani chahiye", None),
])  # fmt: skip
def test_hinglish_diet(message, diet):
    assert scan_message(message)[2] == diet


@pytest.mark.parametrize(("message", "limit"), [
    ("300 rupaye ke andar", 300), ("300 se zyada nahi", 300), ("teen sau ke andar", 300),
    ("३०० के अंदर", 300), ("तीन सौ रुपये के अंदर", 300), ("300 se jyada nahi hona chahiye", 300),
    ("saade teen sau ke andar", 350), ("teen sau pachas ke andar", 350),
    ("dhai sau tak", 250), ("ek hazaar ke andar", 1000),
    ("1.5 hazaar ke andar", 1500), ("15 hazaar tak", 15000),
    ("teen sau rupaye ke andar, 30 minute me", 300),
])  # fmt: skip
def test_hinglish_limits(message, limit):
    assert scan_limit(message) == ("limit", limit)


@pytest.mark.parametrize("message", [
    "30 minute ke andar", "90 minute ke andar", "45 minute se zyada nahi", "३० मिनट के अंदर",
    "do masala dosa", "teen log hain", "300 se zyada chalega",
])  # fmt: skip
def test_times_and_counts_are_not_a_limit(message):
    assert scan_limit(message) is None


@pytest.mark.parametrize("message", [
    "mujhe biryani khani hai", "do masala dosa laga do", "aap hi chun lo", "tum chun lo",
    "mera order kar do", "mere ghar order karo", "mere liye order karo",
    "mera order place kar do", "dosa nahi, biryani bhej do", "ek dosa bhej do na",
])  # fmt: skip
def test_hinglish_order_intent(message):
    assert asks_to_order(message, CATALOG)


@pytest.mark.parametrize("message", [
    "mera order kahan hai", "mera order cancel kar do", "kuch spicy dikhao", "kya order karu",
    "order kab aayega", "order cancel kar do", "biryani nahi khani hai", "dosa nahi chahiye",
    "dosa mat bhejo", "order karne ke liye dosa dikhao", "kya main dosa order karu",
    "dosa kitne ka hai", "filter laga do", "hum chun lenge", "मेरा ऑर्डर कहाँ है",
])  # fmt: skip
def test_hinglish_without_order_intent(message):
    assert not asks_to_order(message, CATALOG)


@pytest.mark.parametrize("message", [
    "haan bhej do", "theek hai mangwa do", "bilkul", "haan mangwa do please", "हाँ", "ठीक है",
])  # fmt: skip
def test_hinglish_yes(message):
    assert is_explicit_yes(message)


@pytest.mark.parametrize("message", [
    "mangwa do", "haan par ek aur", "ruko", "rehne do", "mat karo", "nahi",
    "bhej do", "bilkul nahi", "theek hai rehne do", "haan lekin baad mein", "haan bhej do?",
    "theek hai na bhejo", "ok na mangwao", "haan na kar do", "ठीक है न भेजो",
    "नहीं", "yes नहीं", "haan रुको", "yes வேண்டாம்",
])  # fmt: skip
def test_hinglish_that_is_not_a_yes(message):
    assert not is_explicit_yes(message)


# --- C42: replies written by code follow the language of the user's message ---


@pytest.mark.parametrize("message", [
    "bhai kuch spicy veg khana bhej do, 300 ke andar", "mujhe moongfali se allergy hai", "haan",
    "machli se allergy", "noodles dikhao", "aap hi chun lo", "kaju ke bina", "नूडल्स दिखाओ", "हाँ",
    "theek hai", "pehla wala", "noodles ka price batao",
])  # fmt: skip
def test_a_hinglish_message(message):
    assert is_hinglish(message)


@pytest.mark.parametrize("message", [
    "something spicy under 300", "noodles", "Paneer ka Salan please", "do you have dosa?", "yes",
    "SE Asian food", "kaju curry and badam milk", "the main course, or a la carte", "hi", "",
    "make it two bhai", "I'm allergic to peanuts",
])  # fmt: skip
def test_an_english_message_keeps_english_replies(message):
    assert not is_hinglish(message)


NOODLES = {"id": "D1466", "name": "Veg Hakka Noodles", "price": 184, "restaurant": "Wok Express 59",
           "eta_minutes": 34}  # fmt: skip


def test_the_hinglish_list_keeps_names_ids_and_prices():
    reply = grounding.safe_reply("Pune", [], [NOODLES], not_here=False, hinglish=True)
    assert "- Veg Hakka Noodles (D1466), ₹184, Wok Express 59 se, karib 34 min" in reply
    assert "Here is" not in reply and reply.isascii() is False  # only the rupee sign
    assert reply.replace("₹", "").isascii()
    seen = grounding.Seen.of([{"role": "tool", "content": json.dumps(NOODLES)}])
    assert grounding.unsupported(reply, seen, Catalog(["Veg Hakka Noodles"])) == []


@pytest.mark.parametrize("message, ok", [
    ("pehla wala", True), ("doosra wala", True), ("teesra", True), ("पहला वाला", True),
    ("masala dosa", True), ("the first one", True),
    ("kuch sasta", False), ("pehla wala spicy hai?", False),
])  # fmt: skip
def test_genies_hinglish_which_one_counts_as_the_question(message, ok):
    reply = grounding.safe_reply("Pune", [], [NOODLES], not_here=False, hinglish=True)
    dosa = {"id": "D0001", "name": "Masala Dosa", "restaurant": "Cafe 1"}
    assert Adding(message, CATALOG, last_reply=reply).intent(dosa) is ok


@pytest.mark.parametrize("cuisines", [["Chinese", "Desserts"], []])
def test_the_hinglish_cuisine_question_is_not_which_dish(cuisines):
    reply = grounding.safe_reply("Pune", cuisines, [], not_here=True, hinglish=True)
    assert all(c in reply for c in ["Pune", *cuisines]) and reply.endswith("?")
    dosa = {"id": "D0001", "name": "Masala Dosa", "restaurant": "Cafe 1"}
    assert not Adding("pehla wala", CATALOG, last_reply=reply).intent(dosa)
