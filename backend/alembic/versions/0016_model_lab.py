"""Model lab: champion/challenger status, stored model artifacts, drift events.

Existing model rows keep their meaning: the active row becomes the champion, the rest retired.

Revision ID: 0016_model_lab
Revises: 0015_market_regime
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0016_model_lab"
down_revision = "0015_market_regime"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "model_versions",
        sa.Column("status", sa.String(12), nullable=False, server_default="challenger"),
    )
    op.add_column("model_versions", sa.Column("promoted_at", sa.DateTime(), nullable=True))
    op.add_column("model_versions", sa.Column("promoted_by", sa.String(120), nullable=True))
    op.add_column("model_versions", sa.Column("approval_note", sa.Text(), nullable=True))
    op.execute(
        "UPDATE model_versions SET status = CASE WHEN is_active THEN 'champion' ELSE 'retired' END"
    )
    op.create_table(
        "model_artifacts",
        sa.Column(
            "version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("model_versions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "model_drift_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("horizon", sa.String(10), nullable=False),
        sa.Column("version", sa.String(60), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("metric", sa.String(80), nullable=False),
        sa.Column("value", sa.Numeric(12, 6), nullable=False),
        sa.Column("threshold", sa.Numeric(12, 6), nullable=False),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("detected_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("model_drift_events")
    op.drop_table("model_artifacts")
    op.drop_column("model_versions", "approval_note")
    op.drop_column("model_versions", "promoted_by")
    op.drop_column("model_versions", "promoted_at")
    op.drop_column("model_versions", "status")
