"""Genie's database work: conversations, messages, the pending preview, and per-user limits.

Synchronous like the rest of the app; the agent calls these through a thread. Every function takes
the user id and only ever touches that user's rows.
"""

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.core import ids
from app.core.errors import AppError, ErrorCode
from app.core.order_status import OrderStatus
from app.genie.gate import PendingPreview
from app.models import Dish, GenieConversation, GenieMessage, Restaurant, User
from app.schemas.user import ProfileUpdate
from app.services.orders import list_orders
from app.services.users import update_profile

BUSY_TIMEOUT = timedelta(seconds=150)  # longer than any turn: a crashed turn frees itself


@dataclass
class TurnStart:
    conversation_id: uuid.UUID
    turn: int
    pending: PendingPreview | None
    history: list[dict[str, str]]  # earlier turns, as plain user and assistant text
    past_orders: list[dict[str, Any]] = field(default_factory=list)  # for "your usual"
    user_id: uuid.UUID | None = None
    chat_rules: dict[str, Any] | None = None  # see genie/chat_rules.py
    profile_seen: dict[str, Any] | None = None  # the profile the last turn ran with
    cards_shown: dict[str, str] | None = None  # dish id -> name (genie/adding.py)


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
        conversation.id,
        claimed,
        PendingPreview.from_json(conversation.pending_preview),
        history,
        past_orders(db, user_id),
        user_id,
        conversation.chat_rules,
        conversation.profile_seen,
        conversation.cards_shown,
    )


def past_orders(db: Session, user_id: uuid.UUID, count: int = 3) -> list[dict[str, Any]]:
    """The user's latest orders, for "your usual".

    Read here, not through a tool, so the MCP server keeps exactly the 8 tools of the contract.
    Read-only and only this user's rows; ordering it again still goes through add_to_cart, which
    checks diet, allergens and availability again, and through the confirmation gate.
    """
    user = db.get(User, user_id)
    assert user is not None
    recent = [o for o in list_orders(db, user, 10) if o.status != OrderStatus.CANCELLED]
    return [
        {
            "date": order.placed_at.date().isoformat(),
            "restaurant": order.restaurant_name[:60],
            "restaurant_id": order.restaurant_id,
            "items": [
                {"id": line.dish_id, "name": line.name[:60], "quantity": line.quantity}
                for line in order.items
            ],
            "total": order.total,
        }
        for order in recent[:count]
    ]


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


def save_profile_seen(db: Session, conversation_id: uuid.UUID, profile: dict[str, Any]) -> None:
    db.execute(
        update(GenieConversation)
        .where(GenieConversation.id == conversation_id)
        .values(profile_seen=profile)
    )
    db.commit()


def save_cards_shown(db: Session, conversation_id: uuid.UUID, cards: dict[str, str]) -> None:
    db.execute(
        update(GenieConversation)
        .where(GenieConversation.id == conversation_id)
        .values(cards_shown=cards)
    )
    db.commit()


def save_chat_rules(db: Session, conversation_id: uuid.UUID, rules: dict[str, Any]) -> None:
    db.execute(
        update(GenieConversation)
        .where(GenieConversation.id == conversation_id)
        .values(chat_rules=rules)
    )
    db.commit()


def save_allergies_to_profile(db: Session, user_id: uuid.UUID, allergies: list[str]) -> User:
    """Called only after the user's explicit "save it". Adds to the profile, never removes."""
    user = db.get(User, user_id)
    assert user is not None
    current = [*(a.value for a in user.allergens), *user.other_allergens]
    return update_profile(
        db, user, ProfileUpdate(allergens=list(dict.fromkeys(current + allergies)))
    )


def dish_facts(db: Session, dish_id: str) -> dict[str, Any] | None:
    """A dish's id, name, price and restaurant, for the checks before
    add_to_cart. Catalog data only."""
    dish = db.get(Dish, ids.dish_id(dish_id))
    if dish is None:
        return None
    return {"id": dish.id, "name": dish.display_name, "price": dish.price,
            "restaurant_id": dish.restaurant_id,
            "restaurant": db.get_one(Restaurant, dish.restaurant_id).name}  # fmt: skip


def dish_names(db: Session) -> list[str]:
    """Every dish name in the catalog, without its variant: "Masala Dosa (Large)" gives
    "masala dosa". For the reply check (C36)."""
    names = db.scalars(select(Dish.display_name).distinct())
    return sorted({re.sub(r"\s*\(.*\)$", "", name).strip().lower() for name in names})


def cuisines_in(db: Session, city: str) -> list[str]:
    query = select(Restaurant.cuisine).where(Restaurant.city == city).distinct()
    return sorted(db.scalars(query))
