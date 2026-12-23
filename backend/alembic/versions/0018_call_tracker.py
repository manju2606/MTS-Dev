"""Call tracker: BTST and swing calls share one table, with a horizon and a target date.

Revision ID: 0018_call_tracker
Revises: 0017_btst_calls
Create Date: 2026-12-23
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0018_call_tracker"
down_revision = "0017_btst_calls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "btst_calls",
        sa.Column("horizon", sa.String(10), nullable=False, server_default="btst"),
    )
    op.add_column("btst_calls", sa.Column("target_date", sa.Date(), nullable=True))
    op.drop_constraint("uq_btst_calls_symbol_day", "btst_calls", type_="unique")
    op.create_unique_constraint(
        "uq_call_horizon_symbol_day", "btst_calls", ["horizon", "symbol", "call_date"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_call_horizon_symbol_day", "btst_calls", type_="unique")
    op.create_unique_constraint("uq_btst_calls_symbol_day", "btst_calls", ["symbol", "call_date"])
    op.drop_column("btst_calls", "target_date")
    op.drop_column("btst_calls", "horizon")
