"""When Genie may call add_to_cart (C39): order intent and visible dishes, without a model."""

import json
import re
from pathlib import Path

import pytest

from app.genie.adding import CARDS, NO_INTENT, NOT_SHOWN, Adding, asks_to_order, base_name
from app.genie.grounding import Catalog

ROOT = Path(__file__).parents[2]
NAMES = {d["name"] for d in json.loads((ROOT / "data/raw/dishes.json").read_text())}
CATALOG = Catalog(base_name(n) for n in NAMES)
DOSA = {"id": "D0001", "name": "Mysore Masala Dosa (Large)", "price": 343, "restaurant": "Cafe 1"}
RICE = {"id": "D0002", "name": "Lemon Rice", "price": 150, "restaurant": "Cafe 1"}


def cart(dish=DOSA, quantity=1) -> dict:
    return {"items": [{"dish": dish, "quantity": quantity}]}


@pytest.mark.parametrize("message", [
    "order something spicy under 300", "get me a light jain lunch", "add D0001", "Add it please",
    "I want prawn curry", "I want to order dinner", "I'd like a masala dosa", "place it",
    "bhai kuch spicy veg khana bhej do, 300 ke andar", "ek dosa mangwa do", "dosa chahiye",
    "bhai kuch spicy veg khana bhej do",
    "I'm allergic to peanuts. Order me a kung pao chicken", "can you order a dosa for me?",
    "show me dessert places nearby and order one sweet dish", "can I get a lemon rice",
    "order from Spice House 7, whatever they recommend", "order 10 paneer biryanis",
    "you choose", "You choose, anything that fits.", "surprise me", "up to you",
    "whatever they recommend", "anything is fine", "my usual please", "repeat my last order",
    "chicken biryani for two", "two dosas", "3 veg hakka noodles", "one mysore masala dosa please",
    "2 plates of pav bhaji", "don't add dessert, order the lemon rice",
])  # fmt: skip
def test_messages_that_ask_to_order(message):
    assert asks_to_order(message, CATALOG)


@pytest.mark.parametrize("message", [
    "Something spicy under ₹300", "something spicy under Rs 300", "a dessert under 150",
    "a vegetarian dinner without dairy under 350", "jain food, gluten free",
    "chinese food, I am allergic to soy", "something nice", "I want something spicy",
    "egg fried rice", "dosa under 50", "a dosa in 30 minutes", "show me 3 dosas",
    "show me dosas I can order", "what should I order?", "what can I get under 200",
    "where is my order?", "track my order", "cancel my last order", "order status",
    "don't add anything yet", "do not order it", "before I order, is it spicy?",
    "order mat karo", "just browsing, dosa for two maybe", "find me a dosa",
    "get me some options", "what do you recommend", "which dosa is the cheapest",
    "add peanut to my allergies", "2 good biryani places", "best 3 biryanis", "make it two",
    "hi", "yes", "do you have dosa?",
])  # fmt: skip
def test_messages_that_do_not(message):
    assert not asks_to_order(message, CATALOG)


@pytest.mark.parametrize("message, last_reply, ok", [
    ("the second one", "Which one would you like?", True),
    ("the cheapest one please", "Which one would you like?", True),
    ("mysore masala dosa", "Which one would you like?", True),
    ("the dosa", "Which one would you like?", True),
    ("D0001", "Here are some dishes.", True),
    ("yes", "Shall I add it to your cart?", True),
    ("yes", "Your usual from Cafe 1: 1 x Dosa (₹343)?", True),
    ("yes", "Should I search nearby?", False),
    ("yes", "I can add it to your profile. Any cuisine in mind?", False),
    ("is the second one spicy?", "Which one would you like?", False),
    ("something cheaper", "Which one would you like?", False),
    ("dosa under 200", "Any cuisine or dish in mind, and a budget?", False),
    ("the first one", "Cuisines in Delhi: Healthy, Mughlai. Which one should I search?", False),
])  # fmt: skip
def test_an_answer_counts_only_after_the_question_it_answers(message, last_reply, ok):
    assert Adding(message, CATALOG, last_reply=last_reply).intent(DOSA) is ok


@pytest.mark.parametrize("message", [
    "make it two", "one more", "swap it for something less spicy", "lemon rice instead", "double it"
])  # fmt: skip
def test_an_edit_needs_something_in_the_cart(message):
    assert Adding(message, CATALOG, cart=cart()).intent(DOSA)
    assert not Adding(message, CATALOG).intent(DOSA)


def test_making_the_cart_smaller_needs_no_intent():
    looking = Adding("hmm", CATALOG, cart=cart(quantity=3))
    for quantity, ok in [(0, True), (2, True), (4, False)]:
        change = {"dish_id": "D0001", "mode": "set", "quantity": quantity}
        assert (looking.refusal(change, DOSA) is None) is ok
    assert looking.refusal({"dish_id": "D0001", "quantity": 1}, DOSA)[0] == NO_INTENT


def test_only_the_first_cards_are_visible():
    dishes = [{"id": f"D{i:04}", "name": f"Dish {i}", "price": 100 + i} for i in range(1, 16)]
    adding = Adding("you choose", CATALOG)
    adding.show(dishes)
    assert adding.refusal({"dish_id": dishes[CARDS - 1]["id"]}, dishes[CARDS - 1]) is None
    code, why = adding.refusal({"dish_id": dishes[CARDS]["id"]}, dishes[CARDS])
    assert code == NOT_SHOWN
    assert "Dish 8 [D0008]" in why and "Dish 10 [" not in why  # it offers only what is visible


def test_a_dish_the_user_named_needs_no_card():
    args = {"dish_id": "D0001"}
    for said in ("order a mysore masala dosa", "order two Mysore Masala Dosas", "add d0001"):
        assert Adding(said, CATALOG).refusal(args, DOSA) is None
    assert Adding("order it", CATALOG, earlier=["mysore masala dosa?"]).visible(DOSA)
    assert Adding("order a dosa", CATALOG).refusal(args, DOSA)[0] == NOT_SHOWN


def test_a_hidden_dish_with_the_name_of_a_card_needs_its_restaurant_or_id():
    shown = {"D0900": "mysore masala dosa"}
    for said, ok in [("order a mysore masala dosa", False), ("order D0001", True),
                     ("order the mysore masala dosa from Cafe 1", True)]:  # fmt: skip
        assert Adding(said, CATALOG, shown=shown).visible(DOSA) is ok


def test_the_usual_may_be_added_without_a_card():
    past = [{"items": [{"id": "D0001", "name": "Mysore Masala Dosa", "quantity": 1}]}]
    assert Adding("my usual", CATALOG, past_orders=past).refusal({"dish_id": "D0001"}, DOSA) is None
    assert not Adding("order something", CATALOG, past_orders=past).visible(DOSA)
    assert not Adding("my usual", CATALOG, past_orders=past).visible(RICE)


def test_the_web_app_draws_as_many_cards_as_the_code_thinks():
    source = (ROOT / "frontend/src/components/Results.tsx").read_text(encoding="utf-8")
    assert re.search(r"const MAX_DISHES = (\d+);", source).group(1) == str(CARDS)
