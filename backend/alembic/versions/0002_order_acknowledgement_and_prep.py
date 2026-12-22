"""budget acknowledgement on confirmations, prep time on orders

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21 20:30:00
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # No default is needed: before this version nothing could create confirmations or orders.
    op.add_column(
        "order_confirmations", sa.Column("requires_budget_ack", sa.Boolean(), nullable=False)
    )
    op.add_column("orders", sa.Column("prep_minutes", sa.Integer(), nullable=False))


def downgrade() -> None:
    op.drop_column("orders", "prep_minutes")
    op.drop_column("order_confirmations", "requires_budget_ack")
