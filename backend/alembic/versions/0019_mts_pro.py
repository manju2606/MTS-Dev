"""MTS PRO: its own agents and paper trades tables.

Revision ID: 0019_mts_pro
Revises: 0018_call_tracker
Create Date: 2026-12-23
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0019_mts_pro"
down_revision = "0018_call_tracker"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mts_pro_agents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("key", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("capital", sa.Numeric(14, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "mts_pro_trades",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("agent_key", sa.String(40), nullable=False),
        sa.Column("symbol", sa.String(50), nullable=False),
        sa.Column("side", sa.String(4), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("entry_time", sa.DateTime(), nullable=False),
        sa.Column("entry_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("stop", sa.Numeric(18, 4), nullable=False),
        sa.Column("target", sa.Numeric(18, 4), nullable=False),
        sa.Column("atr", sa.Numeric(18, 4), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("entry_index", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("exit_time", sa.DateTime(), nullable=True),
        sa.Column("exit_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("exit_reason", sa.String(20), nullable=True),
        sa.Column("gross_pnl", sa.Numeric(14, 2), nullable=True),
        sa.Column("cost", sa.Numeric(14, 2), nullable=True),
        sa.Column("net_pnl", sa.Numeric(14, 2), nullable=True),
    )
    op.create_index("ix_mts_pro_trades_agent_key", "mts_pro_trades", ["agent_key"])
    op.create_index("ix_mts_pro_trades_trade_date", "mts_pro_trades", ["trade_date"])


def downgrade() -> None:
    op.drop_index("ix_mts_pro_trades_trade_date", table_name="mts_pro_trades")
    op.drop_index("ix_mts_pro_trades_agent_key", table_name="mts_pro_trades")
    op.drop_table("mts_pro_trades")
    op.drop_table("mts_pro_agents")
