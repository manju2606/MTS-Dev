"""Risk Management Agent: holds veto authority over every new paper entry.

Pure function. It returns every failing reason, not just the first, so the audit log shows the
full picture. Exits (closing an existing position) are not vetoed here: they must always be allowed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from app.domain.services.agentic_paper.config import RiskLimits

D = Decimal
DEFAULT_MIN_RISK_REWARD = D("2")


@dataclass(frozen=True)
class OpenPosition:
    symbol: str
    sector: str
    invested: Decimal


@dataclass(frozen=True)
class EntryRequest:
    symbol: str
    sector: str
    side: str  # BUY or SELL (SELL = bearish short entry)
    quantity: int
    entry: Decimal
    stop_loss: Decimal
    target1: Decimal
    planned_risk: Decimal  # rupee risk at the stop, from sizing
    investment: Decimal
    idempotency_key: str


@dataclass(frozen=True)
class PortfolioState:
    cash: Decimal
    open_positions: tuple[OpenPosition, ...] = ()
    daily_realized_pnl: Decimal = D("0")
    weekly_realized_pnl: Decimal = D("0")
    consecutive_losses: int = 0
    peak_equity: Decimal = D("0")
    current_equity: Decimal = D("0")
    paused: bool = False
    emergency_stop: bool = False
    data_ok: bool = True
    quote_age_seconds: float | None = None
    seen_idempotency_keys: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    reasons: list[str] = field(default_factory=list)


def evaluate_entry(
    req: EntryRequest,
    state: PortfolioState,
    limits: RiskLimits,
    min_risk_reward: Decimal = DEFAULT_MIN_RISK_REWARD,
) -> Verdict:
    reasons: list[str] = []

    if state.emergency_stop:
        reasons.append("EMERGENCY_STOP: trading halted by operator")
    if state.paused:
        reasons.append("PAUSED: paper engine paused")
    if not state.data_ok or state.quote_age_seconds is None:
        reasons.append("STALE_DATA: market data unavailable or not current")
    elif state.quote_age_seconds > limits.max_quote_age_seconds:
        reasons.append(f"STALE_DATA: quote is {state.quote_age_seconds:.0f}s old")
    if req.idempotency_key in state.seen_idempotency_keys:
        reasons.append("DUPLICATE: an order with this idempotency key already exists")
    if req.side not in ("BUY", "SELL"):
        reasons.append("INVALID_SIDE")
    if req.quantity <= 0:
        reasons.append("ZERO_QUANTITY")

    # Stop/target geometry must match the direction.
    if req.side == "BUY" and not (req.stop_loss < req.entry < req.target1):
        reasons.append("INVALID_LEVELS: BUY needs stop < entry < target")
    if req.side == "SELL" and not (req.target1 < req.entry < req.stop_loss):
        reasons.append("INVALID_LEVELS: SELL needs target < entry < stop")

    if req.planned_risk > limits.max_planned_risk:
        reasons.append(
            f"RISK_EXCEEDED: planned risk {req.planned_risk} > max {limits.max_planned_risk}"
        )

    per_share = abs(req.entry - req.stop_loss)
    if per_share > 0:
        reward = abs(req.target1 - req.entry)
        rr = reward / per_share
        if rr < min_risk_reward:
            reasons.append(f"RR_TOO_LOW: risk:reward {rr:.2f} < {min_risk_reward}")

    open_symbols = {p.symbol for p in state.open_positions}
    if req.symbol in open_symbols:
        reasons.append("NO_AVERAGING_DOWN: position already open in this symbol")
    if len(state.open_positions) >= limits.max_open_positions:
        reasons.append(f"MAX_POSITIONS: {limits.max_open_positions} already open")

    sector_count = sum(1 for p in state.open_positions if p.sector == req.sector)
    if sector_count >= limits.max_positions_per_sector:
        reasons.append(f"SECTOR_CONCENTRATION: {sector_count} open in {req.sector}")

    exposure_after = sum((p.invested for p in state.open_positions), D("0")) + req.investment
    if exposure_after > limits.max_exposure:
        reasons.append(f"EXPOSURE_LIMIT: would reach {exposure_after} > {limits.max_exposure}")
    if req.investment > state.cash:
        reasons.append(f"INSUFFICIENT_CASH: need {req.investment}, available {state.cash}")

    if state.daily_realized_pnl <= -limits.max_daily_loss:
        reasons.append("DAILY_LOSS_LOCKOUT: daily loss limit reached")
    if state.weekly_realized_pnl <= -limits.max_weekly_loss:
        reasons.append("WEEKLY_LOSS_LOCKOUT: weekly loss limit reached")
    if state.consecutive_losses >= limits.max_consecutive_losses:
        reasons.append(f"CONSECUTIVE_LOSSES: {state.consecutive_losses} in a row")
    if state.peak_equity > 0:
        drawdown_pct = (state.peak_equity - state.current_equity) / state.peak_equity * 100
        if drawdown_pct >= limits.max_drawdown_pct:
            reasons.append(f"DRAWDOWN_LOCKOUT: {drawdown_pct:.2f}% from peak")

    return Verdict(allowed=not reasons, reasons=reasons)
