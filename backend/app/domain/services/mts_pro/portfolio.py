"""MTS PRO virtual portfolios: sizing, entry limits and the leaderboard metrics. Pure Python.

Every agent has its own capital and limits. Nothing here is shared between agents. Limits are
checked before an entry; a failed check returns a reason, and the trade is not taken.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentLimits:
    capital: float = 100_000.0
    risk_per_trade: float = 400.0  # within the 300-500 rupee range
    max_daily_loss: float = 1_000.0
    max_weekly_loss: float = 3_000.0
    max_positions: int = 4
    max_exposure: float = 80_000.0
    reserve: float = 20_000.0
    max_new_trades_per_day: int = 3
    cost_pct: float = 0.20  # round trip, percent of traded value (approximate)


@dataclass
class AgentState:
    """Accounting for one agent at a moment in time."""

    realised_today: float = 0.0
    realised_week: float = 0.0
    trades_today: int = 0
    open_symbols: set[str] = field(default_factory=set)
    open_positions: int = 0
    invested: float = 0.0  # notional of open positions
    realised_total: float = 0.0


def size_position(
    limits: AgentLimits, entry: float, stop: float, state: AgentState
) -> tuple[int, str | None]:
    """Quantity from the rupee risk over the stop distance, capped by exposure and free cash."""
    distance = abs(entry - stop)
    if entry <= 0 or distance <= 0:
        return 0, "INVALID_LEVELS"
    qty = math.floor(limits.risk_per_trade / distance)
    if qty <= 0:
        return 0, "RISK_TOO_SMALL_FOR_STOP"
    free_cash = limits.capital - limits.reserve - state.invested
    max_by_cash = math.floor(free_cash / entry)
    max_by_exposure = math.floor((limits.max_exposure - state.invested) / entry)
    qty = min(qty, max_by_cash, max_by_exposure)
    if qty <= 0:
        return 0, "NO_CASH_OR_EXPOSURE_LEFT"
    return qty, None


def entry_block_reasons(limits: AgentLimits, state: AgentState, symbol: str) -> list[str]:
    """Every reason a new entry is refused. An empty list means it may proceed."""
    reasons: list[str] = []
    if state.realised_today <= -limits.max_daily_loss:
        reasons.append("DAILY_LOSS_LIMIT")
    if state.realised_week <= -limits.max_weekly_loss:
        reasons.append("WEEKLY_LOSS_LIMIT")
    if state.trades_today >= limits.max_new_trades_per_day:
        reasons.append("MAX_NEW_TRADES_TODAY")
    if state.open_positions >= limits.max_positions:
        reasons.append("MAX_POSITIONS")
    if symbol in state.open_symbols:
        reasons.append("NO_AVERAGING_DOWN")
    return reasons


def leaderboard_metrics(net_pnls: list[float], capital: float) -> dict:
    """Metrics for one agent's closed trades, in time order. Ranking is not by win rate alone."""
    n = len(net_pnls)
    wins = [p for p in net_pnls if p > 0]
    losses = [-p for p in net_pnls if p <= 0]
    equity, peak, max_dd, streak, worst_streak = 0.0, 0.0, 0.0, 0, 0
    for p in net_pnls:
        equity += p
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)
        streak = streak + 1 if p <= 0 else 0
        worst_streak = max(worst_streak, streak)
    total = sum(net_pnls)
    return {
        "trades": n,
        "net_pnl": round(total, 2),
        "net_return_pct": round(total / capital * 100, 2) if capital else None,
        "win_rate_pct": round(len(wins) / n * 100, 1) if n else None,
        "profit_factor": round(sum(wins) / sum(losses), 2) if losses else None,
        "expectancy": round(total / n, 2) if n else None,
        "average_win": round(sum(wins) / len(wins), 2) if wins else None,
        "average_loss": round(-sum(losses) / len(losses), 2) if losses else None,
        "max_drawdown": round(max_dd, 2),
        "max_consecutive_losses": worst_streak,
        "enough_sample": n >= 30,
    }
