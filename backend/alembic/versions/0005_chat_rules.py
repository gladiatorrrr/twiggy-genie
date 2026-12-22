"""Allergies and diet stated in a chat: on the conversation, and on each confirmation

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22 19:05:00.000000
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "genie_conversations",
        sa.Column("chat_rules", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "order_confirmations",
        sa.Column("extra_rules", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("order_confirmations", "extra_rules")
    op.drop_column("genie_conversations", "chat_rules")
