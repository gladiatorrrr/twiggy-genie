"""Genie's agent loop: the model proposes tool calls, code checks and runs them, results go back.

One turn:
  profile + earlier turns + current state + the user's message
  -> model -> (text, tool calls) -> gate -> MCP -> shortened results -> model -> ... -> reply
At most GENIE_MAX_TOOL_CALLS tool calls and GENIE_MAX_LLM_CALLS model calls, within
GENIE_TURN_SECONDS. Tool errors go back to the model so it can recover. Each step is yielded as
an event for the chat to show.

Decisions made by code, never by the model:
- place_order runs only if gate.check_place_order allows it;
- add_to_cart runs only if the user asked to order, for a dish they saw or named (adding.py);
- a total above the limit or the budget gets a separate question, written by code;
- allergies and a diet the user states in the chat are read by code (chat_rules.py) and added to
  every safety-checked tool call, and saved to the profile only after an explicit "save it".
"""

import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from anyio import CancelScope, to_thread

from app.config import settings
from app.db import SessionLocal
from app.genie import gate, grounding, shaping, store, total_limit
from app.genie.adding import CARDS, Adding
from app.genie.chat_rules import CHECKED_TOOLS, ChatRules, is_save_yes
from app.genie.llm import LLM, Completion, LLMUnavailable, TextDelta, parse_arguments
from app.genie.mcp_client import MCPTools
from app.genie.prompt import Profile, profile_changes, state_block, system_prompt

logger = logging.getLogger("twiggy.genie")

TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}  # fmt: skip
# After these, the preview the user saw no longer matches the server, so forget it.
STALE_PREVIEW = {
    "CONFIRMATION_EXPIRED",
    "CONFIRMATION_INVALID",
    "CONFIRMATION_USED",
    "CART_CHANGED",
}
# Why a confirmed place_order failed, for the user (C38). Nothing is retried. CONFIRMATION_USED
# is not a failure: the order exists, and the reply shows it.
NOT_PLACED = {
    "CONFIRMATION_EXPIRED": "the preview expired",
    "CART_CHANGED": "your cart changed after the preview",
    "CONFIRMATION_INVALID": "that preview is no longer valid",
    "RESTAURANT_CLOSED": "the restaurant is not taking orders right now",
    "OVER_CHAT_LIMIT": "the total is over the limit you set in this chat",
}
# Their results are also sent to the web app as a "results" event, for the dish cards.
RESULT_TOOLS = {"search_restaurants", "get_menu"}
BUSY_MESSAGE = (
    "Genie is busy right now: the AI service has reached its limit. Please try again in a minute."
)
QUOTA_MESSAGE = (
    "Genie has used up today's AI quota. Please try again later; your cart and orders are kept."
)
BAD_OUTPUT_MESSAGE = (
    "Genie's AI sent a reply Twiggy could not use. Please try again, or say it another way."
)
UNAVAILABLE_MESSAGE = "Genie could not reach the AI service. Please try again shortly."


def llm_error(error: LLMUnavailable) -> dict[str, Any]:
    """The error event for a failed model call: daily quota, a short busy wait, a reply the
    provider refused, or a real outage. retry_after is in seconds, when known."""
    wait = round(error.retry_after) if error.retry_after else None
    if error.reason == "quota":
        hours = f" (in about {max(1, round(wait / 3600))} h)" if wait and wait >= 3600 else ""
        message = QUOTA_MESSAGE.replace("try again later", f"try again later{hours}")
        return {"code": "GENIE_QUOTA_EXHAUSTED", "message": message, "retry_after": wait}
    if error.reason == "busy":
        message = BUSY_MESSAGE
        if wait and wait < 120:
            message = message.replace("in a minute", f"in {max(wait, 1)} seconds")
        return {"code": "GENIE_BUSY", "message": message, "retry_after": wait}
    if error.reason == "bad_output":
        return {"code": "GENIE_UNAVAILABLE", "message": BAD_OUTPUT_MESSAGE, "retry_after": None}
    return {"code": "GENIE_UNAVAILABLE", "message": UNAVAILABLE_MESSAGE, "retry_after": None}


