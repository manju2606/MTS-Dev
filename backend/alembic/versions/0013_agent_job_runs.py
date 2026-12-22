"""Agent job run log: one row per scheduled agent run (ran, skipped or failed).

Revision ID: 0013_agent_job_runs
Revises: 0012_research_jobs
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0013_agent_job_runs"
down_revision = "0012_research_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_job_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("job_id", sa.String(60), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
    )
    op.create_index("ix_agent_job_runs_job_started", "agent_job_runs", ["job_id", "started_at"])


def downgrade() -> None:
    op.drop_index("ix_agent_job_runs_job_started", table_name="agent_job_runs")
    op.drop_table("agent_job_runs")
