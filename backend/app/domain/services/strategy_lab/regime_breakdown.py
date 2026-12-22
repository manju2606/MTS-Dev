"""Backtest results split by the market regime on each trade's entry day. Pure Python.

A trade is labelled with the regime of the day it entered, so the label never uses
information from after the entry. Trades on days with no regime are kept under "unknown" and
the coverage is reported, so a gap in regime history cannot quietly hide losses.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date

from app.domain.models.strategy_lab import TradeRecord

UNKNOWN = "unknown"


def _group_stats(pnls: list[float]) -> dict:
    n = len(pnls)
    wins = [p for p in pnls if p > 0]
    losses = [-p for p in pnls if p <= 0]
    gross_loss = sum(losses)
    return {
        "trades": n,
        "net_pnl": round(sum(pnls), 2),
        "expectancy": round(sum(pnls) / n, 2) if n else None,
        "win_rate_pct": round(len(wins) / n * 100, 2) if n else None,
        "profit_factor": round(sum(wins) / gross_loss, 3) if gross_loss > 0 else None,
    }


def breakdown_by_regime(trades: Sequence[TradeRecord], regime_for_day: Mapping[date, str]) -> dict:
    groups: dict[str, list[float]] = {}
    for t in trades:
        label = regime_for_day.get(t.entry_time.date(), UNKNOWN)
        groups.setdefault(label, []).append(float(t.pnl))
    by_regime = {label: _group_stats(pnls) for label, pnls in sorted(groups.items())}
    known = sum(len(p) for label, p in groups.items() if label != UNKNOWN)
    total = len(trades)
    return {
        "total_trades": total,
        "regime_coverage_pct": round(known / total * 100, 2) if total else None,
        "by_regime": by_regime,
    }