TIMEOUT_MESSAGE = "That took too long. Please try again, perhaps with a shorter request."
INTERNAL_MESSAGE = (
    "Something went wrong on our side. Check your cart and orders before trying again."
)


@dataclass
class Event:
    # start, text, tool_call, tool_result, results, cart, preview, order_placed, error, done
    type: str
    data: dict[str, Any]


@dataclass
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0
    llm_calls: int = 0
    tool_calls: int = 0
    waited_seconds: float = 0
    trace_ids: int = 0  # pairs each tool_call event with its tool_result in the UI
    models: list[str] = field(default_factory=list)
    searches: dict[str, str] = field(default_factory=dict)  # this turn's searches -> trace id
    cart_changed: bool = False  # add_to_cart worked in this turn
    previewed: bool = False  # preview_order was called in this turn, whatever came of it
    empty_searches: int = 0  # searches in a row that found nothing
    stop_searching: str | None = None  # why later searches in this turn are not run (C35)
    not_here: bool = False  # a search said the city does not have the dish or cuisine
    found: list[dict[str, Any]] = field(default_factory=list)  # the last dishes a tool offered
    replaced: int = 0  # replies that named what the chat had not seen, replaced by code (C36)

    def add(self, completion: Completion) -> None:
        self.tokens_in += completion.tokens_in
        self.tokens_out += completion.tokens_out
        self.cost_usd += completion.cost_usd
        self.llm_calls += 1
        self.waited_seconds += completion.waited_seconds
        label = f"{completion.provider}:{completion.model}"
        if label not in self.models:
            self.models.append(label)


AUTO_PREVIEW_TEXT = (
    "\n\nHere is your order preview. Reply yes to place it, or tell me what to change."
)
HIDDEN_NOTE = (
    " The user sees only the first {shown} of these {count} dishes, up to {last}: never name or "
    "add a later one; search with narrower filters instead."
)
NOT_HERE = (
    "Not run: {message} Do not search again in this turn. Answer the user now: say it is not "
    "available here, name only the cuisines listed, and ask which one to search. Name a dish, "
    "price or time only if a tool result showed it."
)
NOTHING_TWICE = (
    "Not run: the last two searches found nothing. Do not search again in this turn. Answer "
    "the user now with what earlier results showed, or ask one question."
)


def not_available(data: dict[str, Any]) -> str | None:
    """The search's own word that the dish or cuisine is not in this city ("Nothing in Delhi
    matches this query..."), or None."""
    reason = data.get("no_results_reason") or {}
    message = str(reason.get("message") or "")
    city_lacks_it = reason.get("blocking_filters") in (["query"], ["cuisine"])
    if city_lacks_it and message.startswith("Nothing in"):
        return message
    return None


def found_nothing(data: dict[str, Any]) -> bool:
    return not data.get("restaurants")


def placed_reply(order: dict[str, Any], already: bool = False) -> str:
    """The reply to a placed order, written from the order itself (C38)."""
    items = ", ".join(f"{line['quantity']} x {line['name']}" for line in order.get("items") or [])
    where = f" from {order['restaurant_name']}" if order.get("restaurant_name") else ""
    eta = order.get("eta_minutes")
    arrives = f" It should arrive in about {eta} minutes." if eta else ""
    lead = "This order was already placed" if already else "Order placed"
    return (f"{lead}: {items}{where}, ₹{order.get('total', 0):,}.{arrives} "
            "You can follow it below.")  # fmt: skip


