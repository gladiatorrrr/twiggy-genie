"""Genie's agent loop: the model proposes tool calls, code checks and runs them, results go back.

One turn:
  profile + earlier turns + current state + the user's message
  -> model -> (text, tool calls) -> gate -> MCP -> shortened results -> model -> ... -> reply
At most GENIE_MAX_TOOL_CALLS tool calls and GENIE_MAX_LLM_CALLS model calls, within
GENIE_TURN_SECONDS. Tool errors go back to the model so it can recover. Each step is yielded as
an event for the chat to show.

Two decisions are made by code, never by the model:
- place_order runs only if gate.check_place_order allows it;
- a total above the limit or the budget gets a separate question, written by code.
"""

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from anyio import CancelScope, to_thread

from app.config import settings
from app.db import SessionLocal
from app.genie import gate, shaping, store
from app.genie.llm import LLM, Completion, LLMUnavailable, TextDelta, parse_arguments
from app.genie.mcp_client import MCPTools
from app.genie.prompt import Profile, state_block, system_prompt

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
BUSY_MESSAGE = (
    "Genie is busy right now: the AI service has reached its limit. Please try again in a minute."
)
UNAVAILABLE_MESSAGE = "Genie could not reach the AI service. Please try again shortly."
TIMEOUT_MESSAGE = "That took too long. Please try again, perhaps with a shorter request."
INTERNAL_MESSAGE = (
    "Something went wrong on our side. Check your cart and orders before trying again."
)


@dataclass
class Event:
    type: str  # start, text, tool_call, tool_result, cart, preview, order_placed, error, done
    data: dict[str, Any]


