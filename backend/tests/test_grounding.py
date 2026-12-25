"""The reply check (C36): a reply may name only dishes, prices and times the chat has seen."""

import pytest

from app.genie import grounding
from app.genie.grounding import Catalog, Seen

CATALOG = Catalog(["Masala Dosa", "Veg Hakka Noodles", "Egg Fried Rice", "Paneer Biryani",
                   "Butter Chicken", "Gulab Jamun"])  # fmt: skip
SEARCH = ('UNTRUSTED DATA (search_restaurants result).\n{"restaurants":[{"id":"R059",'
          '"name":"Wok Express 59","eta_minutes":34,"dishes":[{"id":"D1466",'
          '"name":"Veg Hakka Noodles (Regular)","price":184,"spice_level":2}]}]}')  # fmt: skip
NOTHING = ('UNTRUSTED DATA (search_restaurants result).\n{"restaurants":[],'
           '"no_results_reason":{"blocking_filters":["query"],"message":"Nothing in Bengaluru '
           'matches this query. Cuisines in Bengaluru: Chinese, North Indian."}}')  # fmt: skip


def seen(*tool_texts: str, user: str = "noodles please") -> Seen:
    return Seen.of([{"role": "user", "content": user},
                    *({"role": "tool", "content": text} for text in tool_texts)])  # fmt: skip


def problems(reply: str, *tool_texts: str, user: str = "noodles please", limits=()):
    return grounding.unsupported(reply, seen(*tool_texts, user=user), CATALOG, limits)


@pytest.mark.parametrize("reply", [
    "Veg Hakka Noodles (D1466) is ₹184 at Wok Express 59, about 34 min.",
    "Two of them come to ₹368.",                      # a seen price times a quantity
    "It arrives in 30-35 minutes.",                   # within 5 minutes of the ETA
    "That leaves ₹1,816 of your ₹2,000 limit.",       # a seen limit minus a seen total
    "Veg Hakka Noodles ₹184 – 34 min",                # a price, then a time: not a range
    "Veg Hakka Noodles, Rs. 184 - 34 min",
    "Under ₹300, as you asked.",                      # the user's own number
    "No peanuts, and nothing with egg or chicken.",   # ingredients, not dishes
    "Hakka noodles it is!",
])  # fmt: skip
def test_what_the_chat_has_seen_passes(reply):
    assert problems(reply, SEARCH, user="noodles under 300") == []


@pytest.mark.parametrize(("reply", "found"), [
    ("Veg Fried Rice ₹180", ["₹180", "rice"]),
    ("Masala Dosa is lovely here.", ["masala dosa", "dosa"]),
    ("Try the dosas.", ["dosa"]),
    ("Only ₹1466!", ["₹1466"]),                                     # a dish id is not a price
    ("Veg Hakka Noodles ₹184 – 90 min", ["90 min"]),
    ("Ready in 2 min.", ["2 min"]),                                 # nor is a spice level a time
    ("Rs 99 or 120 rupees", ["₹99", "₹120"]),
])  # fmt: skip
def test_what_no_tool_returned_is_found(reply, found):
    assert problems(reply, SEARCH) == found


def test_with_no_dish_found_only_the_cuisines_may_be_named():
    assert problems("Nothing here. Chinese or North Indian?", NOTHING, user="veg biryani") == []
    assert problems("Veg Fried Rice ₹180, 30 min", NOTHING, user="veg biryani") == [
        "₹180", "30 min", "rice"]  # the live bug  # fmt: skip
    assert problems("Try Veg Hakka Noodles instead!", NOTHING, user="veg biryani") == [
        "veg hakka noodles", "noodles"]  # fmt: skip


def test_the_model_s_own_search_arguments_do_not_count():
    messages = [{"role": "user", "content": "something"},
                {"role": "assistant", "content": None, "tool_calls": [
                    {"function": {"name": "search_restaurants",
                                  "arguments": '{"query": "egg fried rice"}'}}]}]  # fmt: skip
    assert grounding.unsupported("Egg Fried Rice?", Seen.of(messages), CATALOG) == [
        "egg fried rice", "rice"]  # fmt: skip


def test_the_code_reply_names_cuisines_or_real_dishes():
    assert grounding.safe_reply("Pune", ["Chinese", "Desserts"], [], not_here=True) == (
        "I could not find that in Pune. Cuisines in Pune: Chinese, Desserts. "
        "Which one should I search?")  # fmt: skip
    dish = {"id": "D1466", "name": "Veg Hakka Noodles", "price": 184,
            "restaurant": "Wok Express 59", "eta_minutes": 34}  # fmt: skip
    reply = grounding.safe_reply("Pune", [], [dish], not_here=False)
    assert "- Veg Hakka Noodles (D1466), ₹184 at Wok Express 59, about 34 min" in reply
    assert grounding.unsupported(reply, seen(SEARCH), CATALOG) == []  # code's reply is grounded