def search_key(name: str, arguments: dict[str, Any] | None) -> str | None:
    """The same search_restaurants filters give the same key: null and empty values are the same
    as leaving a filter out. Other tools are never reused: the cart and orders change."""
    if name != "search_restaurants" or arguments is None:
        return None
    used = {k: v for k, v in arguments.items() if v not in (None, [], "")}
    return json.dumps(used, sort_keys=True, ensure_ascii=False)


_catalog: grounding.Catalog | None = None


async def catalog() -> grounding.Catalog:
    """The catalog's dish names, read once: the dataset does not change while the app runs."""
    global _catalog
    if _catalog is None:
        _catalog = grounding.Catalog(await db(store.dish_names))
    return _catalog


async def db(function, *args):
    """Run a store function with its own session, in a thread (the database layer is sync)."""

    def run():
        with SessionLocal() as session:
            return function(session, *args)

    return await to_thread.run_sync(run)


class Genie:
    def __init__(self, llm: LLM, mcp_url: str | None = None) -> None:
        self.llm = llm
        self.mcp_url = mcp_url

    async def run_turn(
        self, start: store.TurnStart, profile: Profile, token: str, message: str
    ) -> AsyncIterator[Event]:
        started = time.monotonic()
        deadline = started + settings.genie_turn_seconds
        usage = Usage()
        said: list[str] = []
        error_code: str | None = None
        pending = start.pending
        cid, turn = start.conversation_id, start.turn
        # The profile is read fresh for every turn; the page shows the one this turn used.
        seen = profile.snapshot()
        changed = profile_changes(start.profile_seen, seen)
        yield Event("start", {"conversation_id": str(cid), "turn": turn, "profile": seen})

        async def remember(new: gate.PendingPreview | None) -> None:
            nonlocal pending
            pending = new
            await db(store.save_pending, cid, new)

        # Code, not the model, reads allergies and diet from the message, before anything else.
        rules = ChatRules.from_json(start.chat_rules)
        preview_dropped = False
        if rules.update(message):
            await db(store.save_chat_rules, cid, rules.to_json())
            if pending is not None:  # it was checked with fewer rules: preview again
                await remember(None)
                preview_dropped = True
        if seen != start.profile_seen:
            await db(store.save_profile_seen, cid, seen)
            if changed and pending is not None:  # it was checked against the old profile
                await remember(None)
                preview_dropped = True
        if not rules.is_empty():
            yield Event("chat_rules", {"allergens": rules.allergens,
                                       "other_allergens": rules.other_allergens,
                                       "diet": rules.diet,
                                       "max_total": rules.max_total})  # fmt: skip
        to_save = [a for a in rules.offered
                   if a not in profile.allergens and a not in profile.other_allergens]  # fmt: skip

        try:
            async with MCPTools(token, self.mcp_url) as tools:
                if to_save and pending is None and is_save_yes(message):
                    # The user said "save it" to Genie's offer: code saves, no model involved.
                    assert start.user_id is not None
                    user = await db(store.save_allergies_to_profile, start.user_id, to_save)
                    profile.allergens = [a.value for a in user.allergens]
                    profile.other_allergens = list(user.other_allergens)
                    await db(store.save_profile_seen, cid, profile.snapshot())
                    reply = (
                        f"Saved to your profile: {', '.join(to_save)}. From now on every search, "
                        "cart and order checks it, in any chat."
                    )
                    said.append(reply)
                    saved = {"allergens": profile.allergens,
                             "other_allergens": profile.other_allergens}  # fmt: skip
                    yield Event("profile_updated", saved)
                    yield Event("text", {"delta": reply})
                elif gate.needs_ack_question(pending, turn, message):
                    assert pending
                    question = gate.ack_question(pending, settings.high_value_limit, profile.budget)
                    said.append(question)
                    pending.ack_asked_turn = turn
                    await remember(pending)
                    yield Event("confirm_needed", {
                        "confirmation_id": pending.confirmation_id, "total": pending.total,
                        "required_acknowledgements": pending.required_acks,
                        "high_value_limit": settings.high_value_limit, "budget": profile.budget,
                    })  # fmt: skip
                    yield Event("text", {"delta": question})
                elif gate.ready_to_place(pending, turn, message):
                    assert pending
                    async for event in self._place_confirmed(
                        tools, pending, usage, turn, message, cid, rules, remember, said,
                    ):  # fmt: skip
                        yield event
                else:
                    cart_error, cart = await tools.call("view_cart", {})
                    messages: list[dict[str, Any]] = [
                        {"role": "system", "content": system_prompt(profile)},
                        *start.history,
                        {
                            "role": "system",
                            "content": state_block(
                                None if cart_error else cart,
                                pending,
                                turn,
                                start.past_orders,
                                rules,
                                preview_dropped,
                                profile,
                                changed,
                            ),
                        },  # fmt: skip
                        {"role": "user", "content": message},
                    ]
                    schemas = await tools.tool_schemas()
                    replies = [m["content"] for m in start.history if m["role"] == "assistant"]
                    adding = Adding(
                        message, await catalog(),
                        last_reply=replies[-1] if replies else "",
                        earlier=[m["content"] for m in start.history if m["role"] == "user"],
                        shown=dict(start.cards_shown or {}),
                        cart={} if cart_error else cart,
                        past_orders=start.past_orders,
                    )  # fmt: skip
                    async for event in self._loop(
                        tools, messages, schemas, deadline, usage, said, turn, message,
                        lambda: pending, remember, cid, rules, profile, adding,
                    ):  # fmt: skip
                        yield event
                    async for event in self._auto_preview(
                        tools, usage, turn, cid, rules, lambda: pending, remember, said,
                    ):  # fmt: skip
                        yield event
                # Offer once to save new chat allergies, unless a preview awaits its yes.
                new = rules.not_in_profile(profile.allergens, profile.other_allergens)
                if new and pending is None:
                    rules.offered = [*rules.offered, *new]
                    await db(store.save_chat_rules, cid, rules.to_json())
                    offer = (
                        f"\n\nI'll keep avoiding {', '.join(new)} in this chat. To have every "
                        'order check it, say "save it" and I will add it to your profile.'
                    )
                    said.append(offer)
                    yield Event("save_offer", {"allergens": new})
                    yield Event("text", {"delta": offer})
        except LLMUnavailable as error:
            event = llm_error(error)
            error_code = event["code"]
            logger.warning("Genie unavailable reason=%s: %s", error.reason, error)
            yield Event("error", event)
        except TimeoutError:
            error_code = "GENIE_UNAVAILABLE"
            yield Event("error", {"code": error_code, "message": TIMEOUT_MESSAGE})
        except Exception:
            error_code = "INTERNAL_ERROR"
            logger.exception("Genie turn failed")
            yield Event("error", {"code": error_code, "message": INTERNAL_MESSAGE})
        finally:
            with CancelScope(shield=True):  # save even if the user closed the chat
                await db(store.finish_turn, cid, turn, "".join(said), {
                    "model": ", ".join(usage.models)[:100] or None,
                    "tokens_in": usage.tokens_in, "tokens_out": usage.tokens_out,
                    "cost_usd": round(usage.cost_usd, 6),
                    "latency_ms": round((time.monotonic() - started) * 1000),
                    "llm_calls": usage.llm_calls, "tool_calls": usage.tool_calls,
                    "error_code": error_code,
                })  # fmt: skip
        yield Event("done", {
            "conversation_id": str(cid), "turn": turn, "models": usage.models,
            "tokens_in": usage.tokens_in, "tokens_out": usage.tokens_out,
            "cost_usd": round(usage.cost_usd, 6), "llm_calls": usage.llm_calls,
            "tool_calls": usage.tool_calls, "waited_seconds": round(usage.waited_seconds, 1),
            "replaced_replies": usage.replaced,
            "latency_ms": round((time.monotonic() - started) * 1000),
        })  # fmt: skip

    async def _loop(
        self, tools: MCPTools, messages, schemas, deadline, usage: Usage, said: list[str],
        turn: int, message: str, current_pending, remember, cid: uuid.UUID, rules: ChatRules,
        profile: Profile, adding: Adding,
    ) -> AsyncIterator[Event]:  # fmt: skip
        for _ in range(settings.genie_max_llm_calls):
            if time.monotonic() > deadline - 5:
                break
            completion: Completion | None = None
            async for part in self.llm.stream(messages, schemas, deadline):
                if not isinstance(part, TextDelta):  # text is held until it is checked (C36)
                    completion = part
            assert completion is not None
            usage.add(completion)
            text = await self._checked(completion, messages, usage, rules, profile)
            if text:
                said.append(text)
                yield Event("text", {"delta": text})
            if not completion.tool_calls:
                if not text.strip():
                    fallback = "Sorry, I did not get that. Could you say it another way?"
                    said.append(fallback)
                    yield Event("text", {"delta": fallback})
                return
            messages.append({
                "role": "assistant",
                "content": text or None,
                "tool_calls": [
                    {"id": c.id, "type": "function",
                     "function": {"name": c.name, "arguments": c.arguments}}
                    for c in completion.tool_calls
                ],
            })  # fmt: skip
            for call in completion.tool_calls:
                async for event in self._tool(
                    tools, call, usage, turn, message, current_pending, remember, cid, messages,
                    deadline, rules, adding,
                ):  # fmt: skip
                    yield event
            if said and not said[-1].endswith(("\n", " ")):
                said.append("\n\n")
                yield Event("text", {"delta": "\n\n"})
        stuck = "I could not finish that in one go. Could you tell me a little more specifically?"
        said.append(stuck)
        yield Event("text", {"delta": stuck})

    async def _checked(
        self, completion: Completion, messages, usage: Usage, rules: ChatRules, profile: Profile
    ) -> str:
        """The model's text, if the chat has seen every dish, price and time in it. Otherwise a
        reply written by code, or nothing when tool calls follow (C36)."""
        text = completion.text
        if not text.strip():
            return text
        seen = grounding.Seen.of(messages[1:])  # all but the system prompt
        problems = grounding.unsupported(
            text, seen, await catalog(), (profile.budget, rules.max_total)
        )
        if not problems:
            return text
        usage.replaced += 1
        logger.warning("Genie reply replaced: it named %s, which the chat had not seen", problems)
        if completion.tool_calls:
            return ""
        cuisines = [] if usage.found else await db(store.cuisines_in, profile.city)
        return grounding.safe_reply(profile.city, cuisines, usage.found, usage.not_here)

    async def _remember_preview(self, data: dict[str, Any], turn: int, remember) -> Event:
        preview = gate.from_preview_result(data, turn)
        await remember(preview)
        return Event("preview", {
            "confirmation_id": preview.confirmation_id, "total": preview.total,
            "items": preview.items, "restaurant": preview.restaurant,
            "delivery_address": data.get("delivery_address"),
            "eta_minutes": (data.get("cart") or {}).get("eta_minutes"),
            "required_acknowledgements": preview.required_acks,
            "warnings": (data.get("cart") or {}).get("warnings", []),
            "expires_at": data.get("expires_at"),
        })  # fmt: skip

    async def _auto_preview(
        self, tools: MCPTools, usage: Usage, turn: int, cid: uuid.UUID, rules: ChatRules,
        current_pending, remember, said: list[str],
    ) -> AsyncIterator[Event]:  # fmt: skip
        """C34: the cart changed in this turn but Genie did not preview it, and asked instead
        ("Shall I preview?", or even "Shall I place the order?" with no preview). The code
        previews it, so the user sees the total and can say yes. Nothing is ordered: placing
        still needs that explicit yes in a later turn, checked by the gate."""
        if not usage.cart_changed or usage.previewed or current_pending() is not None:
            return
        arguments = rules.tool_arguments({})
        if await total_limit.check("preview_order", arguments, rules, tools, None, db):
            return  # over the chat's limit: the reply already has to deal with the cart
        usage.trace_ids += 1
        trace_id = f"{turn}.{usage.trace_ids}"
        yield Event("tool_call", {"id": trace_id, "name": "preview_order", "args": arguments,
                                  "auto": True})  # fmt: skip
        usage.tool_calls += 1
        is_error, data = await tools.call("preview_order", arguments)
        summary = shaping.summary("preview_order", data, is_error)
        await db(store.save_tool_call, cid, turn, "preview_order", arguments, summary)
        yield Event("tool_result", {"id": trace_id, "name": "preview_order", "ok": not is_error,
                                    "auto": True, "summary": summary,
                                    "code": data.get("code") if is_error else None})  # fmt: skip
        if is_error:  # an empty cart, or a dish the rules now refuse: nothing to show
            return
        yield await self._remember_preview(data, turn, remember)
        said.append(AUTO_PREVIEW_TEXT)
        yield Event("text", {"delta": AUTO_PREVIEW_TEXT})

    async def _place_confirmed(
        self, tools: MCPTools, pending: gate.PendingPreview, usage: Usage, turn: int,
        message: str, cid: uuid.UUID, rules: ChatRules, remember, said: list[str],
    ) -> AsyncIterator[Event]:  # fmt: skip
        """C38: an explicit yes to a preview that may be placed now. Code places it with that
        preview's id and exactly the flags it needs, and writes the reply from the result. The
        model is not called: on the live site it once answered the second yes with add_to_cart
        and preview_order, which replaced the preview the user had just confirmed."""
        arguments = gate.confirmed_arguments(pending)
        blocked = gate.check_place_order(arguments, pending, turn, message)
        code = None
        if not blocked and rules.max_total:  # the total the user stated in the chat (C29)
            blocked = await total_limit.check("place_order", arguments, rules, tools, pending, db)
            code = total_limit.CODE if blocked else None
        usage.trace_ids += 1
        trace_id = f"{turn}.{usage.trace_ids}"
        yield Event("tool_call", {"id": trace_id, "name": "place_order", "args": arguments,
                                  "auto": True})  # fmt: skip
        if blocked:
            await db(store.save_tool_call, cid, turn, "place_order", arguments, blocked)
            yield Event("tool_result", {"id": trace_id, "name": "place_order", "ok": False,
                                        "auto": True, "blocked": True, "code": code,
                                        "summary": blocked})  # fmt: skip
            is_error, data = True, {"code": code}
        else:
            usage.tool_calls += 1
            is_error, data = await asyncio.wait_for(tools.call("place_order", arguments), 30)
            summary = shaping.summary("place_order", data, is_error)
            await db(store.save_tool_call, cid, turn, "place_order", arguments, summary)
            yield Event("tool_result", {
                "id": trace_id, "name": "place_order", "ok": not is_error, "auto": True,
                "summary": summary, "code": data.get("code") if is_error else None,
            })  # fmt: skip
        await remember(None)  # placed, or it cannot be placed as it is: it is never retried
        already = is_error and data.get("code") == "CONFIRMATION_USED"
        order_id = (data.get("details") or {}).get("order_id") if already else None
        if order_id:
            # This preview already made an order (an earlier call timed out, but went through):
            # show that order and its tracking, never "nothing was ordered".
            async for event in self._auto_track(tools, order_id, usage, turn, cid):
                if event.type == "order":
                    is_error, data = False, event.data
                else:
                    yield event
        if already and is_error:  # no order id, or tracking failed: still never "nothing"
            reply = ('This order was already placed. Ask me "where is my order?" to follow it.'
                     + (f" Its id is {order_id}." if order_id else ""))  # fmt: skip
        elif is_error:
            reason = NOT_PLACED.get(str(data.get("code")), "the order service refused it")
            closed = data.get("code") == "RESTAURANT_CLOSED"
            offer = ("Shall I look for another restaurant?" if closed
                     else "Shall I make a new preview of your cart?")  # fmt: skip
            reply = f"I could not place the order: {reason}. Nothing was ordered. {offer}"
        else:
            yield Event("order_placed", {
                "order_id": data.get("id"), "status": data.get("status"),
                "total": data.get("total"), "eta_minutes": data.get("eta_minutes"),
                "restaurant_name": data.get("restaurant_name"),
            })  # fmt: skip
            reply = placed_reply(data, already=already)
        said.append(reply)
        yield Event("text", {"delta": reply})

    async def _auto_track(
        self, tools: MCPTools, order_id: str, usage: Usage, turn: int, cid: uuid.UUID
    ) -> AsyncIterator[Event]:
        """track_order, called by code and traced like any call. Yields the trace events, then
        an internal "order" event with the order if it was found; that one is not sent on."""
        arguments = {"order_id": order_id}
        usage.trace_ids += 1
        trace_id = f"{turn}.{usage.trace_ids}"
        yield Event("tool_call", {"id": trace_id, "name": "track_order", "args": arguments,
                                  "auto": True})  # fmt: skip
        usage.tool_calls += 1
        is_error, data = await asyncio.wait_for(tools.call("track_order", arguments), 30)
        summary = shaping.summary("track_order", data, is_error)
        await db(store.save_tool_call, cid, turn, "track_order", arguments, summary)
        yield Event("tool_result", {
            "id": trace_id, "name": "track_order", "ok": not is_error, "auto": True,
            "summary": summary, "code": data.get("code") if is_error else None,
        })  # fmt: skip
        if not is_error:
            yield Event("order", data)

    async def _tool(
        self, tools: MCPTools, call, usage: Usage, turn: int, message: str, current_pending,
        remember, cid: uuid.UUID, messages: list[dict[str, Any]], deadline: float,
        rules: ChatRules, adding: Adding,
    ) -> AsyncIterator[Event]:  # fmt: skip
        def answer(content: str) -> None:
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

        arguments = parse_arguments(call.arguments)
        if arguments is not None and call.name in CHECKED_TOOLS:
            arguments = rules.tool_arguments(arguments)  # the chat's rules, whatever the model sent
        usage.trace_ids += 1
        trace_id = f"{turn}.{usage.trace_ids}"
        yield Event("tool_call", {"id": trace_id, "name": call.name,
                                  "args": arguments or call.arguments})  # fmt: skip
        same = search_key(call.name, arguments)
        if same in usage.searches:
            # The same search again in this turn: its result is already in the messages (eval #5).
            earlier = usage.searches[same]
            note = (
                f"Not run again: this is the same search as call {earlier} in this turn, and its "
                "result above still applies. Change the filters, or reply to the user."
            )
            await db(store.save_tool_call, cid, turn, call.name, arguments or {}, note)
            answer(note)
            reused = {"id": trace_id, "name": call.name, "ok": True, "reused": earlier,
                      "summary": f"same as {earlier}"}  # fmt: skip
            yield Event("tool_result", reused)
            return
        if call.name == "search_restaurants" and usage.stop_searching:
            note = usage.stop_searching  # C35: no more searching in circles in this turn
            await db(store.save_tool_call, cid, turn, call.name, arguments or {}, note)
            answer(note)
            yield Event("tool_result", {"id": trace_id, "name": call.name, "ok": False,
                                        "blocked": True, "code": "SEARCH_STOPPED",
                                        "summary": note})  # fmt: skip
            return
        if usage.tool_calls >= settings.genie_max_tool_calls:
            answer("Not run: this turn's tool call limit is reached. Reply to the user now.")
            yield Event("tool_result", {"id": trace_id, "name": call.name, "ok": False,
                                        "summary": "limit reached"})  # fmt: skip
            return
        usage.tool_calls += 1
        if call.name == "preview_order":
            usage.previewed = True
        blocked = None
        if call.name not in TOOLS:
            blocked = f"Unknown tool {call.name!r}. Use one of: {', '.join(sorted(TOOLS))}."
        elif arguments is None:
            blocked = "The arguments were not a JSON object. Call the tool again with valid JSON."
        elif call.name == "place_order":
            blocked = gate.check_place_order(arguments, current_pending(), turn, message)
        code = None
        if not blocked and call.name == "add_to_cart":  # did they ask, and can they see it? (C39)
            dish = await db(store.dish_facts, str(arguments.get("dish_id", "")))
            if refused := adding.refusal(arguments, dish):
                code, blocked = refused
        if not blocked and rules.max_total:  # the total the user stated in the chat (C29)
            blocked = await total_limit.check(call.name, arguments, rules, tools,
                                              current_pending(), db)  # fmt: skip
            code = total_limit.CODE if blocked else None
        if blocked:
            await db(store.save_tool_call, cid, turn, call.name, arguments or {}, blocked)
            answer(blocked)
            yield Event("tool_result", {"id": trace_id, "name": call.name, "ok": False,
                                        "blocked": True, "code": code,
                                        "summary": blocked})  # fmt: skip
            return

        timeout = max(1.0, min(30.0, deadline - time.monotonic()))
        is_error, data = await asyncio.wait_for(tools.call(call.name, arguments), timeout)
        summary = shaping.summary(call.name, data, is_error)
        await db(store.save_tool_call, cid, turn, call.name, arguments, summary)
        yield Event("tool_result", {
            "id": trace_id, "name": call.name, "ok": not is_error, "summary": summary,
            "code": data.get("code") if is_error else None,
        })  # fmt: skip
        offered = [] if is_error else grounding.found_dishes(
            call.name, shaping.for_tool(call.name, data))  # fmt: skip
        note = ""
        if len(offered) > CARDS:
            last = offered[CARDS - 1]["id"]
            note = HIDDEN_NOTE.format(shown=CARDS, count=len(offered), last=last)
        answer(shaping.for_model(call.name, data, is_error, note))
        if same is not None and not is_error:
            usage.searches[same] = trace_id
        if call.name == "search_restaurants" and not is_error:
            usage.empty_searches = usage.empty_searches + 1 if found_nothing(data) else 0
            if (message := not_available(data)) is not None:
                usage.not_here = True
                usage.stop_searching = NOT_HERE.format(message=message)
            elif usage.empty_searches >= 2:
                usage.stop_searching = NOTHING_TWICE
        if not is_error and call.name in RESULT_TOOLS:
            if offered:
                usage.found = offered
                adding.show(offered)
                await db(store.save_cards_shown, cid, adding.shown)
            # For the web app's cards: exactly the cleaned data the model was given, nothing more.
            yield Event("results", {"id": trace_id, "tool": call.name,
                                    "data": shaping.for_tool(call.name, data)})  # fmt: skip

        if is_error:
            if data.get("code") in STALE_PREVIEW:
                await remember(None)
            return
        if call.name in ("add_to_cart", "view_cart"):
            adding.cart = data
            if call.name == "add_to_cart":
                usage.cart_changed = True
                if current_pending() is not None:
                    await remember(None)  # the cart changed: that preview no longer applies
            yield Event("cart", shaping.shrink(data))
        elif call.name == "preview_order":
            yield await self._remember_preview(data, turn, remember)
        elif call.name == "place_order":
            await remember(None)
            yield Event("order_placed", {
                "order_id": data.get("id"), "status": data.get("status"),
                "total": data.get("total"), "eta_minutes": data.get("eta_minutes"),
                "restaurant_name": data.get("restaurant_name"),
            })  # fmt: skip
