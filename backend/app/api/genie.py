"""POST /api/genie/chat: talk to Genie. The reply streams as server-sent events."""

import json
import uuid
from collections.abc import AsyncIterator
from functools import cache

from anyio import to_thread
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser
from app.config import settings
from app.core.errors import AppError, ErrorCode
from app.db import SessionLocal
from app.genie import store
from app.genie.agent import Genie
from app.genie.llm import LLM, ChainLLM, providers_from_settings
from app.genie.prompt import Profile

router = APIRouter(prefix="/api/genie", tags=["genie"])


class ChatRequest(BaseModel):
    conversation_id: uuid.UUID | None = Field(
        default=None, description="Leave out to start a new conversation"
    )
    message: str = Field(min_length=1, max_length=2000)


@cache
def default_llm() -> LLM:
    providers = providers_from_settings(settings)
    if not providers:
        raise AppError(
            ErrorCode.GENIE_UNAVAILABLE, "Genie is not set up on this server: no LLM API key."
        )
    return ChainLLM(providers, settings)


def get_llm() -> LLM:
    """Tests replace this with a scripted model."""
    return default_llm()


def sse(event_type: str, data: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post(
    "/chat",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Server-sent events"}},
)
async def chat(body: ChatRequest, request: Request, user: CurrentUser) -> StreamingResponse:
    """Send one message. Events: start, text, tool_call, tool_result, cart, preview,
    order_placed, error, done. Genie never orders without an explicit yes to a preview it showed.
    """
    llm = get_llm()
    token = request.headers["authorization"].partition(" ")[2].strip()
    profile = Profile(
        name=user.name,
        diet=user.diet.value,
        allergens=[a.value for a in user.allergens],
        other_allergens=list(user.other_allergens),
        city=user.city,
        address=user.address_line,
        budget=user.default_budget,
    )

    def begin() -> store.TurnStart:
        with SessionLocal() as db:
            return store.start_turn(db, user.id, body.conversation_id, body.message)

    start = await to_thread.run_sync(begin)  # limits, ownership, one turn at a time: plain errors
    genie = Genie(llm, settings.genie_mcp_url)

    async def events() -> AsyncIterator[str]:
        async for event in genie.run_turn(start, profile, token, body.message):
            yield sse(event.type, event.data)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
