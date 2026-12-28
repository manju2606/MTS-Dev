"""Indicators and the bar type for the MTS PRO platform. Self-contained: no other platform module
is imported, so MTS PRO can change or be moved without touching the existing trading code.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Bar:
    open: float
    high: float
    low: float
    close: float
    volume: float
    session: str | None = None  # trading day, used to restart VWAP and select today's bars


def ema(values: list[float], n: int) -> list[float]:
    """Exponential moving average seeded with the first n-bar simple average."""
    if len(values) < n or n <= 0:
        return []
    k = 2.0 / (n + 1)
    out = [sum(values[:n]) / n]
    for v in values[n:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def true_range(highs: list[float], lows: list[float], closes: list[float]) -> list[float]:
    trs = [highs[0] - lows[0]]
    for i in range(1, len(closes)):
        trs.append(
            max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        )
    return trs


def atr_series(
    highs: list[float], lows: list[float], closes: list[float], n: int = 14
) -> list[float]:
    """Wilder's ATR. The first value is the mean of the first n true ranges."""
    trs = true_range(highs, lows, closes)
    if len(trs) < n:
        return []
    out = [sum(trs[:n]) / n]
    for tr in trs[n:]:
        out.append((out[-1] * (n - 1) + tr) / n)
    return out


def adx(highs: list[float], lows: list[float], closes: list[float], n: int = 14) -> float | None:
    """Wilder's ADX from the latest bars. None when there is not enough history."""
    if len(closes) < 2 * n + 1:
        return None
    plus, minus, trs = [], [], []
    for i in range(1, len(closes)):
        up = highs[i] - highs[i - 1]
        down = lows[i - 1] - lows[i]
        plus.append(up if up > down and up > 0 else 0.0)
        minus.append(down if down > up and down > 0 else 0.0)
        trs.append(
            max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        )
    tr_s, p_s, m_s = sum(trs[:n]), sum(plus[:n]), sum(minus[:n])
    dxs: list[float] = []
    for i in range(n, len(trs)):
        if i > n:
            tr_s = tr_s - tr_s / n + trs[i]
            p_s = p_s - p_s / n + plus[i]
            m_s = m_s - m_s / n + minus[i]
        pdi = 100 * p_s / tr_s if tr_s else 0.0
        mdi = 100 * m_s / tr_s if tr_s else 0.0
        denom = pdi + mdi
        dxs.append(100 * abs(pdi - mdi) / denom if denom else 0.0)
    if len(dxs) < n:
        return None
    value = sum(dxs[:n]) / n
    for dx in dxs[n:]:
        value = (value * (n - 1) + dx) / n
    return value


def rsi(closes: list[float], n: int = 14) -> float | None:
    """Wilder's RSI on closes. None when there are fewer than n + 1 closes."""
    if len(closes) < n + 1:
        return None
    gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for g, lo in zip(gains[n:], losses[n:], strict=True):
        ag = (ag * (n - 1) + g) / n
        al = (al * (n - 1) + lo) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def latest_session(bars: list[Bar]) -> list[Bar]:
    """Bars of the most recent trading day in the list."""
    if not bars:
        return []
    day = bars[-1].session
    start = len(bars) - 1
    while start > 0 and bars[start - 1].session == day:
        start -= 1
    return bars[start:]


def vwap_series(bars: list[Bar]) -> list[float]:
    """Cumulative VWAP that restarts on each session."""
    out: list[float] = []
    pv = vol = 0.0
    prev = None
    for b in bars:
        if b.session != prev:
            pv = vol = 0.0
            prev = b.session
        typical = (b.high + b.low + b.close) / 3
        pv += typical * b.volume
        vol += b.volume
        out.append(pv / vol if vol > 0 else b.close)
    return out
