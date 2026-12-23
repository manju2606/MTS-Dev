"""BTST intelligence (Module 3). Pure Python.

A BTST setup is bought near today's close and sold at the next open. The score uses today's bar
only. Gap risk is a heuristic: today's ATR as a percentage of price. It is not a model of
overnight gaps and is labelled that way in the output.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.services.agentic_paper.regime import atr_series, ema

ELIGIBLE_SCORE = 70.0
MAX_GAP_RISK_PCT = 3.0


@dataclass(frozen=True)
class BtstBars:
    highs: list[float]
    lows: list[float]
    closes: list[float]
    volumes: list[float]


def _rsi(closes: list[float], n: int = 14) -> float | None:
    if len(closes) < n + 1:
        return None
    gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for g, lo in zip(gains[n:], losses[n:], strict=True):
        ag = (ag * (n - 1) + g) / n
        al = (al * (n - 1) + lo) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def btst_score(b: BtstBars) -> dict:
    if len(b.closes) < 60:
        return {"status": "insufficient_data", "score": None, "eligible": False}
    c, h, lo, v = b.closes, b.highs, b.lows, b.volumes
    close, high, low = c[-1], h[-1], lo[-1]
    e20, e50 = ema(c, 20)[-1], ema(c, 50)[-1]
    avg_vol = sum(v[-21:-1]) / 20
    rsi = _rsi(c)
    atr = atr_series(h, lo, c)[-1]
    gap_risk = atr / close * 100
    day_range = high - low
    location = (close - low) / day_range if day_range > 0 else 0.5
    factors = {
        "close_near_high": (location >= 0.7, 25.0),
        "volume_expansion": (avg_vol > 0 and v[-1] >= 1.2 * avg_vol, 20.0),
        "uptrend": (e20 > e50 and close > e20, 20.0),
        "rsi_healthy": (rsi is not None and 50 <= rsi <= 70, 15.0),
        "not_extended": (close <= e20 * 1.05, 10.0),
        "gap_risk_contained": (gap_risk <= MAX_GAP_RISK_PCT, 10.0),
    }
    score = sum(w for ok, w in factors.values() if ok)
    eligible = score >= ELIGIBLE_SCORE and gap_risk <= MAX_GAP_RISK_PCT
    return {
        "status": "ok",
        "score": score,
        "eligible": eligible,
        "factors": {k: ok for k, (ok, _) in factors.items()},
        "evidence": {
            "close": round(close, 4),
            "ema20": round(e20, 4),
            "ema50": round(e50, 4),
            "rsi14": None if rsi is None else round(rsi, 2),
            "volume_ratio": round(v[-1] / avg_vol, 2) if avg_vol else None,
            "close_location_in_range": round(location, 3),
            "gap_risk_heuristic_pct": round(gap_risk, 3),
            "atr14": round(atr, 4),
        },
        "note": "Gap risk is today's ATR as a percent of price: a heuristic, not a gap model.",
    }
