"""Early opportunity radar: setups that may be forming, from daily bars. Pure Python.

An early alert is a watch item, not an entry. Every result carries authorizes_trade=False. A
setup becomes tradeable only when the confirmation condition is met on a closed candle and the
normal risk checks pass.

Signals (each one counts as met or not met):
  compression       ATR is at or below 0.7x its 60-day median (volatility is coiling)
  volume_expansion  3-day average volume is at least 1.5x its 20-day average
  acceleration      5-day return is positive and above half the 10-day return
  relative_strength stock's 10-day return beats Nifty's over the same days, and beat its 20-day gap
  breakout_prep     close is within 2% of its 20-day high and above EMA20
The score is 0-100: the weighted share of signals met. Bullish or bearish direction comes from
the EMA20 and EMA50 stack. The score is only meaningful when the direction is clear.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.services.agentic_paper.regime import atr_series, ema

WEIGHTS = {
    "compression": 20,
    "volume_expansion": 20,
    "acceleration": 20,
    "relative_strength": 20,
    "breakout_prep": 20,
}
MIN_BARS = 70


@dataclass(frozen=True)
class Bars:
    highs: list[float]
    lows: list[float]
    closes: list[float]
    volumes: list[float]


def _median(xs: list[float]) -> float:
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def _ret(c: list[float], n: int) -> float:
    return (c[-1] - c[-1 - n]) / c[-1 - n] * 100


def analyse(stock: Bars, nifty_closes: list[float] | None = None) -> dict:
    c = stock.closes
    if len(c) < MIN_BARS:
        return {
            "status": "insufficient_data",
            "bars": len(c),
            "score": None,
            "authorizes_trade": False,
        }
    e20 = ema(c, 20)
    e50 = ema(c, 50)
    direction = (
        "bullish"
        if c[-1] > e20[-1] > e50[-1]
        else "bearish"
        if c[-1] < e20[-1] < e50[-1]
        else "none"
    )
    atr = atr_series(stock.highs, stock.lows, c)
    compress_now = atr[-1] / _median(atr[-60:]) if len(atr) >= 60 else None
    vol_recent = sum(stock.volumes[-3:]) / 3
    vol_base = sum(stock.volumes[-23:-3]) / 20 if len(stock.volumes) >= 23 else 0.0
    vol_ratio = vol_recent / vol_base if vol_base else None
    r5, r10, r20 = _ret(c, 5), _ret(c, 10), _ret(c, 20)
    hi20 = max(stock.highs[-21:-1])

    rs = None
    if nifty_closes and len(nifty_closes) >= 21:
        n10 = (nifty_closes[-1] - nifty_closes[-11]) / nifty_closes[-11] * 100
        n20 = (nifty_closes[-1] - nifty_closes[-21]) / nifty_closes[-21] * 100
        rs = {
            "stock_10d_pct": round(r10, 2),
            "nifty_10d_pct": round(n10, 2),
            "gap_10d": round(r10 - n10, 2),
            "gap_20d": round(r20 - n20, 2),
        }

    signals = {
        "compression": compress_now is not None and compress_now <= 0.7,
        "volume_expansion": vol_ratio is not None and vol_ratio >= 1.5,
        "acceleration": r5 > 0 and r5 > r10 / 2,
        "relative_strength": bool(rs and rs["gap_10d"] > 0 and rs["gap_10d"] > rs["gap_20d"]),
        "breakout_prep": c[-1] >= hi20 * 0.98 and c[-1] > e20[-1],
    }
    score = sum(WEIGHTS[k] for k, met in signals.items() if met)
    confirm_level = round(hi20, 4) if direction == "bullish" else round(min(stock.lows[-21:-1]), 4)
    invalid_level = round(e20[-1], 4)
    return {
        "status": "ok",
        "bars": len(c),
        "direction": direction,
        "score": score,
        "signals": signals,
        "evidence": {
            "atr_vs_60d_median": None if compress_now is None else round(compress_now, 3),
            "volume_ratio_3d_vs_20d": None if vol_ratio is None else round(vol_ratio, 2),
            "return_5d_pct": round(r5, 2),
            "return_10d_pct": round(r10, 2),
            "return_20d_pct": round(r20, 2),
            "relative_strength": rs,
        },
        "entry_confirmation": (
            f"A daily close above {confirm_level} on at least 1.5x the 20-day average volume"
            if direction == "bullish"
            else f"A daily close below {confirm_level} on at least 1.5x the 20-day average volume"
            if direction == "bearish"
            else "No clear direction yet"
        ),
        "invalidation": (
            f"A daily close below EMA20 ({invalid_level}) or below the 20-day low"
            if direction == "bullish"
            else f"A daily close above EMA20 ({invalid_level}) or above the 20-day high"
            if direction == "bearish"
            else "Not applicable"
        ),
        "authorizes_trade": False,
        "note": "Early alert: a watch item only. It needs confirmation and the normal risk checks.",
    }
