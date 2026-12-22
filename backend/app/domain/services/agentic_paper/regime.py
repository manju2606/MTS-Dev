"""Rule-based market regime classification from daily index bars. Pure Python.

Trend uses Nifty's EMAs, EMA slope and ADX, confirmed by Bank Nifty. Volatility uses ATR as a
percentile of its own history, plus India VIX. The result is "uncertain" when the two indices
disagree, which means no regime is claimed. Regimes only suggest strategy types. Nothing here
changes risk limits, and nothing here places orders.

Not implemented yet: Hidden Markov and Gaussian mixture models. They would be added as
challengers to these rules, and the rules stay the baseline.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Thresholds. Named here so they can be reviewed and tuned against history.
ADX_TREND = 25.0  # ADX at or above this means a trend
ADX_SIDEWAYS = 20.0  # ADX below this means no trend
SLOPE_STRONG_PCT = 0.5  # 5-day EMA20 change (%) needed for a strong trend
SLOPE_FLAT_PCT = 0.2  # below this the EMA is flat
ATR_HIGH_PCTILE = 80.0
ATR_LOW_PCTILE = 20.0
ATR_LOOKBACK = 120
VIX_HIGH = 18.0
VIX_LOW = 11.0
EXPANSION_RATIO = 1.25
CONTRACTION_RATIO = 0.80

TRENDS = (
    "strong_bullish",
    "weak_bullish",
    "strong_bearish",
    "weak_bearish",
    "sideways",
    "uncertain",
)
VOLATILITIES = (
    "high_volatility",
    "low_volatility",
    "volatility_expansion",
    "volatility_contraction",
    "normal_volatility",
)

STRATEGY_HINTS: dict[str, list[str]] = {
    "strong_bullish": [
        "swing_momentum",
        "swing_trend_following",
        "intraday_breakout",
        "btst_momentum",
    ],
    "weak_bullish": ["swing_pullback", "vwap_reversal", "rsi_reversal"],
    "strong_bearish": ["intraday_short_breakdown", "swing_trend_following"],
    "weak_bearish": ["vwap_reversal", "rsi_reversal"],
    "sideways": ["rsi_reversal", "vwap_reversal", "opening_range_breakout"],
    "uncertain": [],
}
VOLATILITY_NOTES: dict[str, str] = {
    "high_volatility": "Wide ranges: prefer fewer, smaller entries. Breakouts fail more often.",
    "volatility_expansion": "Ranges are widening: confirm breakouts before entering.",
    "volatility_contraction": "Ranges are narrowing: a breakout may be near, not yet confirmed.",
    "low_volatility": "Quiet market: targets are harder to reach within a session.",
    "normal_volatility": "Typical volatility.",
}


def ema(values: list[float], n: int) -> list[float]:
    if not values:
        return []
    k = 2.0 / (n + 1)
    out = [values[0]]
    for v in values[1:]:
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
    """Wilder's ATR: the first value is the mean of the first n true ranges."""
    trs = true_range(highs, lows, closes)
    if len(trs) < n:
        return []
    out = [sum(trs[:n]) / n]
    for tr in trs[n:]:
        out.append((out[-1] * (n - 1) + tr) / n)
    return out


def adx(highs: list[float], lows: list[float], closes: list[float], n: int = 14) -> float | None:
    """Wilder's ADX. Returns None when there are too few bars to compute it."""
    if len(closes) < 2 * n + 1:
        return None
    plus_dm, minus_dm, trs = [], [], []
    for i in range(1, len(closes)):
        up = highs[i] - highs[i - 1]
        down = lows[i - 1] - lows[i]
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
        trs.append(
            max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        )
    tr_s = sum(trs[:n])
    p_s = sum(plus_dm[:n])
    m_s = sum(minus_dm[:n])
    dxs = []
    for i in range(n, len(trs)):
        if i > n:
            tr_s = tr_s - tr_s / n + trs[i]
            p_s = p_s - p_s / n + plus_dm[i]
            m_s = m_s - m_s / n + minus_dm[i]
        pdi = 100 * p_s / tr_s if tr_s else 0.0
        mdi = 100 * m_s / tr_s if tr_s else 0.0
        denom = pdi + mdi
        dxs.append(100 * abs(pdi - mdi) / denom if denom else 0.0)
    if len(dxs) < n:
        return None
    val = sum(dxs[:n]) / n
    for dx in dxs[n:]:
        val = (val * (n - 1) + dx) / n
    return val


@dataclass(frozen=True)
class IndexBars:
    highs: list[float]
    lows: list[float]
    closes: list[float]


@dataclass(frozen=True)
class RegimeResult:
    trend: str
    volatility: str
    confidence: str  # high | medium | low
    evidence: dict = field(default_factory=dict)
    strategy_hints: list[str] = field(default_factory=list)
    volatility_note: str = ""


