"""Historical replay of the intraday engine, for finding high-conviction setups. Pure Python.

Each day's 5-minute bars are replayed bar by bar. At each closed bar the signals and the same
confirmation rules the engine uses are applied. A trade is entered at that bar's close, with the
signal's stop and target. The first valid setup per stock per day is taken, as in production.
Exits are checked bar by bar: a stop and target in the same bar counts as a stop (conservative).
Anything still open is closed at the last bar before the entry cutoff.

Results are in R (multiples of the initial risk). Expectancy is the mean R per trade.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from math import sqrt
from statistics import mean, stdev

from app.domain.services.agentic_paper.regime import ema
from app.domain.services.intraday import signals as S

MIN_BARS = 30
RSI_BUY_CEILING = 75.0
RSI_SELL_FLOOR = 25.0
MIN_VOLUME_RATIO = 1.5
STRONG_VOLUME_RATIO = 2.5


@dataclass(frozen=True)
class SimTrade:
    day: str
    symbol: str
    side: str
    strategy: str
    score: int  # confirmations passed, 0..5
    r_multiple: float
    outcome: str  # target | stop | time


def _rsi14(closes: list[float]) -> float | None:
    if len(closes) < 15:
        return None
    seg = closes[-15:]
    gains = [max(seg[i] - seg[i - 1], 0.0) for i in range(1, 15)]
    losses = [max(seg[i - 1] - seg[i], 0.0) for i in range(1, 15)]
    ag, al = sum(gains) / 14, sum(losses) / 14
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def conviction(bars: list[S.Bar], signals: list[S.Signal], side: str) -> int:
    """Count of five checks passing for this side: trend, RSI, volume x1.5, x2.5, confluence."""
    closes = [b.close for b in bars]
    last = bars[-1]
    e9, e21 = ema(closes, 9)[-1], ema(closes, 21)[-1]
    vwap = S.vwap_series(bars)[-1]
    avg_vol = sum(b.volume for b in bars[-21:-1]) / 20
    ratio = last.volume / avg_vol if avg_vol else 0.0
    rsi = _rsi14(closes)
    if side == "BUY":
        trend = e9 > e21 and last.close > vwap
        rsi_ok = rsi is None or rsi < RSI_BUY_CEILING
    else:
        trend = e9 < e21 and last.close < vwap
        rsi_ok = rsi is None or rsi > RSI_SELL_FLOOR
    confluence = len({s.strategy for s in signals if s.side == side}) >= 2
    checks = [trend, rsi_ok, ratio >= MIN_VOLUME_RATIO, ratio >= STRONG_VOLUME_RATIO, confluence]
    return sum(1 for c in checks if c)


def passes(bars: list[S.Bar], signals: list[S.Signal], side: str) -> bool:
    """The engine's gate: trend and RSI and volume, and confluence or strong volume."""
    score = conviction(bars, signals, side)
    trend_rsi_ok = score >= 2
    volume_ok = score >= 3
    return trend_rsi_ok and volume_ok


def simulate_day(
    symbol: str, day: str, bars: list[S.Bar], last_entry_index: int
) -> SimTrade | None:
    """Replay one session (bars in order). Returns the first valid trade, or None."""
    for i in range(MIN_BARS, min(last_entry_index, len(bars) - 2) + 1):
        window = bars[: i + 1]
        signals = S.evaluate_all(window)
        if not signals:
            continue
        side = (
            "BUY"
            if sum(s.side == "BUY" for s in signals) >= sum(s.side == "SELL" for s in signals)
            else "SELL"
        )
        chosen = [s for s in signals if s.side == side]
        if not chosen or not passes(window, chosen, side):
            continue
        sig = chosen[0]
        entry, stop, target = sig.entry, sig.stop, sig.target
        risk = abs(entry - stop)
        if risk <= 0:
            continue
        for j in range(i + 1, len(bars)):
            b = bars[j]
            if side == "BUY":
                if b.low <= stop:
                    return SimTrade(
                        day,
                        symbol,
                        side,
                        sig.strategy,
                        conviction(window, chosen, side),
                        -1.0,
                        "stop",
                    )
                if b.high >= target:
                    r = abs(target - entry) / risk
                    return SimTrade(
                        day,
                        symbol,
                        side,
                        sig.strategy,
                        conviction(window, chosen, side),
                        r,
                        "target",
                    )
            else:
                if b.high >= stop:
                    return SimTrade(
                        day,
                        symbol,
                        side,
                        sig.strategy,
                        conviction(window, chosen, side),
                        -1.0,
                        "stop",
                    )
                if b.low <= target:
                    r = abs(entry - target) / risk
                    return SimTrade(
                        day,
                        symbol,
                        side,
                        sig.strategy,
                        conviction(window, chosen, side),
                        r,
                        "target",
                    )
        last = bars[-1].close
        r = ((last - entry) if side == "BUY" else (entry - last)) / risk
        return SimTrade(
            day, symbol, side, sig.strategy, conviction(window, chosen, side), r, "time"
        )
    return None


Z95 = 1.96
MIN_SAMPLE_FOR_CLAIM = 30


def wilson_interval(wins: int, n: int, z: float = Z95) -> tuple[float, float]:
    """95% Wilson score interval for a win rate. Behaves sensibly for small samples and extremes."""
    if n == 0:
        return (0.0, 1.0)
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def expectancy_interval(r_values: list[float], z: float = Z95) -> tuple[float | None, float | None]:
    """95% interval for mean R per trade (normal approximation; needs at least two trades)."""
    n = len(r_values)
    if n < 2:
        return (None, None)
    m = mean(r_values)
    half = z * stdev(r_values) / sqrt(n)
    return (round(m - half, 3), round(m + half, 3))


def summarise(trades: list[SimTrade]) -> dict:
    """Hit rate and expectancy by conviction score, plus the overall figures."""

    def row(group: list[SimTrade]) -> dict:
        if not group:
            return {"trades": 0, "hit_rate_pct": None, "expectancy_r": None}
        wins = [t for t in group if t.r_multiple > 0]
        lo, hi = wilson_interval(len(wins), len(group))
        e_lo, e_hi = expectancy_interval([t.r_multiple for t in group])
        return {
            "trades": len(group),
            "hit_rate_pct": round(len(wins) / len(group) * 100, 1),
            "hit_rate_ci95_pct": [round(lo * 100, 1), round(hi * 100, 1)],
            "expectancy_r": round(mean(t.r_multiple for t in group), 3),
            "expectancy_ci95_r": [e_lo, e_hi],
            "enough_sample": len(group) >= MIN_SAMPLE_FOR_CLAIM,
        }

    by_score: dict[int, list[SimTrade]] = defaultdict(list)
    for t in trades:
        by_score[t.score].append(t)
    return {
        "overall": row(trades),
        "by_score": {score: row(group) for score, group in sorted(by_score.items())},
    }
