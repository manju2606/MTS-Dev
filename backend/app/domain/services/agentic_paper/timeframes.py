"""Multi-timeframe alignment for one stock. Pure Python.

Each timeframe gets a direction score in [-1, 1] from its EMA stack and slope. The alignment
score is the weighted average over the timeframes that have enough bars. A timeframe without
enough bars is left out, and its weight is shared out; the result says so. Evidence for each
timeframe is returned with the score, so a recommendation can show what it was based on.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.domain.services.agentic_paper.regime import adx, atr_series, ema

# Default weights from the Phase 2 spec. They must sum to 1.0 across the five timeframes.
DEFAULT_WEIGHTS: dict[str, float] = {
    "1W": 0.20,
    "1D": 0.25,
    "1H": 0.20,
    "15m": 0.20,
    "5m": 0.15,
}
MIN_BARS = 50  # fewer bars than this and the timeframe is marked incomplete
LABEL_BULLISH = 0.5
LABEL_BEARISH = -0.5


@dataclass(frozen=True)
class TimeframeBars:
    highs: list[float]
    lows: list[float]
    closes: list[float]
    volumes: list[float] = field(default_factory=list)


def _rsi(closes: list[float], n: int = 14) -> float | None:
    if len(closes) < n + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    ag = sum(gains[:n]) / n
    al = sum(losses[:n]) / n
    for g, lo in zip(gains[n:], losses[n:], strict=True):
        ag = (ag * (n - 1) + g) / n
        al = (al * (n - 1) + lo) / n
    if al == 0:
        return 100.0
    return 100 - 100 / (1 + ag / al)


def _macd_hist(closes: list[float]) -> float | None:
    if len(closes) < 35:
        return None
    line = [a - b for a, b in zip(ema(closes, 12), ema(closes, 26), strict=True)]
    sig = ema(line, 9)
    return line[-1] - sig[-1]


def analyse(bars: TimeframeBars) -> dict:
    """Metrics and direction score for one timeframe. Score is None without enough data."""
    c = bars.closes
    if len(c) < MIN_BARS:
        return {"status": "incomplete", "bars": len(c), "score": None}
    e20 = ema(c, 20)
    e50 = ema(c, 50)
    slope = (e20[-1] - e20[-6]) / e20[-6] * 100 if len(e20) > 6 else 0.0
    adx_v = adx(bars.highs, bars.lows, c)
    atr = atr_series(bars.highs, bars.lows, c)
    if c[-1] > e20[-1] > e50[-1] and slope > 0:
        score = 1.0 if (adx_v or 0) >= 25 else 0.5
        trend = "bullish"
    elif c[-1] < e20[-1] < e50[-1] and slope < 0:
        score = -1.0 if (adx_v or 0) >= 25 else -0.5
        trend = "bearish"
    else:
        score, trend = 0.0, "mixed"
    rsi = _rsi(c)
    macd = _macd_hist(c)
    recent = c[-21:-1] if len(c) > 21 else c[:-1]
    hi20, lo20 = max(recent), min(recent)
    rel_vol = None
    if bars.volumes and len(bars.volumes) >= 21 and sum(bars.volumes[-21:-1]) > 0:
        rel_vol = bars.volumes[-1] / (sum(bars.volumes[-21:-1]) / 20)
    breakout = (
        "above_20_high" if c[-1] > hi20 else "below_20_low" if c[-1] < lo20 else "inside_range"
    )
    return {
        "status": "ok",
        "bars": len(c),
        "score": score,
        "trend": trend,
        "close": round(c[-1], 4),
        "ema20": round(e20[-1], 4),
        "ema50": round(e50[-1], 4),
        "ema20_slope_pct": round(slope, 3),
        "adx14": None if adx_v is None else round(adx_v, 2),
        "rsi14": None if rsi is None else round(rsi, 2),
        "macd_hist": None if macd is None else round(macd, 4),
        "atr14_pct": round(atr[-1] / c[-1] * 100, 3) if atr else None,
        "momentum_10_pct": round((c[-1] - c[-11]) / c[-11] * 100, 3) if len(c) > 11 else None,
        "support_20": round(lo20, 4),
        "resistance_20": round(hi20, 4),
        "breakout": breakout,
        "relative_volume": None if rel_vol is None else round(rel_vol, 3),
    }


def alignment(frames: dict[str, TimeframeBars], weights: dict[str, float] | None = None) -> dict:
    w_all = dict(DEFAULT_WEIGHTS if weights is None else weights)
    if abs(sum(w_all.values()) - 1.0) > 1e-6:
        raise ValueError("timeframe weights must sum to 1.0")
    per: dict[str, dict[str, Any]] = {
        tf: analyse(frames[tf]) if tf in frames else {"status": "missing", "score": None}
        for tf in w_all
    }
    usable: dict[str, float] = {
        tf: float(per[tf]["score"]) for tf in w_all if per[tf].get("score") is not None
    }
    used_w = sum(w_all[tf] for tf in usable)
    score = sum(w_all[tf] * s for tf, s in usable.items()) / used_w if used_w else None
    if score is None:
        label = "insufficient_data"
    elif score >= LABEL_BULLISH:
        label = "bullish"
    elif score <= LABEL_BEARISH:
        label = "bearish"
    else:
        label = "mixed"
    excluded = [tf for tf in w_all if tf not in usable]
    return {
        "alignment_score": None if score is None else round(score, 3),
        "label": label,
        "weights": w_all,
        "weight_used": round(used_w, 3),
        "excluded_timeframes": excluded,
        "incomplete": bool(excluded),
        "timeframes": per,
    }
