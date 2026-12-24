"""The dishes each Genie conversation has shown as cards: only these, or a dish the user named,
may be added to the cart

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-24 10:00:00.000000
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "genie_conversations",
        sa.Column("cards_shown", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("genie_conversations", "cards_shown")
