"""Genie's database work: conversations, messages, the pending preview, and per-user limits.

Synchronous like the rest of the app; the agent calls these through a thread. Every function takes
the user id and only ever touches that user's rows.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.core.errors import AppError, ErrorCode
from app.genie.gate import PendingPreview
from app.models import GenieConversation, GenieMessage

BUSY_TIMEOUT = timedelta(seconds=150)  # longer than any turn: a crashed turn frees itself


@dataclass
class TurnStart:
    conversation_id: uuid.UUID
    turn: int
    pending: PendingPreview | None
    history: list[dict[str, str]]  # earlier turns, as plain user and assistant text


def check_rate_limit(db: Session, user_id: uuid.UUID, now: datetime) -> None:
    """Counted in Postgres, so the limit holds across instances and restarts."""
    sent = (
        select(func.count())
        .select_from(GenieMessage)
        .join(GenieConversation, GenieConversation.id == GenieMessage.conversation_id)
        .where(GenieConversation.user_id == user_id, GenieMessage.role == "user")
    )
    for window, limit in (
        (timedelta(minutes=1), settings.genie_turns_per_minute),
        (timedelta(days=1), settings.genie_turns_per_day),
    ):
        if db.scalar(sent.where(GenieMessage.created_at > now - window)) >= limit:
            seconds = int(window.total_seconds())
            raise AppError(
                ErrorCode.RATE_LIMITED,
                f"Too many messages to Genie: at most {limit} per "
                f"{'minute' if seconds == 60 else 'day'}. Try again later.",
                details={"retry_after_seconds": seconds},
                headers={"Retry-After": str(seconds)},
            )


def start_turn(
    db: Session, user_id: uuid.UUID, conversation_id: uuid.UUID | None, message: str
) -> TurnStart:
    """Find or create the conversation, claim it for this turn, and save the user's message."""
    now = datetime.now(UTC)
    check_rate_limit(db, user_id, now)
    if conversation_id is None:
        conversation = GenieConversation(user_id=user_id)
        db.add(conversation)
        db.flush()
    else:
        conversation = db.scalar(
            select(GenieConversation).where(
                GenieConversation.id == conversation_id, GenieConversation.user_id == user_id
            )
        )
        if conversation is None:  # another user's id looks exactly like a missing one
            raise AppError(
                ErrorCode.CONVERSATION_NOT_FOUND,
                "No such conversation. Leave out conversation_id to start a new one.",
            )
    # Claim it: only one turn at a time, or a stale claim from a crashed turn.
    claimed = db.execute(
        update(GenieConversation)
        .where(
            GenieConversation.id == conversation.id,
            (GenieConversation.busy_since.is_(None))
            | (GenieConversation.busy_since < now - BUSY_TIMEOUT),
        )
        .values(busy_since=now, turn_count=GenieConversation.turn_count + 1)
        .returning(GenieConversation.turn_count)
    ).scalar()
    if claimed is None:
        raise AppError(
            ErrorCode.TURN_IN_PROGRESS,
            "Genie is still answering your last message in this conversation. Wait for it.",
        )
    db.refresh(conversation)
    history = earlier_turns(db, conversation.id, claimed)
    db.add(
        GenieMessage(conversation_id=conversation.id, turn=claimed, role="user", content=message)
    )
    db.commit()
    return TurnStart(
        conversation.id, claimed, PendingPreview.from_json(conversation.pending_preview), history
    )


def earlier_turns(db: Session, conversation_id: uuid.UUID, turn: int) -> list[dict[str, str]]:
    """The last few turns as text. Tool results are left out: the state block has what matters."""
    first = turn - settings.genie_history_turns
    rows = db.scalars(
        select(GenieMessage)
        .where(
            GenieMessage.conversation_id == conversation_id,
            GenieMessage.turn >= first,
            GenieMessage.turn < turn,
            GenieMessage.role.in_(("user", "assistant")),
        )
        .order_by(GenieMessage.id)
    )
    return [{"role": row.role, "content": row.content} for row in rows if row.content]


def save_pending(db: Session, conversation_id: uuid.UUID, pending: PendingPreview | None) -> None:
    db.execute(
        update(GenieConversation)
        .where(GenieConversation.id == conversation_id)
        .values(pending_preview=pending.to_json() if pending else None)
    )
    db.commit()


def save_tool_call(
    db: Session,
    conversation_id: uuid.UUID,
    turn: int,
    name: str,
    arguments: dict[str, Any],
    summary: str,
) -> None:
    db.add(
        GenieMessage(conversation_id=conversation_id, turn=turn, role="tool", content=summary,
                     tool_name=name[:64], tool_args=arguments)
    )  # fmt: skip
    db.commit()


def finish_turn(
    db: Session, conversation_id: uuid.UUID, turn: int, text: str, usage: dict[str, Any]
) -> None:
    """Save Genie's reply with what the turn used, and release the conversation."""
    db.add(GenieMessage(conversation_id=conversation_id, turn=turn, role="assistant",
                        content=text, **usage))  # fmt: skip
    db.execute(
        update(GenieConversation)
        .where(GenieConversation.id == conversation_id)
        .values(busy_since=None)
    )
    db.commit()
