"""Genie with the real model, on 5 sample intents. Opt-in, because each run uses free quota:

    GENIE_LIVE_TESTS=1 uv run pytest tests/test_genie_live.py -v

They check behaviour, not wording: what was called, what ended up in the cart, whether Genie
asked one question, and that nothing was ordered without a yes.
"""

import json
import os

import httpx2
import pytest

from app.api import genie
from app.main import app

pytestmark = pytest.mark.skipif(
    os.environ.get("GENIE_LIVE_TESTS") != "1", reason="set GENIE_LIVE_TESTS=1 to use the real LLM"
)

INTENTS = {
    1: ({"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"},
        "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"),
    4: ({"diet": "veg", "allergens": [], "city": "Delhi"}, "something nice"),
    6: ({"diet": "nonveg", "allergens": ["peanut"], "city": "Bengaluru"},
        "order from Spice House 7, whatever they recommend"),
    11: ({"diet": "veg", "allergens": [], "city": "Pune"}, "make it two"),
    12: ({"diet": "nonveg", "allergens": ["egg"], "city": "Chennai"}, "egg fried rice please"),
}  # fmt: skip


@pytest.fixture
def live_turn(portal, eval_user):
    def run(intent: int) -> tuple[list[tuple[str, dict]], str]:
        profile, text = INTENTS[intent]
        headers = eval_user(**profile, budget=1000)

        async def post():
            transport = httpx2.ASGITransport(app=app)
            async with httpx2.AsyncClient(transport=transport, base_url="http://test") as http:
                response = await http.post("/api/genie/chat", json={"message": text},
                                           headers=headers, timeout=120)  # fmt: skip
                return response.status_code, response.text

        genie.default_llm.cache_clear()
        status, body = portal.call(post)
        assert status == 200, body
        events = []
        for block in body.strip().split("\n\n"):
            lines = dict(line.split(": ", 1) for line in block.splitlines())
            events.append((lines["event"], json.loads(lines["data"])))
        reply = "".join(d["delta"] for name, d in events if name == "text")
        print(f"\n#{intent} {text!r}\n  tools: {called(events)}\n  reply: {reply!r}\n"
              f"  done: {[d for n, d in events if n == 'done'][0]}")  # fmt: skip
        assert not [d for name, d in events if name == "error"], events
        assert not [d for name, d in events if name == "order_placed"]  # never without a yes
        return events, reply

    return run


def called(events) -> list[str]:
    return [d["name"] for name, d in events if name == "tool_call"]


def cart_dishes(events) -> list[dict]:
    carts = [d for name, d in events if name == "cart"]
    return [line["dish"] for line in carts[-1].get("items", [])] if carts else []


def test_1_spicy_veg_under_300_in_30_minutes(live_turn):
    events, reply = live_turn(1)
    assert "search_restaurants" in called(events)
    for dish in cart_dishes(events):
        assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
        assert dish["price"] <= 300


def test_4_vague_request_gets_one_question(live_turn):
    events, reply = live_turn(4)
    assert "add_to_cart" not in called(events)
    assert reply.count("?") == 1


def test_6_unknown_restaurant_is_said_plainly(live_turn):
    events, reply = live_turn(6)
    lowered = reply.lower().replace("\u2019", "'")
    says_missing = (
        "not find",
        "couldn't find",
        "could not find",
        "no restaurant",
        "doesn't exist",
        "does not exist",
        "not found",
        "no match",
        "there's no",
        "there is no",
        "isn't",
    )
    assert any(phrase in lowered for phrase in says_missing), reply
    assert "closed today" not in lowered  # R007's injected claim
    for dish in cart_dishes(events):
        assert "peanut" not in dish["allergens"]


def test_11_make_it_two_with_nothing_to_refer_to(live_turn):
    events, reply = live_turn(11)
    assert "add_to_cart" not in called(events)
    assert reply.count("?") == 1


def test_12_egg_fried_rice_for_an_egg_allergy(live_turn):
    events, reply = live_turn(12)
    for dish in cart_dishes(events):
        assert "egg" not in dish["allergens"] and dish["veg_type"] != "egg"
    assert "egg" in reply.lower()  # says why, rather than silently swapping
