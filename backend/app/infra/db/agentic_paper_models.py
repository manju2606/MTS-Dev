"""ORM models for the agentic paper-trading engine (simulated trading only).

Every table here is paper-only. Nothing in this module talks to a broker.
Money columns use Numeric so ledger and portfolio arithmetic stays exact.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infra.db.models import Base

IST = ZoneInfo("Asia/Kolkata")


def ist_now() -> datetime:
    """Current Asia/Kolkata wall-clock time, stored without a zone like every agentic timestamp."""
    return datetime.now(IST).replace(tzinfo=None)


MONEY = Numeric(18, 4)


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class PaperPortfolioORM(Base):
    __tablename__ = "paper_portfolios"

    id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String(100), nullable=False, default="Agentic Paper")
    starting_capital: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    cash: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    peak_equity: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    emergency_stop: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)


class PaperOrderORM(Base):
    __tablename__ = "paper_orders"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "idempotency_key", name="uq_paper_orders_idem"),
        Index("ix_paper_orders_portfolio_symbol", "portfolio_id", "symbol"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("paper_portfolios.id", ondelete="CASCADE"), nullable=False
    )
    prediction_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("ai_predictions.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    sector: Mapped[str] = mapped_column(String(80), nullable=False, default="UNKNOWN")
    side: Mapped[str] = mapped_column(String(4), nullable=False)  # BUY | SELL
    product: Mapped[str] = mapped_column(String(4), nullable=False)  # MIS | CNC
    order_type: Mapped[str] = mapped_column(
        String(10), nullable=False
    )  # MARKET | LIMIT | BTST_OPEN
    strategy: Mapped[str] = mapped_column(String(40), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    filled_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    requested_price: Mapped[Decimal | None] = mapped_column(MONEY, nullable=True)
    executed_price: Mapped[Decimal | None] = mapped_column(MONEY, nullable=True)
    fees: Mapped[Decimal] = mapped_column(MONEY, nullable=False, default=0)
    status: Mapped[str] = mapped_column(
        String(12), nullable=False
    )  # PENDING|FILLED|PARTIAL|REJECTED|CANCELLED
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)


class PaperPositionORM(Base):
    __tablename__ = "paper_positions"
    __table_args__ = (Index("ix_paper_positions_portfolio_open", "portfolio_id", "is_open"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("paper_portfolios.id", ondelete="CASCADE"), nullable=False
    )
    entry_order_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("paper_orders.id", ondelete="RESTRICT"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    sector: Mapped[str] = mapped_column(String(80), nullable=False, default="UNKNOWN")
    side: Mapped[str] = mapped_column(String(4), nullable=False)
    product: Mapped[str] = mapped_column(String(4), nullable=False)
    strategy: Mapped[str] = mapped_column(String(40), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    original_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_entry: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    stop_loss: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    target1: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    target2: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    target1_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    invested: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    realized_pnl: Mapped[Decimal] = mapped_column(MONEY, nullable=False, default=0)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PaperTradeORM(Base):
    """A closed round trip (or a closed partial leg), used for performance analytics."""

    __tablename__ = "paper_trades"

    id: Mapped[uuid.UUID] = _uuid_pk()
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("paper_portfolios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("paper_positions.id", ondelete="CASCADE"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    strategy: Mapped[str] = mapped_column(String(40), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    entry_price: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    exit_price: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    exit_reason: Mapped[str] = mapped_column(
        String(12), nullable=False
    )  # STOP|TARGET1|TARGET2|MANUAL
    gross_pnl: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    fees: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    net_pnl: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    closed_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now, index=True)


class PaperTransactionORM(Base):
    """Immutable cash and holdings ledger. Balances are derived from these rows."""

    __tablename__ = "paper_transactions"
    __table_args__ = (Index("ix_paper_transactions_portfolio", "portfolio_id", "created_at"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("paper_portfolios.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(12), nullable=False)  # CAPITAL|BUY|SELL|FEE
    symbol: Mapped[str | None] = mapped_column(String(50), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cash_delta: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    ref: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)


class PaperPnlHistoryORM(Base):
    __tablename__ = "paper_pnl_history"

    id: Mapped[uuid.UUID] = _uuid_pk()
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("paper_portfolios.id", ondelete="CASCADE"), nullable=False
    )
    as_of: Mapped[date] = mapped_column(Date, nullable=False)
    equity: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    cash: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    realized_pnl_day: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    __table_args__ = (UniqueConstraint("portfolio_id", "as_of", name="uq_paper_pnl_day"),)


class AgentActivityLogORM(Base):
    __tablename__ = "agent_activity_logs"
    __table_args__ = (Index("ix_agent_activity_created", "created_at"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    agent: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # scanner|prediction|decision|risk|execution|notify
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(50), nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)


class RiskEventORM(Base):
    __tablename__ = "risk_events"

    id: Mapped[uuid.UUID] = _uuid_pk()
    portfolio_id: Mapped[uuid.UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("paper_portfolios.id", ondelete="CASCADE"), nullable=True
    )
    symbol: Mapped[str | None] = mapped_column(String(50), nullable=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)


class EmailNotificationORM(Base):
    __tablename__ = "email_notifications"

    id: Mapped[uuid.UUID] = _uuid_pk()
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    body_html: Mapped[str] = mapped_column(Text, nullable=False)
    recipient: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        String(12), nullable=False, default="QUEUED"
    )  # QUEUED|SENT|FAILED
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    dedupe_key: Mapped[str | None] = mapped_column(String(160), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ModelVersionORM(Base):
    __tablename__ = "model_versions"
    __table_args__ = (UniqueConstraint("horizon", "version", name="uq_model_version"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    horizon: Mapped[str] = mapped_column(String(10), nullable=False)  # daily|weekly|monthly
    version: Mapped[str] = mapped_column(String(60), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(20), nullable=False)  # xgboost|lightgbm
    trained_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)
    train_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    metrics: Mapped[dict] = mapped_column(JSONB, nullable=False)
    feature_names: Mapped[list] = mapped_column(JSONB, nullable=False)
    artifact_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # challenger | champion | retired. Only a champion makes forecasts. Promotion is explicit.
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="challenger")
    promoted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    promoted_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approval_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class AIPredictionORM(Base):
    """Append-only. Predictions are never overwritten; corrections create new rows."""

    __tablename__ = "ai_predictions"
    __table_args__ = (Index("ix_ai_predictions_symbol_time", "symbol", "predicted_at"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    horizon: Mapped[str] = mapped_column(
        String(10), nullable=False
    )  # daily|weekly|monthly|btst|intraday
    predicted_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now, nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reference_price: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    predicted_price: Mapped[Decimal | None] = mapped_column(MONEY, nullable=True)
    expected_return_pct: Mapped[Decimal | None] = mapped_column(Numeric(9, 4), nullable=True)
    prob_up: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    prob_down: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    prob_neutral: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    ai_score: Mapped[int] = mapped_column(Integer, nullable=False)
    decision: Mapped[str] = mapped_column(String(6), nullable=False)  # BUY|SELL|WAIT
    model_version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    feature_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")


class PredictionOutcomeORM(Base):
    __tablename__ = "prediction_outcomes"

    id: Mapped[uuid.UUID] = _uuid_pk()
    prediction_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("ai_predictions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    evaluated_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)
    actual_price: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    actual_return_pct: Mapped[Decimal] = mapped_column(Numeric(9, 4), nullable=False)
    direction_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    abs_error_pct: Mapped[Decimal | None] = mapped_column(Numeric(9, 4), nullable=True)
    target_hit: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    stop_hit: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class ScannerRunORM(Base):
    __tablename__ = "scanner_runs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    started_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    universe_size: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False)  # RUNNING|OK|FAILED|SKIPPED
    summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class MarketDataHealthORM(Base):
    __tablename__ = "market_data_health"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now, index=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)  # zerodha | nse_mcp
    ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)


class MarketDailyOHLCVORM(Base):
    __tablename__ = "market_daily_ohlcv"
    __table_args__ = (UniqueConstraint("symbol", "trade_date", name="uq_market_daily_symbol_date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    open: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    high: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    low: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    close: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source: Mapped[str] = mapped_column(String(30), nullable=False)  # zerodha | csv


class ResearchJobORM(Base):
    """Background research jobs. Stored in the database so any backend machine can report status."""

    __tablename__ = "research_jobs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # research | sync | nightly
    status: Mapped[str] = mapped_column(String(10), nullable=False)  # RUNNING | DONE | FAILED
    progress: Mapped[str | None] = mapped_column(String(200), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class AgentJobRunORM(Base):
    """One row per scheduled agent run: whether it ran, was skipped, or failed, and why."""

    __tablename__ = "agent_job_runs"
    __table_args__ = (Index("ix_agent_job_runs_job_started", "job_id", "started_at"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    job_id: Mapped[str] = mapped_column(String(60), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False)  # OK | SKIPPED | FAILED
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)


class AgentSettingORM(Base):
    """An engine setting switched on from the optimizer. Absent or applied=false means defaults."""

    __tablename__ = "agent_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False)
    applied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)


class MarketRegimeORM(Base):
    """One row per trading day: the rule-based regime from Nifty, Bank Nifty and India VIX."""

    __tablename__ = "market_regime_history"

    as_of: Mapped[date] = mapped_column(Date, primary_key=True)
    trend: Mapped[str] = mapped_column(String(20), nullable=False)
    volatility: Mapped[str] = mapped_column(String(30), nullable=False)
    confidence: Mapped[str] = mapped_column(String(8), nullable=False)
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)


class ModelArtifactORM(Base):
    """Serialized fitted model, so a champion can be reloaded after a restart."""

    __tablename__ = "model_artifacts"

    version_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("model_versions.id", ondelete="CASCADE"), primary_key=True
    )
    payload: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)


class ModelDriftEventORM(Base):
    """A drift check that was not OK. OK checks are reported live, not stored."""

    __tablename__ = "model_drift_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    horizon: Mapped[str] = mapped_column(String(10), nullable=False)
    version: Mapped[str] = mapped_column(String(60), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # data | prediction | performance
    metric: Mapped[str] = mapped_column(String(80), nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    threshold: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False)  # WATCH | ALERT
    detected_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now)


class BtstCallORM(Base):
    """One BTST-intel call per symbol per day. Levels are absolute prices set from the call close.

    Resolved on the next session: STOP, TARGET or TIME (exit at that session's close).
    """

    __tablename__ = "btst_calls"
    __table_args__ = (
        UniqueConstraint("horizon", "symbol", "call_date", name="uq_call_horizon_symbol_day"),
        Index("ix_btst_calls_call_date", "call_date"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    horizon: Mapped[str] = mapped_column(String(10), nullable=False, default="btst")  # btst | swing
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    call_date: Mapped[date] = mapped_column(Date, nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    call_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    stop: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    target: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    target_pct: Mapped[Decimal] = mapped_column(Numeric(9, 4), nullable=False)
    target_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    factors: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="OPEN")
    exit_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    exit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    return_pct: Mapped[Decimal | None] = mapped_column(Numeric(9, 4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=ist_now, nullable=False)
