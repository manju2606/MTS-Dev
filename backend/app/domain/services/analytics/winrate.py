"""Win-rate report for closed paper trades. Pure Python.

A group with fewer than MIN_RELIABLE trades is flagged, because a handful of trades says little
about the win rate. Figures are paper results, not a forecast.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

MIN_RELIABLE = 30


@dataclass(frozen=True)
class ClosedTrade:
    strategy: str
    net_pnl: float
    exit_reason: str
    opened_at: datetime | None  # IST wall-clock, as stored by the engine


def time_bucket(t: datetime | None) -> str:
    if t is None:
        return "unknown"
    m = t.hour * 60 + t.minute
    if m < 9 * 60 + 30:
        return "open (09:15-09:30)"
    if m < 11 * 60 + 30:
        return "morning (09:30-11:30)"
    if m < 14 * 60:
        return "midday (11:30-14:00)"
    return "afternoon (14:00-15:30)"


def _stats(pnls: list[float]) -> dict:
    n = len(pnls)
    wins = [p for p in pnls if p > 0]
    losses = [-p for p in pnls if p <= 0]
    gross_loss = sum(losses)
    return {
        "trades": n,
        "wins": len(wins),
        "win_rate_pct": round(len(wins) / n * 100, 1) if n else None,
        "avg_win": round(sum(wins) / len(wins), 2) if wins else None,
        "avg_loss": round(sum(losses) / len(losses), 2) if losses else None,
        "expectancy": round(sum(pnls) / n, 2) if n else None,
        "profit_factor": round(sum(wins) / gross_loss, 2) if gross_loss > 0 else None,
        "net_pnl": round(sum(pnls), 2),
        "reliable": n >= MIN_RELIABLE,
    }


def _group(trades: list[ClosedTrade], key) -> dict:
    groups: dict[str, list[float]] = defaultdict(list)
    for t in trades:
        groups[key(t)].append(t.net_pnl)
    return {k: _stats(v) for k, v in sorted(groups.items())}


def win_rate_report(trades: list[ClosedTrade]) -> dict:
    return {
        "overall": _stats([t.net_pnl for t in trades]),
        "by_strategy": _group(trades, lambda t: t.strategy),
        "by_exit_reason": _group(trades, lambda t: t.exit_reason),
        "by_time_of_day": _group(trades, lambda t: time_bucket(t.opened_at)),
        "min_reliable_trades": MIN_RELIABLE,
        "note": "Paper trades only. Groups under the minimum are not yet meaningful.",
    }
