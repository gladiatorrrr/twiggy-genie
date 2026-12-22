"""Guest users from "Try instantly", and the simulator speed saved on each order

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22 17:14:53.248816
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Orders placed before this ran at the old default speed, 1.
    op.add_column(
        "orders", sa.Column("simulator_speed", sa.Float(), server_default="1", nullable=False)
    )
    op.add_column(
        "users", sa.Column("is_guest", sa.Boolean(), server_default="false", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("users", "is_guest")
    op.drop_column("orders", "simulator_speed")
