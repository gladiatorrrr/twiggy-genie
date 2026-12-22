"""The profile each Genie conversation last ran with, to tell the model when it changed

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22 19:40:00.000000
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "genie_conversations",
        sa.Column("profile_seen", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("genie_conversations", "profile_seen")
