"""Genie's memory: conversations and messages, in Postgres, so any instance can continue one."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class GenieConversation(Base):
    """One chat. pending_preview is what the confirmation gate checks before place_order."""

    __tablename__ = "genie_conversations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    turn_count: Mapped[int] = mapped_column(default=0)
    # The latest preview_order result shown to the user, and the turns it was shown and asked in.
    pending_preview: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Allergies and diet the user stated in this chat, found by code (genie/chat_rules.py).
    # Only ever added to, unless the user says one is wrong. Sent with every safety-checked tool.
    chat_rules: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # The profile (diet, allergies, city, budget) the last turn ran with. When it differs from
    # the profile now, the state block says so: earlier replies in the history used the old one.
    profile_seen: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Every dish shown to the user as a card in this chat: id -> name (genie/adding.py).
    cards_shown: Mapped[dict[str, str] | None] = mapped_column(JSONB)
    # Set while a turn runs, so two turns of one conversation cannot interleave.
    busy_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class GenieMessage(Base):
    """A user message, Genie's reply, or a tool call made during a turn (kept for the trace)."""

    __tablename__ = "genie_messages"
    __table_args__ = (Index("ix_genie_messages_conversation_turn", "conversation_id", "turn"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("genie_conversations.id", ondelete="CASCADE")
    )
    turn: Mapped[int]
    role: Mapped[str] = mapped_column(String(16))  # user, assistant or tool
    content: Mapped[str]
    tool_name: Mapped[str | None] = mapped_column(String(64))
    tool_args: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # On assistant messages: what the turn used.
    model: Mapped[str | None] = mapped_column(String(100))
    tokens_in: Mapped[int | None]
    tokens_out: Mapped[int | None]
    cost_usd: Mapped[float | None]
    latency_ms: Mapped[int | None]
    llm_calls: Mapped[int | None]
    tool_calls: Mapped[int | None]
    error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
