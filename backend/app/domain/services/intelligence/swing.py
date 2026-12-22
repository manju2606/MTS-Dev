"""Swing intelligence (Module 4). Pure Python.

Uses daily bars. Scores trend, pullback, trend strength, relative strength against the index,
volatility and volume trend. Levels are ATR-based: the stop sits below the recent swing low and
the target is two times the risk.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.services.agentic_paper.regime import adx, atr_series, ema

ELIGIBLE_SCORE = 70.0
MIN_BARS = 210


@dataclass(frozen=True)
class DailyBars:
    highs: list[float]
    lows: list[float]
    closes: list[float]
    volumes: list[float]


def swing_score(b: DailyBars, index_closes: list[float]) -> dict:
    if len(b.closes) < MIN_BARS or len(index_closes) < 21:
        return {"status": "insufficient_data", "score": None, "eligible": False}
    c = b.closes
    close = c[-1]
    e20, e50, e200 = ema(c, 20)[-1], ema(c, 50)[-1], ema(c, 200)[-1]
    trend_strength = adx(b.highs, b.lows, c)
    atr = atr_series(b.highs, b.lows, c)[-1]
    atr_pct = atr / close * 100
    stock_20d = (close - c[-21]) / c[-21] * 100
    index_20d = (index_closes[-1] - index_closes[-21]) / index_closes[-21] * 100
    vol10 = sum(b.volumes[-10:]) / 10
    vol50 = sum(b.volumes[-50:]) / 50
    pullback_pct = (close - e20) / e20 * 100
    factors = {
        "uptrend_ema50_above_ema200": (e50 > e200 and close > e50, 25.0),
        "pullback_near_ema20": (e20 > e50 and 0 <= pullback_pct <= 3.0, 20.0),
        "trend_strength_adx": (trend_strength is not None and trend_strength >= 20, 15.0),
        "beats_index_20d": (stock_20d > index_20d, 20.0),
        "volatility_in_band": (1.0 <= atr_pct <= 4.0, 10.0),
        "volume_trend_up": (vol10 >= vol50, 10.0),
    }
    score = sum(w for ok, w in factors.values() if ok)
    stop = min(b.lows[-10:]) - 0.5 * atr
    risk = close - stop
    target = close + 2 * risk if risk > 0 else None
    return {
        "status": "ok",
        "score": score,
        "eligible": score >= ELIGIBLE_SCORE and risk > 0,
        "factors": {k: ok for k, (ok, _) in factors.items()},
        "levels": {
            "entry": round(close, 4),
            "stop": round(stop, 4),
            "target": None if target is None else round(target, 4),
        },
        "evidence": {
            "ema20": round(e20, 4),
            "ema50": round(e50, 4),
            "ema200": round(e200, 4),
            "adx14": None if trend_strength is None else round(trend_strength, 2),
            "atr14_pct": round(atr_pct, 3),
            "return_20d_pct": round(stock_20d, 2),
            "index_return_20d_pct": round(index_20d, 2),
            "pullback_from_ema20_pct": round(pullback_pct, 2),
        },
    }