def _percentile_rank(values: list[float], x: float) -> float:
    if not values:
        return 50.0
    below = sum(1 for v in values if v < x)
    return 100.0 * below / len(values)


def _trend(nifty: IndexBars, bank: IndexBars | None) -> tuple[str, dict]:
    c = nifty.closes
    e20 = ema(c, 20)
    e50 = ema(c, 50)
    adx_v = adx(nifty.highs, nifty.lows, c)
    slope = (e20[-1] - e20[-6]) / e20[-6] * 100 if len(e20) > 6 else 0.0
    ev: dict = {
        "close": round(c[-1], 2),
        "ema20": round(e20[-1], 2),
        "ema50": round(e50[-1], 2),
        "ema20_slope_5d_pct": round(slope, 3),
        "adx14": None if adx_v is None else round(adx_v, 2),
    }
    if len(c) < 50 or adx_v is None:
        return "uncertain", {**ev, "reason": "not enough history for trend rules"}

    bank_ret = None
    if bank is not None and len(bank.closes) > 5:
        bank_ret = (bank.closes[-1] - bank.closes[-6]) / bank.closes[-6] * 100
        ev["bank_nifty_5d_pct"] = round(bank_ret, 3)
        nifty_ret = (c[-1] - c[-6]) / c[-6] * 100
        if (bank_ret > 0.3 and nifty_ret < -0.3) or (bank_ret < -0.3 and nifty_ret > 0.3):
            return "uncertain", {**ev, "reason": "Nifty and Bank Nifty disagree over 5 days"}

    if adx_v < ADX_SIDEWAYS or abs(slope) < SLOPE_FLAT_PCT:
        return "sideways", ev
    bullish_stack = c[-1] > e20[-1] > e50[-1]
    bearish_stack = c[-1] < e20[-1] < e50[-1]
    if bullish_stack and slope > 0:
        return (
            "strong_bullish" if adx_v >= ADX_TREND and slope >= SLOPE_STRONG_PCT else "weak_bullish"
        ), ev
    if bearish_stack and slope < 0:
        return (
            "strong_bearish"
            if adx_v >= ADX_TREND and slope <= -SLOPE_STRONG_PCT
            else "weak_bearish"
        ), ev
    return "sideways", {**ev, "reason": "price and EMAs do not agree"}


def _volatility(nifty: IndexBars, vix: list[float] | None) -> tuple[str, dict]:
    atr = atr_series(nifty.highs, nifty.lows, nifty.closes)
    ev: dict = {}
    if len(atr) < 2:
        return "normal_volatility", {"reason": "not enough history for ATR"}
    atr_pct = atr[-1] / nifty.closes[-1] * 100
    history = [a / nifty.closes[len(nifty.closes) - len(atr) + i] * 100 for i, a in enumerate(atr)]
    pct_rank = _percentile_rank(history[-ATR_LOOKBACK:-1] or history[:-1], history[-1])
    ratio = atr[-1] / atr[-11] if len(atr) > 11 and atr[-11] else 1.0
    ev.update(
        {
            "atr14_pct": round(atr_pct, 3),
            "atr_percentile": round(pct_rank, 1),
            "atr_ratio_10d": round(ratio, 3),
        }
    )
    vix_now = vix[-1] if vix else None
    if vix_now is not None:
        ev["india_vix"] = round(vix_now, 2)

    high = pct_rank >= ATR_HIGH_PCTILE or (vix_now is not None and vix_now >= VIX_HIGH)
    low = pct_rank <= ATR_LOW_PCTILE and (vix_now is None or vix_now <= VIX_LOW)
    if high:
        return "high_volatility", ev
    if ratio >= EXPANSION_RATIO:
        return "volatility_expansion", ev
    if ratio <= CONTRACTION_RATIO:
        return "volatility_contraction", ev
    if low:
        return "low_volatility", ev
    return "normal_volatility", ev


def classify(
    nifty: IndexBars, bank: IndexBars | None = None, vix: list[float] | None = None
) -> RegimeResult:
    trend, t_ev = _trend(nifty, bank)
    volatility, v_ev = _volatility(nifty, vix)
    if trend == "uncertain":
        confidence = "low"
    elif (
        trend in ("strong_bullish", "strong_bearish") and t_ev.get("bank_nifty_5d_pct") is not None
    ):
        same_sign = (t_ev["bank_nifty_5d_pct"] > 0) == (trend == "strong_bullish")
        confidence = "high" if same_sign else "medium"
    else:
        confidence = "medium"
    return RegimeResult(
        trend=trend,
        volatility=volatility,
        confidence=confidence,
        evidence={"trend": t_ev, "volatility": v_ev},
        strategy_hints=list(STRATEGY_HINTS[trend]),
        volatility_note=VOLATILITY_NOTES[volatility],
    )
