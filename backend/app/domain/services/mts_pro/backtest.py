"""MTS PRO historical replay for the six agents. Pure Python.

Each day, an agent sees only the bars up to its signal bar. The trade is filled at the
next bar's open, with a 1 ATR stop and a 2 ATR target from that fill. Inside the day, a stop or
target touch ends the trade (a gap through fills at the open; if both are touched in one bar the
stop wins). Otherwise the trade exits at the day's last bar. Costs are a fixed percentage of the
fill, charged on top of the result.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from app.domain.services.mts_pro.indicators import Bar
from app.domain.services.mts_pro.strategies import AGENTS, AgentSignal

# Approximate round-trip cost for an intraday equity trade, percent of the fill: brokerage, STT,
# exchange charges, GST, stamp duty and slippage. Approximate.
COST_PCT = 0.20
Z95 = 1.96


@dataclass(frozen=True)
class AgentTrade:
    agent: str
    symbol: str
    day: str
    side: str
    fill: float
    exit_price: float
    outcome: str  # STOP | TARGET | TIME
    r_gross: float
    r_net: float


def _simulate(
    sig: AgentSignal,
    fill: float,
    day_bars: list[Bar],
    start: int,
    stop_mult: float = 1.0,
    target_mult: float = 2.0,
) -> tuple[str, float]:
    d_stop, d_target = stop_mult * sig.atr, target_mult * sig.atr
    if sig.side == "BUY":
        stop, target = fill - d_stop, fill + d_target
    else:
        stop, target = fill + d_stop, fill - d_target
    for j in range(start, len(day_bars)):
        b = day_bars[j]
        if sig.side == "BUY":
            if b.low <= stop:
                return "STOP", min(b.open, stop)
            if b.high >= target:
                return "TARGET", max(b.open, target)
        else:
            if b.high >= stop:
                return "STOP", max(b.open, stop)
            if b.low <= target:
                return "TARGET", min(b.open, target)
    return "TIME", day_bars[-1].close


def replay_day(
    agent: str, symbol: str, day: str, bars: list[Bar], first_index: int, last_entry: int
) -> AgentTrade | None:
    """First valid trade of the day for one agent and one stock. bars are the warm-up plus today."""
    fn = AGENTS[agent]
    for t in range(max(first_index, 1), last_entry + 1):
        if t + 1 >= len(bars):
            break
        sig = fn(bars[: t + 1])
        if sig is None:
            continue
        fill = bars[t + 1].open
        if fill <= 0 or sig.atr <= 0:
            continue
        outcome, exit_price = _simulate(sig, fill, bars, t + 1)
        risk = sig.atr
        sign = 1 if sig.side == "BUY" else -1
        r_gross = sign * (exit_price - fill) / risk
        cost_r = COST_PCT / 100 * fill / risk
        return AgentTrade(
            agent,
            symbol,
            day,
            sig.side,
            fill,
            exit_price,
            outcome,
            round(r_gross, 4),
            round(r_gross - cost_r, 4),
        )
    return None


def summarise(trades: list[AgentTrade]) -> dict[str, Any]:
    n = len(trades)
    if n == 0:
        return {"trades": 0, "win_rate_pct": None, "expectancy_r": None, "profit_factor": None}
    rs = [t.r_net for t in trades]
    wins = [r for r in rs if r > 0]
    losses = [-r for r in rs if r <= 0]
    p = len(wins) / n
    wilson_half = Z95 * math.sqrt(p * (1 - p) / n + Z95**2 / (4 * n * n)) / (1 + Z95**2 / n)
    centre = (p + Z95**2 / (2 * n)) / (1 + Z95**2 / n)
    mean = sum(rs) / n
    sd = math.sqrt(sum((r - mean) ** 2 for r in rs) / (n - 1)) if n > 1 else 0.0
    h = Z95 * sd / math.sqrt(n) if n > 1 else 0.0
    streak = best = 0
    for r in rs:
        streak = streak + 1 if r <= 0 else 0
        best = max(best, streak)
    return {
        "trades": n,
        "win_rate_pct": round(p * 100, 1),
        "win_rate_ci95_pct": [
            round((centre - wilson_half) * 100, 1),
            round((centre + wilson_half) * 100, 1),
        ],
        "expectancy_r": round(mean, 3),
        "expectancy_ci95_r": [round(mean - h, 3), round(mean + h, 3)],
        "expectancy_gross_r": round(sum(t.r_gross for t in trades) / n, 3),
        "average_cost_r": round(sum(t.r_gross - t.r_net for t in trades) / n, 3),
        "profit_factor": round(sum(wins) / sum(losses), 2) if losses else None,
        "max_consecutive_losses": best,
        "enough_sample": n >= 30,
    }
