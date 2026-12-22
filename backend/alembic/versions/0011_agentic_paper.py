"""Agentic paper-trading tables (simulated trading only).

Creates the paper portfolio, order, position, trade and ledger tables, plus prediction
tracking, risk events, activity logs, email queue, model versions, scanner runs and
market-data health. No table here is connected to a broker.

Revision ID: 0011_agentic_paper
Revises: 0010_breakout_beta
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0011_agentic_paper"
down_revision = "0010_breakout_beta"
branch_labels = None
depends_on = None

MONEY = sa.Numeric(18, 4)


def _uuid_pk() -> sa.Column:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True)


def upgrade() -> None:
    op.create_table(
        "paper_portfolios",
        _uuid_pk(),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("starting_capital", MONEY, nullable=False),
        sa.Column("cash", MONEY, nullable=False),
        sa.Column("peak_equity", MONEY, nullable=False),
        sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("emergency_stop", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "ai_predictions",
        _uuid_pk(),
        sa.Column("symbol", sa.String(50), nullable=False),
        sa.Column("horizon", sa.String(10), nullable=False),
        sa.Column("predicted_at", sa.DateTime(), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("reference_price", MONEY, nullable=False),
        sa.Column("predicted_price", MONEY, nullable=True),
        sa.Column("expected_return_pct", sa.Numeric(9, 4), nullable=True),
        sa.Column("prob_up", sa.Numeric(6, 4), nullable=True),
        sa.Column("prob_down", sa.Numeric(6, 4), nullable=True),
        sa.Column("prob_neutral", sa.Numeric(6, 4), nullable=True),
        sa.Column("ai_score", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(6), nullable=False),
        sa.Column("model_version", sa.String(60), nullable=True),
        sa.Column("feature_snapshot", postgresql.JSONB(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=False),
    )
    op.create_index("ix_ai_predictions_symbol_time", "ai_predictions", ["symbol", "predicted_at"])
    op.create_table(
        "prediction_outcomes",
        _uuid_pk(),
        sa.Column(
            "prediction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ai_predictions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("evaluated_at", sa.DateTime(), nullable=False),
        sa.Column("actual_price", MONEY, nullable=False),
        sa.Column("actual_return_pct", sa.Numeric(9, 4), nullable=False),
        sa.Column("direction_correct", sa.Boolean(), nullable=False),
        sa.Column("abs_error_pct", sa.Numeric(9, 4), nullable=True),
        sa.Column("target_hit", sa.Boolean(), nullable=True),
        sa.Column("stop_hit", sa.Boolean(), nullable=True),
    )
    op.create_table(
        "paper_orders",
        _uuid_pk(),
        sa.Column(
            "portfolio_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("paper_portfolios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "prediction_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("ai_predictions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("symbol", sa.String(50), nullable=False),
        sa.Column("sector", sa.String(80), nullable=False),
        sa.Column("side", sa.String(4), nullable=False),
        sa.Column("product", sa.String(4), nullable=False),
        sa.Column("order_type", sa.String(10), nullable=False),
        sa.Column("strategy", sa.String(40), nullable=False),
        sa.Column("model_version", sa.String(60), nullable=True),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("filled_quantity", sa.Integer(), nullable=False),
        sa.Column("requested_price", MONEY, nullable=True),
        sa.Column("executed_price", MONEY, nullable=True),
        sa.Column("fees", MONEY, nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("portfolio_id", "idempotency_key", name="uq_paper_orders_idem"),
    )
    op.create_index("ix_paper_orders_portfolio_symbol", "paper_orders", ["portfolio_id", "symbol"])
    op.create_table(
        "paper_positions",
        _uuid_pk(),
        sa.Column(
            "portfolio_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("paper_portfolios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "entry_order_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("paper_orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("symbol", sa.String(50), nullable=False),
        sa.Column("sector", sa.String(80), nullable=False),
        sa.Column("side", sa.String(4), nullable=False),
        sa.Column("product", sa.String(4), nullable=False),
        sa.Column("strategy", sa.String(40), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("original_quantity", sa.Integer(), nullable=False),
        sa.Column("avg_entry", MONEY, nullable=False),
        sa.Column("stop_loss", MONEY, nullable=False),
        sa.Column("target1", MONEY, nullable=False),
        sa.Column("target2", MONEY, nullable=False),
        sa.Column("target1_hit", sa.Boolean(), nullable=False),
        sa.Column("invested", MONEY, nullable=False),
        sa.Column("realized_pnl", MONEY, nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("opened_at", sa.DateTime(), nullable=False),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
    )
    op.create_index(
        "ix_paper_positions_portfolio_open", "paper_positions", ["portfolio_id", "is_open"]
    )
    op.create_table(
        "paper_trades",
        _uuid_pk(),
        sa.Column(
            "portfolio_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("paper_portfolios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "position_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("paper_positions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("symbol", sa.String(50), nullable=False),
        sa.Column("strategy", sa.String(40), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("entry_price", MONEY, nullable=False),
        sa.Column("exit_price", MONEY, nullable=False),
        sa.Column("exit_reason", sa.String(12), nullable=False),
        sa.Column("gross_pnl", MONEY, nullable=False),
        sa.Column("fees", MONEY, nullable=False),
        sa.Column("net_pnl", MONEY, nullable=False),
        sa.Column("closed_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_paper_trades_portfolio", "paper_trades", ["portfolio_id"])
    op.create_index("ix_paper_trades_closed_at", "paper_trades", ["closed_at"])
    op.create_table(
        "paper_transactions",
        _uuid_pk(),
        sa.Column(
            "portfolio_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("paper_portfolios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("symbol", sa.String(50), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("cash_delta", MONEY, nullable=False),
        sa.Column("ref", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index(
        "ix_paper_transactions_portfolio", "paper_transactions", ["portfolio_id", "created_at"]
    )
    op.create_table(
        "paper_pnl_history",
        _uuid_pk(),
        sa.Column(
            "portfolio_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("paper_portfolios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("equity", MONEY, nullable=False),
        sa.Column("cash", MONEY, nullable=False),
        sa.Column("realized_pnl_day", MONEY, nullable=False),
        sa.UniqueConstraint("portfolio_id", "as_of", name="uq_paper_pnl_day"),
    )
    op.create_table(
        "agent_activity_logs",
        _uuid_pk(),
        sa.Column("agent", sa.String(40), nullable=False),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("symbol", sa.String(50), nullable=True),
        sa.Column("detail", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_agent_activity_created", "agent_activity_logs", ["created_at"])
    op.create_table(
        "risk_events",
        _uuid_pk(),
        sa.Column(
            "portfolio_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("paper_portfolios.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("symbol", sa.String(50), nullable=True),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "email_notifications",
        _uuid_pk(),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=False),
        sa.Column("recipient", sa.String(200), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("dedupe_key", sa.String(160), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "model_versions",
        _uuid_pk(),
        sa.Column("horizon", sa.String(10), nullable=False),
        sa.Column("version", sa.String(60), nullable=False),
        sa.Column("algorithm", sa.String(20), nullable=False),
        sa.Column("trained_at", sa.DateTime(), nullable=False),
        sa.Column("train_rows", sa.Integer(), nullable=False),
        sa.Column("metrics", postgresql.JSONB(), nullable=False),
        sa.Column("feature_names", postgresql.JSONB(), nullable=False),
        sa.Column("artifact_path", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("horizon", "version", name="uq_model_version"),
    )
    op.create_table(
        "scanner_runs",
        _uuid_pk(),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("universe_size", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("summary", postgresql.JSONB(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
    )
    op.create_table(
        "market_data_health",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
    )
    op.create_index("ix_market_data_health_checked", "market_data_health", ["checked_at"])
    op.create_table(
        "market_daily_ohlcv",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("symbol", sa.String(50), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("open", MONEY, nullable=False),
        sa.Column("high", MONEY, nullable=False),
        sa.Column("low", MONEY, nullable=False),
        sa.Column("close", MONEY, nullable=False),
        sa.Column("volume", sa.BigInteger(), nullable=False),
        sa.Column("source", sa.String(30), nullable=False),
        sa.UniqueConstraint("symbol", "trade_date", name="uq_market_daily_symbol_date"),
    )


def downgrade() -> None:
    for table in [
        "market_daily_ohlcv",
        "market_data_health",
        "scanner_runs",
        "model_versions",
        "email_notifications",
        "risk_events",
        "agent_activity_logs",
        "paper_pnl_history",
        "paper_transactions",
        "paper_trades",
        "paper_positions",
        "paper_orders",
        "prediction_outcomes",
        "ai_predictions",
        "paper_portfolios",
    ]:
        op.drop_table(table)
