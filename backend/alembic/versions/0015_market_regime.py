"""Market regime history: one rule-based regime per trading day.

Revision ID: 0015_market_regime
Revises: 0014_agent_settings
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0015_market_regime"
down_revision = "0014_agent_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "market_regime_history",
        sa.Column("as_of", sa.Date(), primary_key=True),
        sa.Column("trend", sa.String(20), nullable=False),
        sa.Column("volatility", sa.String(30), nullable=False),
        sa.Column("confidence", sa.String(8), nullable=False),
        sa.Column("evidence", postgresql.JSONB(), nullable=False),
        sa.Column("computed_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("market_regime_history")
