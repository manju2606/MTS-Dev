"""Historical validation of the BTST and swing gates. Pure Python.

Each day the gate sees only bars up to and including that day's close. An eligible day becomes a
trade entered at the next day's open. Levels are ATR-based.

BTST: stop 1 ATR below entry, target 2 ATR above, else exit at the next day's close.
Swing: stop from the swing score's levels, target 2R, hold up to SWING_MAX_HOLD days.
Results are in R (multiples of initial risk). Stops are checked before targets within a bar.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.services.agentic_paper.regime import atr_series
from app.domain.services.intelligence import btst as BT
from app.domain.services.intelligence import swing as SW

SWING_MAX_HOLD = 15


@dataclass(frozen=True)
class DailySeries:
    opens: list[float]
    highs: list[float]
    lows: list[float]
    closes: list[float]
    volumes: list[float]


@dataclass(frozen=True)
class GateTrade:
    day_index: int
    gate: str  # btst | swing
    r_multiple: float
    outcome: str  # target | stop | time


def btst_trade(s: DailySeries, t: int, require_gate: bool = True) -> GateTrade | None:
    """The BTST gate's decision at day t, traded at day t+1's open."""
    if t + 1 >= len(s.closes):
        return None
    window = BT.BtstBars(s.highs[: t + 1], s.lows[: t + 1], s.closes[: t + 1], s.volumes[: t + 1])
    if require_gate and not BT.btst_score(window).get("eligible"):
        return None
    atr = atr_series(s.highs[: t + 1], s.lows[: t + 1], s.closes[: t + 1])
    if not atr or atr[-1] <= 0:
        return None
    risk = atr[-1]
    entry = s.opens[t + 1]
    stop, target = entry - risk, entry + 2 * risk
    if s.lows[t + 1] <= stop:
        return GateTrade(t, "btst", -1.0, "stop")
    if s.highs[t + 1] >= target:
        return GateTrade(t, "btst", 2.0, "target")
    return GateTrade(t, "btst", (s.closes[t + 1] - entry) / risk, "time")


def swing_trade(
    s: DailySeries, t: int, index_closes: list[float], require_gate: bool = True
) -> GateTrade | None:
    """Swing gate decision at day t: entry at day t+1 open, held up to SWING_MAX_HOLD days."""
    if t + 1 + SWING_MAX_HOLD >= len(s.closes) or len(index_closes) <= t:
        return None
    window = SW.DailyBars(s.highs[: t + 1], s.lows[: t + 1], s.closes[: t + 1], s.volumes[: t + 1])
    score = SW.swing_score(window, index_closes[: t + 1])
    if require_gate and not score.get("eligible"):
        return None
    stop = score["levels"]["stop"] if require_gate else s.lows[t] - 0.5 * (s.highs[t] - s.lows[t])
    entry = s.opens[t + 1]
    risk = entry - stop
    if risk <= 0:
        return None
    target = entry + 2 * risk
    for j in range(t + 1, t + 1 + SWING_MAX_HOLD):
        if s.lows[j] <= stop:
            return GateTrade(t, "swing", -1.0, "stop")
        if s.highs[j] >= target:
            return GateTrade(t, "swing", 2.0, "target")
    exit_close = s.closes[t + SWING_MAX_HOLD]
    return GateTrade(t, "swing", (exit_close - entry) / risk, "time")
