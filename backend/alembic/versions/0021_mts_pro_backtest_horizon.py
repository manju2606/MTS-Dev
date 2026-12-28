"""MTS PRO backtest runs: horizon (intraday or daily).

Revision ID: 0021_mts_pro_backtest_horizon
Revises: 0020_mts_pro_backtests
Create Date: 2026-12-23
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0021_mts_pro_backtest_horizon"
down_revision = "0020_mts_pro_backtests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "mts_pro_backtests",
        sa.Column("horizon", sa.String(12), nullable=False, server_default="intraday"),
    )


def downgrade() -> None:
    op.drop_column("mts_pro_backtests", "horizon")
