"""MTS PRO strategy agents. Pure Python.

Each agent is a function of the bars up to and including the current bar, so it cannot see the
future. A signal carries side, entry (the current close), stop and target. Stops are 1 ATR and
targets 2 ATR, the same risk shape as the existing intraday engine, so agents are comparable.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.domain.services.mts_pro.indicators import Bar, atr_series, ema, latest_session, vwap_series
from app.domain.services.mts_pro.indicators import adx as adx_scalar
from app.domain.services.mts_pro.indicators import rsi as _rsi14

STOP_ATR = 1.0
TARGET_ATR = 2.0


@dataclass(frozen=True)
class AgentSignal:
    agent: str
    side: str  # BUY | SELL
    entry: float
    stop: float
    target: float
    atr: float


def _levels(side: str, entry: float, atr: float) -> tuple[float, float]:
    if side == "BUY":
        return entry - STOP_ATR * atr, entry + TARGET_ATR * atr
    return entry + STOP_ATR * atr, entry - TARGET_ATR * atr


def _atr(bars: list[Bar]) -> float | None:
    s = atr_series([b.high for b in bars], [b.low for b in bars], [b.close for b in bars])
    return s[-1] if s and s[-1] > 0 else None


def _avg_volume(bars: list[Bar], n: int = 20) -> float | None:
    if len(bars) < n + 1:
        return None
    return sum(b.volume for b in bars[-n - 1 : -1]) / n


def _signal(agent: str, side: str, bars: list[Bar]) -> AgentSignal | None:
    atr = _atr(bars)
    if atr is None:
        return None
    entry = bars[-1].close
    stop, target = _levels(side, entry, atr)
    return AgentSignal(agent, side, entry, stop, target, atr)


# 1. ORB: close through the 15-minute opening range (first three bars) on volume, once a day.
def orb_breakout(bars: list[Bar]) -> AgentSignal | None:
    sess = latest_session(bars)
    if len(sess) < 4:
        return None
    rng = sess[:3]
    hi, lo = max(b.high for b in rng), min(b.low for b in rng)
    last, prev = sess[-1], sess[-2]
    avg = _avg_volume(sess) or 0
    if avg <= 0 or last.volume < 1.5 * avg:
        return None
    if last.close > hi and prev.close <= hi:
        return _signal("ORB", "BUY", bars)
    if last.close < lo and prev.close >= lo:
        return _signal("ORB", "SELL", bars)
    return None


# 2. VWAP pullback: trend above or below VWAP, a pullback touching VWAP, then a resumption.
def vwap_pullback(bars: list[Bar]) -> AgentSignal | None:
    sess = latest_session(bars)
    if len(sess) < 25:
        return None
    vw = vwap_series(sess)
    closes = [b.close for b in sess]
    e9, e21 = ema(closes, 9)[-1], ema(closes, 21)[-1]
    last, prev = sess[-1], sess[-2]
    touched = min(b.low for b in sess[-4:-1]) <= vw[-2] * 1.001
    touched_short = max(b.high for b in sess[-4:-1]) >= vw[-2] * 0.999
    if e9 > e21 and last.close > vw[-1] and touched and last.close > prev.close:
        return _signal("VWAP_PULLBACK", "BUY", bars)
    if e9 < e21 and last.close < vw[-1] and touched_short and last.close < prev.close:
        return _signal("VWAP_PULLBACK", "SELL", bars)
    return None


# 3. Momentum breakout: a tight 10-bar consolidation broken on heavy volume.
def momentum_breakout(bars: list[Bar]) -> AgentSignal | None:
    if len(bars) < 12:
        return None
    atr = _atr(bars)
    if atr is None:
        return None
    box = bars[-11:-1]
    hi, lo = max(b.high for b in box), min(b.low for b in box)
    if (hi - lo) > 2.0 * atr:  # not a consolidation
        return None
    avg = _avg_volume(bars) or 0
    last = bars[-1]
    if avg <= 0 or last.volume < 2.0 * avg:
        return None
    if last.close > hi:
        return _signal("MOMENTUM_BREAKOUT", "BUY", bars)
    if last.close < lo:
        return _signal("MOMENTUM_BREAKOUT", "SELL", bars)
    return None


# 4. EMA trend: 9 over 21 over 50 (or the reverse), a pullback to the 21, a close back past the 9.
def ema_trend(bars: list[Bar]) -> AgentSignal | None:
    closes = [b.close for b in bars]
    if len(closes) < 50:
        return None
    e9, e21, e50 = ema(closes, 9)[-1], ema(closes, 21)[-1], ema(closes, 50)[-1]
    last = bars[-1]
    if e9 > e21 > e50 and last.low <= e21 and last.close > e9:
        return _signal("EMA_TREND", "BUY", bars)
    if e9 < e21 < e50 and last.high >= e21 and last.close < e9:
        return _signal("EMA_TREND", "SELL", bars)
    return None


# 5. RSI mean reversion: RSI extreme and a reversal bar, only outside a strong trend (ADX below 25).
def rsi_reversion(bars: list[Bar]) -> AgentSignal | None:
    closes = [b.close for b in bars]
    rsi = _rsi14(closes)
    trend = adx_scalar([b.high for b in bars], [b.low for b in bars], closes)
    if rsi is None or trend is None or trend >= 25:
        return None
    vw = vwap_series(latest_session(bars))[-1]
    last, prev = bars[-1], bars[-2]
    if rsi < 30 and last.close > prev.close and last.close <= vw * 0.995:
        return _signal("RSI_REVERSION", "BUY", bars)
    if rsi > 70 and last.close < prev.close and last.close >= vw * 1.005:
        return _signal("RSI_REVERSION", "SELL", bars)
    return None


def _supertrend_direction(bars: list[Bar], period: int = 10, mult: float = 3.0) -> list[int]:
    """+1 for an uptrend, -1 for a downtrend, one value per bar."""
    atr = atr_series([b.high for b in bars], [b.low for b in bars], [b.close for b in bars], period)
    dirs: list[int] = []
    direction = 1
    upper = lower = 0.0
    for i, b in enumerate(bars):
        if i < period - 1 or i - (period - 1) >= len(atr):
            dirs.append(direction)
            continue
        a = atr[i - (period - 1)]
        mid = (b.high + b.low) / 2
        bu, bl = mid + mult * a, mid - mult * a
        if i == period - 1:
            upper, lower = bu, bl
        else:
            prev_close = bars[i - 1].close
            upper = bu if (bu < upper or prev_close > upper) else upper
            lower = bl if (bl > lower or prev_close < lower) else lower
        if direction == 1 and b.close < lower:
            direction = -1
        elif direction == -1 and b.close > upper:
            direction = 1
        dirs.append(direction)
    return dirs


def _di(bars: list[Bar], n: int = 14) -> tuple[float, float] | None:
    if len(bars) < n + 1:
        return None
    pdm = mdm = tr = 0.0
    for i in range(len(bars) - n, len(bars)):
        up = bars[i].high - bars[i - 1].high
        dn = bars[i - 1].low - bars[i].low
        pdm += up if up > dn and up > 0 else 0.0
        mdm += dn if dn > up and dn > 0 else 0.0
        tr += max(
            bars[i].high - bars[i].low,
            abs(bars[i].high - bars[i - 1].close),
            abs(bars[i].low - bars[i - 1].close),
        )
    if tr <= 0:
        return None
    return pdm / tr * 100, mdm / tr * 100


# 6. Supertrend + ADX: the Supertrend flips on this bar, ADX shows a trend, and DI agrees.
def supertrend_adx(bars: list[Bar]) -> AgentSignal | None:
    if len(bars) < 40:
        return None
    dirs = _supertrend_direction(bars)
    if len(dirs) < 2 or dirs[-1] == dirs[-2]:
        return None
    trend = adx_scalar([b.high for b in bars], [b.low for b in bars], [b.close for b in bars])
    di = _di(bars)
    if trend is None or di is None or trend < 20:
        return None
    if dirs[-1] == 1 and di[0] > di[1]:
        return _signal("SUPERTREND_ADX", "BUY", bars)
    if dirs[-1] == -1 and di[1] > di[0]:
        return _signal("SUPERTREND_ADX", "SELL", bars)
    return None


AGENTS: dict[str, Callable[[list[Bar]], AgentSignal | None]] = {
    "ORB": orb_breakout,
    "VWAP_PULLBACK": vwap_pullback,
    "MOMENTUM_BREAKOUT": momentum_breakout,
    "EMA_TREND": ema_trend,
    "RSI_REVERSION": rsi_reversion,
    "SUPERTREND_ADX": supertrend_adx,
}
