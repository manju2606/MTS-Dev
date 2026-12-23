"""BTST call book: one row per eligible BTST-intel call, resolved on the next session.

Revision ID: 0017_btst_calls
Revises: 0016_model_lab
Create Date: 2026-12-23
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0017_btst_calls"
down_revision = "0016_model_lab"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "btst_calls",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("symbol", sa.String(50), nullable=False),
        sa.Column("call_date", sa.Date(), nullable=False),
        sa.Column("call_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("stop", sa.Numeric(18, 4), nullable=False),
        sa.Column("target", sa.Numeric(18, 4), nullable=False),
        sa.Column("target_pct", sa.Numeric(9, 4), nullable=False),
        sa.Column("target_days", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("factors", postgresql.JSONB(), nullable=True),
        sa.Column("status", sa.String(10), nullable=False, server_default="OPEN"),
        sa.Column("exit_date", sa.Date(), nullable=True),
        sa.Column("exit_price", sa.Numeric(18, 4), nullable=True),
        sa.Column("return_pct", sa.Numeric(9, 4), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("symbol", "call_date", name="uq_btst_calls_symbol_day"),
    )
    op.create_index("ix_btst_calls_call_date", "btst_calls", ["call_date"])


def downgrade() -> None:
    op.drop_index("ix_btst_calls_call_date", table_name="btst_calls")
    op.drop_table("btst_calls")
