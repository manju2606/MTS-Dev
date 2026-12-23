"""MTS PRO daily-bar agents: BTST and swing. Pure Python.

Each rule uses only the bars up to the signal day. The trade fills at the next day's open.
BTST: stop 1 ATR, target 2 ATR, otherwise the next day's close. Swing: stop below the 10-day low
minus half an ATR, target 2R, held up to 15 sessions. Rules are fixed before testing and are not
  tuned.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.services.mts_pro.indicators import adx, atr_series, ema, rsi

BTST_MIN_BARS = 60
SWING_MIN_BARS = 210
SWING_HOLD = 15


@dataclass(frozen=True)
class DailyBar:
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class DailySignal:
    agent: str
    stop_distance: float  # price distance from the fill to the stop, positive
    target_distance: float  # price distance from the fill to the target, positive
    atr: float


def _atr(bars: list[DailyBar]) -> float | None:
    s = atr_series([b.high for b in bars], [b.low for b in bars], [b.close for b in bars])
    return s[-1] if s and s[-1] > 0 else None


def btst(bars: list[DailyBar]) -> DailySignal | None:
    if len(bars) < BTST_MIN_BARS:
        return None
    closes = [b.close for b in bars]
    last = bars[-1]
    atr = _atr(bars)
    if atr is None or last.close <= 0:
        return None
    rng = last.high - last.low
    location = (last.close - last.low) / rng if rng > 0 else 0.5
    avg_vol = sum(b.volume for b in bars[-21:-1]) / 20
    e20, e50 = ema(closes, 20)[-1], ema(closes, 50)[-1]
    r = rsi(closes)
    if not (
        location >= 0.7
        and avg_vol > 0
        and last.volume >= 1.2 * avg_vol
        and e20 > e50
        and last.close > e20
        and r is not None
        and 50 <= r <= 70
        and last.close <= e20 * 1.05
        and atr / last.close * 100 <= 3.0
    ):
        return None
    return DailySignal("BTST", atr, 2 * atr, atr)


def swing(bars: list[DailyBar], index_closes: list[float]) -> DailySignal | None:
    if len(bars) < SWING_MIN_BARS or len(index_closes) < 21:
        return None
    closes = [b.close for b in bars]
    last = bars[-1]
    atr = _atr(bars)
    if atr is None or last.close <= 0:
        return None
    e20, e50, e200 = ema(closes, 20)[-1], ema(closes, 50)[-1], ema(closes, 200)[-1]
    trend = adx([b.high for b in bars], [b.low for b in bars], closes)
    stock_20 = (closes[-1] - closes[-21]) / closes[-21] * 100
    index_20 = (index_closes[-1] - index_closes[-21]) / index_closes[-21] * 100
    vol10 = sum(b.volume for b in bars[-10:]) / 10
    vol50 = sum(b.volume for b in bars[-50:]) / 50
    pullback = (last.close - e20) / e20 * 100
    atr_pct = atr / last.close * 100
    if not (
        e50 > e200
        and last.close > e50
        and e20 > e50
        and 0 <= pullback <= 3.0
        and trend is not None
        and trend >= 20
        and stock_20 > index_20
        and 1.0 <= atr_pct <= 4.0
        and vol10 >= vol50
    ):
        return None
    stop_level = min(b.low for b in bars[-10:]) - 0.5 * atr
    risk = last.close - stop_level
    if risk <= 0:
        return None
    return DailySignal("SWING", risk, 2 * risk, atr)
