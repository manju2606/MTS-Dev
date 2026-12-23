"""MTS PRO backtest runs: summary and every trade for each run.

Revision ID: 0020_mts_pro_backtests
Revises: 0019_mts_pro
Create Date: 2026-12-23
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0020_mts_pro_backtests"
down_revision = "0019_mts_pro"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mts_pro_backtests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("interval", sa.String(8), nullable=False),
        sa.Column("lookback_days", sa.Integer(), nullable=False),
        sa.Column("symbols", sa.Integer(), nullable=False),
        sa.Column("days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("first_day", sa.String(12), nullable=True),
        sa.Column("last_day", sa.String(12), nullable=True),
        sa.Column("summary", postgresql.JSONB(), nullable=False),
        sa.Column("trades", postgresql.JSONB(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("mts_pro_backtests")