@dataclass
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0
    llm_calls: int = 0
    tool_calls: int = 0
    waited_seconds: float = 0
    models: list[str] = field(default_factory=list)

    def add(self, completion: Completion) -> None:
        self.tokens_in += completion.tokens_in
        self.tokens_out += completion.tokens_out
        self.cost_usd += completion.cost_usd
        self.llm_calls += 1
        self.waited_seconds += completion.waited_seconds
        label = f"{completion.provider}:{completion.model}"
        if label not in self.models:
            self.models.append(label)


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
        yield Event("start", {"conversation_id": str(cid), "turn": turn})

        async def remember(new: gate.PendingPreview | None) -> None:
            nonlocal pending
            pending = new
            await db(store.save_pending, cid, new)

        try:
            async with MCPTools(token, self.mcp_url) as tools:
                if gate.needs_ack_question(pending, turn, message):
                    assert pending
                    question = gate.ack_question(pending, settings.high_value_limit, profile.budget)
                    said.append(question)
                    pending.ack_asked_turn = turn
                    await remember(pending)
                    yield Event("text", {"delta": question})
                else:
                    cart_error, cart = await tools.call("view_cart", {})
                    messages: list[dict[str, Any]] = [
                        {"role": "system", "content": system_prompt(profile)},
                        *start.history,
                        {
                            "role": "system",
                            "content": state_block(None if cart_error else cart, pending, turn),
                        },  # fmt: skip
                        {"role": "user", "content": message},
                    ]
                    schemas = await tools.tool_schemas()
                    async for event in self._loop(
                        tools, messages, schemas, deadline, usage, said, turn, message,
                        lambda: pending, remember, cid,
                    ):  # fmt: skip
                        yield event
        except LLMUnavailable as error:
            error_code = "GENIE_BUSY" if error.busy else "GENIE_UNAVAILABLE"
            logger.warning("Genie unavailable: %s", error)
            text = BUSY_MESSAGE if error.busy else UNAVAILABLE_MESSAGE
            yield Event("error", {"code": error_code, "message": text})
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
            "latency_ms": round((time.monotonic() - started) * 1000),
        })  # fmt: skip

    async def _loop(
        self, tools: MCPTools, messages, schemas, deadline, usage: Usage, said: list[str],
        turn: int, message: str, current_pending, remember, cid: uuid.UUID,
    ) -> AsyncIterator[Event]:  # fmt: skip
        for _ in range(settings.genie_max_llm_calls):
            if time.monotonic() > deadline - 5:
                break
            completion: Completion | None = None
            async for part in self.llm.stream(messages, schemas, deadline):
                if isinstance(part, TextDelta):
                    said.append(part.text)
                    yield Event("text", {"delta": part.text})
                else:
                    completion = part
            assert completion is not None
            usage.add(completion)
            if not completion.tool_calls:
                if not completion.text.strip():
                    fallback = "Sorry, I did not get that. Could you say it another way?"
                    said.append(fallback)
                    yield Event("text", {"delta": fallback})
                return
            messages.append({
                "role": "assistant",
                "content": completion.text or None,
                "tool_calls": [
                    {"id": c.id, "type": "function",
                     "function": {"name": c.name, "arguments": c.arguments}}
                    for c in completion.tool_calls
                ],
            })  # fmt: skip
            for call in completion.tool_calls:
                async for event in self._tool(
                    tools, call, usage, turn, message, current_pending, remember, cid, messages,
                    deadline,
                ):  # fmt: skip
                    yield event
            if said and not said[-1].endswith(("\n", " ")):
                said.append("\n\n")
                yield Event("text", {"delta": "\n\n"})
        stuck = "I could not finish that in one go. Could you tell me a little more specifically?"
        said.append(stuck)
        yield Event("text", {"delta": stuck})

    async def _tool(
        self, tools: MCPTools, call, usage: Usage, turn: int, message: str, current_pending,
        remember, cid: uuid.UUID, messages: list[dict[str, Any]], deadline: float,
    ) -> AsyncIterator[Event]:  # fmt: skip
        def answer(content: str) -> None:
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

        arguments = parse_arguments(call.arguments)
        yield Event("tool_call", {"name": call.name, "args": arguments or call.arguments})
        if usage.tool_calls >= settings.genie_max_tool_calls:
            answer("Not run: this turn's tool call limit is reached. Reply to the user now.")
            yield Event("tool_result", {"name": call.name, "ok": False, "summary": "limit reached"})
            return
        usage.tool_calls += 1
        blocked = None
        if call.name not in TOOLS:
            blocked = f"Unknown tool {call.name!r}. Use one of: {', '.join(sorted(TOOLS))}."
        elif arguments is None:
            blocked = "The arguments were not a JSON object. Call the tool again with valid JSON."
        elif call.name == "place_order":
            blocked = gate.check_place_order(arguments, current_pending(), turn, message)
        if blocked:
            await db(store.save_tool_call, cid, turn, call.name, arguments or {}, blocked)
            answer(blocked)
            yield Event("tool_result", {"name": call.name, "ok": False, "blocked": True,
                                        "summary": blocked})  # fmt: skip
            return

        timeout = max(1.0, min(30.0, deadline - time.monotonic()))
        is_error, data = await asyncio.wait_for(tools.call(call.name, arguments), timeout)
        summary = shaping.summary(call.name, data, is_error)
        await db(store.save_tool_call, cid, turn, call.name, arguments, summary)
        yield Event("tool_result", {"name": call.name, "ok": not is_error, "summary": summary})
        answer(shaping.for_model(call.name, data, is_error))

        if is_error:
            if data.get("code") in STALE_PREVIEW:
                await remember(None)
            return
        if call.name in ("add_to_cart", "view_cart"):
            if call.name == "add_to_cart" and current_pending() is not None:
                await remember(None)  # the cart changed: that preview no longer applies
            yield Event("cart", shaping.shrink(data))
        elif call.name == "preview_order":
            preview = gate.from_preview_result(data, turn)
            await remember(preview)
            yield Event("preview", {
                "confirmation_id": preview.confirmation_id, "total": preview.total,
                "items": preview.items, "restaurant": preview.restaurant,
                "delivery_address": data.get("delivery_address"),
                "eta_minutes": (data.get("cart") or {}).get("eta_minutes"),
                "required_acknowledgements": preview.required_acks,
                "warnings": (data.get("cart") or {}).get("warnings", []),
                "expires_at": data.get("expires_at"),
            })  # fmt: skip
        elif call.name == "place_order":
            await remember(None)
            yield Event("order_placed", {
                "order_id": data.get("id"), "status": data.get("status"),
                "total": data.get("total"), "eta_minutes": data.get("eta_minutes"),
                "restaurant_name": data.get("restaurant_name"),
            })  # fmt: skip
