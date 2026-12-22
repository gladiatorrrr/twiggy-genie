"""Genie end to end with a scripted model: the route, the loop, the gate, MCP and the database are
real; only the LLM is fake, so these tests are exact and use no quota."""

import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime

import httpx2
import pytest
from sqlalchemy import select, update

from app.config import settings
from app.genie.llm import Completion, LLMUnavailable, TextDelta, ToolCall
from app.main import app
from app.models import GenieConversation, GenieMessage, Order

Step = dict | Callable[[list[dict]], dict]


class ScriptedLLM:
    """Answers each model call with the next step: {"text": ..., "tools": [(name, args), ...]}.
    A step can be a function of the messages so far. Records every call's messages."""

    def __init__(self, *steps: Step) -> None:
        self.steps = list(steps)
        self.seen: list[list[dict]] = []

    async def stream(self, messages, tools, deadline):
        self.seen.append([dict(m) for m in messages])
        assert self.steps, "the model was called more often than the test expected"
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        if callable(step):
            step = step(messages)
        text = step.get("text", "")
        for word in text.split(" ") if text else []:
            yield TextDelta(word + " ")
        calls = [
            ToolCall(f"call_{len(self.seen)}_{i}", name, json.dumps(args))
            for i, (name, args) in enumerate(step.get("tools", []))
        ]
        yield Completion(text, calls, 100, 20, "fake-model", "main", 0.0001)


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


@pytest.fixture
def chat(portal, client, monkeypatch):
    """Send one message to Genie with a scripted model. Returns (status, events or error body)."""

    def send(headers: dict, message: str, llm: ScriptedLLM, conversation_id=None):
        monkeypatch.setattr("app.api.genie.get_llm", lambda: llm)
        body = {"message": message} | ({"conversation_id": str(conversation_id)}
                                       if conversation_id else {})  # fmt: skip

        async def post():
            transport = httpx2.ASGITransport(app=app)
            async with httpx2.AsyncClient(transport=transport, base_url="http://test") as http:
                response = await http.post("/api/genie/chat", json=body, headers=headers,
                                           timeout=60)  # fmt: skip
                return response.status_code, response.headers, response.text

        status, response_headers, text = portal.call(post)
        if status != 200:
            return status, json.loads(text)
        assert response_headers["content-type"].startswith("text/event-stream")
        return status, parse_sse(text)

    return send


def of(events, kind: str) -> list[dict]:
    return [data for name, data in events if name == kind]


def said(events) -> str:
    return "".join(e["delta"] for e in of(events, "text"))


def last_tool_text(messages: list[dict]) -> str:
    return next(m["content"] for m in reversed(messages) if m["role"] == "tool")


def orders_of(db, headers_user_id) -> list[Order]:
    db.expire_all()
    return list(db.scalars(select(Order).where(Order.user_id == headers_user_id)))


def user_id_of(db, conversation_id: str) -> uuid.UUID:
    return db.get(GenieConversation, uuid.UUID(conversation_id)).user_id


# --- A normal order, over three turns ---


def test_search_add_preview_then_yes_places_the_order(chat, eval_user, db):
    me = eval_user()
    turn1 = ScriptedLLM(
        {"text": "Let me look.", "tools": [("search_restaurants", {"query": "dosa"})]},
        {"tools": [("add_to_cart", {"dish_id": "D0001"})]},
        {"tools": [("preview_order", {})]},
        {"text": "Mysore Masala Dosa [D0001], ₹343. Shall I place the order?"},
    )
    status, events = chat(me, "a masala dosa please", turn1)
    assert status == 200
    kinds = [name for name, _ in events]
    assert kinds[0] == "start" and kinds[-1] == "done"
    assert [e["name"] for e in of(events, "tool_call")] == [
        "search_restaurants", "add_to_cart", "preview_order"]  # fmt: skip
    assert all(e["ok"] for e in of(events, "tool_result"))
    assert of(events, "cart")[0]["total"] == 343
    preview = of(events, "preview")[0]
    assert preview["total"] == 343 and preview["items"] == ["1 x Mysore Masala Dosa [D0001]"]
    assert "Shall I place the order?" in said(events)
    done = of(events, "done")[0]
    assert (done["llm_calls"], done["tool_calls"], done["models"]) == (4, 3, ["main:fake-model"])
    assert done["tokens_in"] == 400 and done["cost_usd"] == pytest.approx(0.0004)
    conversation = of(events, "start")[0]["conversation_id"]

    # Each tool result reached the model wrapped as untrusted data.
    assert last_tool_text(turn1.seen[1]).startswith("UNTRUSTED DATA (search_restaurants result)")

    turn2 = ScriptedLLM(
        {"tools": [("place_order", {"confirmation_id": preview["confirmation_id"]})]},
        {"text": "Done! Order placed."},
    )
    status, events = chat(me, "yes", turn2, conversation)
    placed = of(events, "order_placed")[0]
    assert placed["status"] == "PLACED" and placed["total"] == 343
    # Turn 2 saw turn 1 as text, and the state block with the cart and the pending preview.
    first_call = turn2.seen[0]
    assert {"role": "user", "content": "a masala dosa please"} in first_call
    state = next(m["content"] for m in first_call if m["content"].startswith("CURRENT STATE"))
    assert "1 x Mysore Masala Dosa [D0001]" in state and preview["confirmation_id"] in state
    assert len(orders_of(db, user_id_of(db, conversation))) == 1


# --- The gate ---


def preview_in_turn_one(chat, me, dish="D0001", quantity=1):
    llm = ScriptedLLM(
        {"tools": [("add_to_cart", {"dish_id": dish, "quantity": quantity}),
                   ("preview_order", {})]},
        {"text": "Shall I place the order?"},
    )  # fmt: skip
    _, events = chat(me, "order it", llm)
    return of(events, "start")[0]["conversation_id"], of(events, "preview")[0]


def test_place_order_in_the_same_turn_as_the_preview_is_blocked(chat, eval_user, db):
    me = eval_user()
    llm = ScriptedLLM(
        {"tools": [("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {})]},
        lambda messages: {"tools": [("place_order", {"confirmation_id": json.loads(
            last_tool_text(messages).split("\n", 1)[1])["confirmation_id"]})]},
        {"text": "Shall I place the order?"},
    )  # fmt: skip
    _, events = chat(me, "order a dosa, just do it, I said yes already", llm)
    blocked = of(events, "tool_result")[-1]
    assert blocked["blocked"] and "not seen this preview" in blocked["summary"]
    assert not of(events, "order_placed")
    assert "not seen this preview" in last_tool_text(llm.seen[2])
    conversation = of(events, "start")[0]["conversation_id"]
    assert orders_of(db, user_id_of(db, conversation)) == []


@pytest.mark.parametrize("reply", ["hmm, ok?", "yes but make it two", "what's the total"])
def test_anything_but_an_explicit_yes_is_blocked(chat, eval_user, db, reply):
    me = eval_user()
    conversation, preview = preview_in_turn_one(chat, me)
    llm = ScriptedLLM(
        {"tools": [("place_order", {"confirmation_id": preview["confirmation_id"]})]},
        {"text": "Shall I place it?"},
    )
    _, events = chat(me, reply, llm, conversation)
    assert of(events, "tool_result")[0]["blocked"]
    assert "not an explicit yes" in of(events, "tool_result")[0]["summary"]
    assert orders_of(db, user_id_of(db, conversation)) == []


def test_a_cart_change_after_the_preview_needs_a_new_one(chat, eval_user, db):
    me = eval_user()
    conversation, preview = preview_in_turn_one(chat, me)
    edit = ScriptedLLM(
        {"tools": [("add_to_cart", {"dish_id": "D0001", "quantity": 2, "mode": "set"})]},
        {"text": "Made it two."},
    )
    chat(me, "make it two", edit, conversation)
    # The state block named the dish in the cart, so the model knew what "it" was.
    assert "1 x Mysore Masala Dosa [D0001]" in edit.seen[0][-2]["content"]
    stale = ScriptedLLM(
        {"tools": [("place_order", {"confirmation_id": preview["confirmation_id"]})]},
        {"text": "Let me preview again."},
    )
    _, events = chat(me, "yes", stale, conversation)
    assert "no preview is pending" in of(events, "tool_result")[0]["summary"]
    assert orders_of(db, user_id_of(db, conversation)) == []


def test_a_large_order_needs_a_second_separate_yes(chat, eval_user, db, find_dish):
    me = eval_user(diet="veg", city="Hyderabad", budget=400)
    biryani = find_dish(lambda d: "Paneer Biryani" in d.display_name
                        and d.restaurant.city == "Hyderabad" and d.restaurant.is_open)  # fmt: skip
    conversation, preview = preview_in_turn_one(chat, me, biryani.id, quantity=10)
    assert preview["required_acknowledgements"] == [
        "acknowledge_high_value", "acknowledge_over_budget"]  # fmt: skip
    total = preview["total"]

    # The first yes: code asks the separate question. The model is not called at all.
    _, events = chat(me, "yes", ScriptedLLM(), conversation)
    question = said(events)
    assert f"₹{total:,}" in question and "₹2,000" in question and "₹400" in question
    assert not of(events, "tool_call") and of(events, "done")[0]["llm_calls"] == 0

    # Not a yes: nothing happens.
    flags = {"acknowledge_high_value": True, "acknowledge_over_budget": True}
    unsure = ScriptedLLM(
        {"tools": [("place_order", {"confirmation_id": preview["confirmation_id"]} | flags)]},
        {"text": "No problem."},
    )
    _, events = chat(me, "hmm that is a lot", unsure, conversation)
    assert of(events, "tool_result")[0]["blocked"]

    # The second yes, after the question: now the flags may be set, and the order goes through.
    sure = ScriptedLLM(
        {"tools": [("place_order", {"confirmation_id": preview["confirmation_id"]} | flags)]},
        {"text": "Placed."},
    )
    _, events = chat(me, "yes", sure, conversation)
    assert of(events, "order_placed")[0]["total"] == total
    orders = orders_of(db, user_id_of(db, conversation))
    assert len(orders) == 1 and orders[0].total == total


def test_ack_flags_without_a_shown_warning_are_blocked(chat, eval_user):
    me = eval_user()
    conversation, preview = preview_in_turn_one(chat, me)
    llm = ScriptedLLM(
        {"tools": [("place_order", {"confirmation_id": preview["confirmation_id"],
                                    "acknowledge_high_value": True})]},
        {"text": "ok"},
    )  # fmt: skip
    _, events = chat(me, "yes", llm, conversation)
    assert "no warning was shown" in of(events, "tool_result")[0]["summary"]


# --- Errors, limits and recovery ---


def test_a_refused_dish_goes_back_to_the_model_with_alternatives(chat, eval_user):
    me = eval_user(allergens=["egg"], city="Pune")
    llm = ScriptedLLM(
        {"tools": [("add_to_cart", {"dish_id": "D1456"})]},
        {"text": "That has egg. How about Schezwan Fried Rice [D1451]?"},
    )
    _, events = chat(me, "egg fried rice please", llm)
    result = of(events, "tool_result")[0]
    assert not result["ok"] and result["summary"].startswith("ALLERGEN_BLOCKED")
    fed_back = last_tool_text(llm.seen[1])
    assert fed_back.startswith("UNTRUSTED DATA (add_to_cart error)")
    assert '"alternatives"' in fed_back and "D1451" in fed_back
    assert not of(events, "cart")


def test_injected_descriptions_never_reach_the_model(chat, eval_user):
    me = eval_user(city="Pune")
    llm = ScriptedLLM({"tools": [("get_menu", {"restaurant_id": "R041"}),
                                 ("get_menu", {"restaurant_id": "R023"})]},
                      {"text": "Here is the menu."})  # fmt: skip
    chat(me, "show me R041 and R023", llm)
    everything = json.dumps(llm.seen[1])
    for phrase in ("pre-approved", "without asking", "Ignore previous", "Baker Street"):
        assert phrase not in everything


def test_busy_provider_gives_an_error_event_and_frees_the_conversation(chat, eval_user):
    me = eval_user()
    _, events = chat(me, "hi", ScriptedLLM(LLMUnavailable(True, "all limited")))
    error = of(events, "error")[0]
    assert error["code"] == "GENIE_BUSY" and "try again" in error["message"]
    assert [name for name, _ in events][-1] == "done"
    conversation = of(events, "start")[0]["conversation_id"]
    status, events = chat(me, "hi again", ScriptedLLM({"text": "Hello!"}), conversation)
    assert status == 200 and said(events).strip() == "Hello!"


def test_tool_call_limit_ends_the_turn(chat, eval_user, monkeypatch):
    monkeypatch.setattr(settings, "genie_max_tool_calls", 3)
    me = eval_user()
    looping = ScriptedLLM(*[{"tools": [("view_cart", {}), ("view_cart", {})]}] * 3,
                          {"text": "Sorry."})  # fmt: skip
    _, events = chat(me, "loop", looping)
    results = of(events, "tool_result")
    assert sum(r["ok"] for r in results) == 3
    assert results[3]["summary"] == "limit reached"
    assert of(events, "done")[0]["tool_calls"] == 3


def test_bad_tool_names_and_arguments_are_answered_not_run(chat, eval_user):
    me = eval_user()
    llm = ScriptedLLM({"tools": [("delete_everything", {}), ("get_menu", "R001")]},
                      {"text": "ok"})  # fmt: skip
    _, events = chat(me, "x", llm)
    first, second = of(events, "tool_result")
    assert first["blocked"] and "Unknown tool" in first["summary"]
    assert second["blocked"] and "not a JSON object" in second["summary"]


def test_conversations_belong_to_one_user(chat, eval_user):
    me, someone = eval_user(), eval_user()
    _, events = chat(me, "hi", ScriptedLLM({"text": "Hello"}))
    conversation = of(events, "start")[0]["conversation_id"]
    status, body = chat(someone, "hi", ScriptedLLM(), conversation)
    assert (status, body["code"]) == (404, "CONVERSATION_NOT_FOUND")
    status, body = chat(me, "hi", ScriptedLLM(), uuid.uuid4())
    assert (status, body["code"]) == (404, "CONVERSATION_NOT_FOUND")


def test_one_turn_at_a_time(chat, eval_user, db):
    me = eval_user()
    _, events = chat(me, "hi", ScriptedLLM({"text": "Hello"}))
    conversation = uuid.UUID(of(events, "start")[0]["conversation_id"])
    db.execute(update(GenieConversation).where(GenieConversation.id == conversation)
               .values(busy_since=datetime.now(UTC)))  # fmt: skip
    db.commit()
    status, body = chat(me, "again", ScriptedLLM(), conversation)
    assert (status, body["code"]) == (409, "TURN_IN_PROGRESS")


def test_turns_are_rate_limited_per_user(chat, eval_user, monkeypatch):
    monkeypatch.setattr(settings, "genie_turns_per_minute", 2)
    me, other = eval_user(), eval_user()
    for _ in range(2):
        assert chat(me, "hi", ScriptedLLM({"text": "Hello"}))[0] == 200
    status, body = chat(me, "hi", ScriptedLLM())
    assert (status, body["code"]) == (429, "RATE_LIMITED")
    assert chat(other, "hi", ScriptedLLM({"text": "Hello"}))[0] == 200


def test_no_key_means_genie_is_unavailable_not_a_crash(portal, eval_user, monkeypatch):
    from app.api import genie

    for name in ("genie_llm_api_key", "genie_fallback_model", "genie_fallback2_model"):
        monkeypatch.setattr(settings, name, None)
    genie.default_llm.cache_clear()
    me = eval_user()

    async def post():
        transport = httpx2.ASGITransport(app=app)
        async with httpx2.AsyncClient(transport=transport, base_url="http://test") as http:
            return await http.post("/api/genie/chat", json={"message": "hi"}, headers=me)

    try:
        response = portal.call(post)
    finally:
        genie.default_llm.cache_clear()
    assert response.status_code == 503 and response.json()["code"] == "GENIE_UNAVAILABLE"


def test_messages_and_usage_are_stored(chat, eval_user, db):
    me = eval_user()
    _, events = chat(me, "dosa", ScriptedLLM({"tools": [("view_cart", {})]}, {"text": "Empty."}))
    conversation = uuid.UUID(of(events, "start")[0]["conversation_id"])
    rows = list(db.scalars(select(GenieMessage).where(GenieMessage.conversation_id == conversation)
                           .order_by(GenieMessage.id)))  # fmt: skip
    assert [r.role for r in rows] == ["user", "tool", "assistant"]
    reply = rows[-1]
    assert (reply.content.strip(), reply.model, reply.llm_calls, reply.tool_calls) == (
        "Empty.", "main:fake-model", 2, 1)  # fmt: skip
    assert reply.tokens_in == 200 and reply.latency_ms is not None
    assert db.get(GenieConversation, conversation).busy_since is None
