"""Intraday strategy signals. Pure Python.

Each strategy inspects the latest CLOSED candle only, using bars up to and including it.
Later bars never change an earlier result (see tests). A signal carries the evidence it used.
Stops and targets are ATR multiples. These are research signals: they do not place orders.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.services.agentic_paper.regime import atr_series, ema


@dataclass(frozen=True)
class Bar:
    open: float
    high: float
    low: float
    close: float
    volume: float
    session: str | None = None  # trading day; VWAP restarts and opening ranges use the latest day


@dataclass(frozen=True)
class Signal:
    strategy: str
    side: str  # BUY | SELL
    entry: float
    stop: float
    target: float
    evidence: dict = field(default_factory=dict)


def latest_session(bars: list[Bar]) -> list[Bar]:
    """The bars of the most recent trading day. All bars when they carry no day label."""
    if not bars or bars[-1].session is None:
        return bars
    last = bars[-1].session
    start = next(i for i, b in enumerate(bars) if b.session == last)
    return bars[start:]


def vwap_series(bars: list[Bar]) -> list[float]:
    """Intraday VWAP that restarts at each trading day (one day when the bars carry no label)."""
    out: list[float] = []
    pv = vol = 0.0
    current: str | None = None
    for b in bars:
        if b.session is not None and b.session != current:
            pv = vol = 0.0
            current = b.session
        typical = (b.high + b.low + b.close) / 3
        pv += typical * b.volume
        vol += b.volume
        out.append(pv / vol if vol else b.close)
    return out


# The first target sits 2.5 ATR away, so the reward-to-risk clears the engine's 2:1 minimum
# with room. At exactly 2 ATR, rounding put intraday entries on the rejection line.
@dataclass(frozen=True)
class StrategyParams:
    """Per-strategy stop and target distances, in ATR multiples."""

    stop_atr: float = 1.0
    target_atr: float = 2.5  # 2.5 ATR keeps the reward-to-risk clear of the engine's 2:1 minimum


# One entry per strategy. Defaults are the values used so far; edit a row to change one strategy.
STRATEGY_PARAMS: dict[str, StrategyParams] = {}


def strategy_params(name: str) -> StrategyParams:
    return STRATEGY_PARAMS.get(name, StrategyParams())


def set_strategy_params(name: str, params: StrategyParams) -> None:
    if name not in STRATEGIES:
        raise ValueError(f"unknown strategy: {name}")
    if params.stop_atr <= 0 or params.target_atr <= 0:
        raise ValueError("stop and target must be positive ATR multiples")
    STRATEGY_PARAMS[name] = params


def _levels(entry: float, atr: float, side: str, params: StrategyParams) -> tuple[float, float]:
    if side == "BUY":
        return entry - params.stop_atr * atr, entry + params.target_atr * atr
    return entry + params.stop_atr * atr, entry - params.target_atr * atr


def _atr(bars: list[Bar]) -> float | None:
    s = atr_series([b.high for b in bars], [b.low for b in bars], [b.close for b in bars])
    return s[-1] if s else None


def _signal(name: str, side: str, bars: list[Bar], evidence: dict) -> Signal | None:
    atr = _atr(bars)
    if atr is None or atr <= 0:
        return None
    entry = bars[-1].close
    stop, target = _levels(entry, atr, side, strategy_params(name))
    return Signal(
        name,
        side,
        round(entry, 4),
        round(stop, 4),
        round(target, 4),
        {**evidence, "atr14": round(atr, 4)},
    )


def _avg_volume(bars: list[Bar], n: int) -> float | None:
    if len(bars) < n + 1:
        return None
    return sum(b.volume for b in bars[-n - 1 : -1]) / n


def opening_range_breakout(bars: list[Bar], range_bars: int = 3) -> Signal | None:
    """Close above the high of the first `range_bars` candles of the latest session."""
    today = latest_session(bars)
    if len(today) <= range_bars:
        return None
    hi = max(b.high for b in today[:range_bars])
    if bars[-1].close > hi:
        return _signal("opening_range_breakout", "BUY", bars, {"range_high": hi})
    return None


def vwap_breakout(bars: list[Bar]) -> Signal | None:
    """Close crosses above session VWAP on above-average volume."""
    if len(bars) < 22:
        return None
    v = vwap_series(bars)
    avg = _avg_volume(bars, 20)
    if avg is None:
        return None
    crossed = bars[-2].close <= v[-2] and bars[-1].close > v[-1]
    if crossed and bars[-1].volume >= avg:
        return _signal("vwap_breakout", "BUY", bars, {"vwap": round(v[-1], 4)})
    return None


def vwap_reversal(bars: list[Bar], stretch_pct: float = 1.0) -> Signal | None:
    """Price stretched more than `stretch_pct` below VWAP, then closes back above it."""
    if len(bars) < 5:
        return None
    v = vwap_series(bars)
    stretched = min(b.low for b in bars[-5:-1]) < v[-2] * (1 - stretch_pct / 100)
    if stretched and bars[-2].close < v[-2] and bars[-1].close > v[-1]:
        return _signal("vwap_reversal", "BUY", bars, {"vwap": round(v[-1], 4)})
    return None


def ema_crossover(bars: list[Bar], fast: int = 9, slow: int = 21) -> Signal | None:
    if len(bars) < slow + 2:
        return None
    closes = [b.close for b in bars]
    f, s = ema(closes, fast), ema(closes, slow)
    if f[-2] <= s[-2] and f[-1] > s[-1]:
        return _signal(
            "ema_crossover", "BUY", bars, {"fast": round(f[-1], 4), "slow": round(s[-1], 4)}
        )
    return None


def momentum_breakout(
    bars: list[Bar], lookback: int = 10, min_roc_pct: float = 0.5
) -> Signal | None:
    """Close above the highest high of the previous `lookback` candles, with momentum."""
    if len(bars) < lookback + 2:
        return None
    prior_high = max(b.high for b in bars[-lookback - 1 : -1])
    roc = (bars[-1].close - bars[-lookback - 1].close) / bars[-lookback - 1].close * 100
    if bars[-1].close > prior_high and roc >= min_roc_pct:
        return _signal(
            "momentum_breakout", "BUY", bars, {"prior_high": prior_high, "roc_pct": round(roc, 3)}
        )
    return None


def volume_breakout(bars: list[Bar], lookback: int = 20, volume_mult: float = 2.0) -> Signal | None:
    """Close above the prior high on at least `volume_mult` times average volume."""
    if len(bars) < lookback + 1:
        return None
    avg = _avg_volume(bars, lookback)
    prior_high = max(b.high for b in bars[-lookback - 1 : -1])
    if avg and bars[-1].close > prior_high and bars[-1].volume >= volume_mult * avg:
        return _signal(
            "volume_breakout", "BUY", bars, {"volume_ratio": round(bars[-1].volume / avg, 2)}
        )
    return None


def rsi_reversal(bars: list[Bar], period: int = 14, oversold: float = 30.0) -> Signal | None:
    """RSI crosses back above the oversold level."""
    if len(bars) < period + 2:
        return None
    closes = [b.close for b in bars]

    def rsi_at(end: int) -> float:
        seg = closes[end - period : end + 1]
        gains = [max(seg[i] - seg[i - 1], 0) for i in range(1, len(seg))]
        losses = [max(seg[i - 1] - seg[i], 0) for i in range(1, len(seg))]
        ag, al = sum(gains) / period, sum(losses) / period
        return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)

    prev, now = rsi_at(len(closes) - 2), rsi_at(len(closes) - 1)
    if prev < oversold <= now:
        return _signal(
            "rsi_reversal", "BUY", bars, {"rsi_prev": round(prev, 2), "rsi": round(now, 2)}
        )
    return None


def support_resistance_breakout(bars: list[Bar], lookback: int = 20) -> Signal | None:
    """Two consecutive closes above the highest close of the prior `lookback` candles."""
    if len(bars) < lookback + 2:
        return None
    resistance = max(b.close for b in bars[-lookback - 2 : -2])
    if bars[-2].close > resistance and bars[-1].close > resistance:
        return _signal(
            "support_resistance_breakout", "BUY", bars, {"resistance": round(resistance, 4)}
        )
    return None


def pullback_continuation(bars: list[Bar], tolerance_pct: float = 0.3) -> Signal | None:
    """Uptrend (EMA9 above EMA21); latest low touches EMA21 and the close recovers above it."""
    if len(bars) < 25:
        return None
    closes = [b.close for b in bars]
    f, s = ema(closes, 9), ema(closes, 21)
    touched = bars[-1].low <= s[-1] * (1 + tolerance_pct / 100)
    if f[-1] > s[-1] and touched and bars[-1].close > s[-1]:
        return _signal("pullback_continuation", "BUY", bars, {"ema21": round(s[-1], 4)})
    return None


def failed_breakout_reversal(bars: list[Bar], lookback: int = 20) -> Signal | None:
    """Previous candle broke above the prior high and closed back below it: a short setup."""
    if len(bars) < lookback + 2:
        return None
    prior_high = max(b.high for b in bars[-lookback - 2 : -2])
    prev = bars[-2]
    if prev.high > prior_high and prev.close < prior_high and bars[-1].close < prior_high:
        return _signal(
            "failed_breakout_reversal", "SELL", bars, {"prior_high": round(prior_high, 4)}
        )
    return None


def opening_range_breakdown(bars: list[Bar], range_bars: int = 3) -> Signal | None:
    """Mirror of the opening range breakout: close below the low of the first candles of the day."""
    today = latest_session(bars)
    if len(today) <= range_bars:
        return None
    lo = min(b.low for b in today[:range_bars])
    if bars[-1].close < lo:
        return _signal("opening_range_breakdown", "SELL", bars, {"range_low": lo})
    return None


def vwap_rejection(bars: list[Bar]) -> Signal | None:
    """Close crosses below session VWAP on above-average volume (a rejected rally)."""
    if len(bars) < 22:
        return None
    v = vwap_series(bars)
    avg = _avg_volume(bars, 20)
    if avg is None:
        return None
    crossed = bars[-2].close >= v[-2] and bars[-1].close < v[-1]
    if crossed and bars[-1].volume >= avg:
        return _signal("vwap_rejection", "SELL", bars, {"vwap": round(v[-1], 4)})
    return None


def ema_crossover_down(bars: list[Bar], fast: int = 9, slow: int = 21) -> Signal | None:
    if len(bars) < slow + 2:
        return None
    closes = [b.close for b in bars]
    f, s = ema(closes, fast), ema(closes, slow)
    if f[-2] >= s[-2] and f[-1] < s[-1]:
        return _signal(
            "ema_crossover_down", "SELL", bars, {"fast": round(f[-1], 4), "slow": round(s[-1], 4)}
        )
    return None


def momentum_breakdown(
    bars: list[Bar], lookback: int = 10, min_roc_pct: float = 0.5
) -> Signal | None:
    """Close below the lowest low of the previous `lookback` candles, with downside momentum."""
    if len(bars) < lookback + 2:
        return None
    prior_low = min(b.low for b in bars[-lookback - 1 : -1])
    roc = (bars[-1].close - bars[-lookback - 1].close) / bars[-lookback - 1].close * 100
    if bars[-1].close < prior_low and roc <= -min_roc_pct:
        return _signal(
            "momentum_breakdown", "SELL", bars, {"prior_low": prior_low, "roc_pct": round(roc, 3)}
        )
    return None


def volume_breakdown(
    bars: list[Bar], lookback: int = 20, volume_mult: float = 2.0
) -> Signal | None:
    """Close below the prior low on at least `volume_mult` times average volume."""
    if len(bars) < lookback + 1:
        return None
    avg = _avg_volume(bars, lookback)
    prior_low = min(b.low for b in bars[-lookback - 1 : -1])
    if avg and bars[-1].close < prior_low and bars[-1].volume >= volume_mult * avg:
        return _signal(
            "volume_breakdown", "SELL", bars, {"volume_ratio": round(bars[-1].volume / avg, 2)}
        )
    return None


def support_breakdown(bars: list[Bar], lookback: int = 20) -> Signal | None:
    """Two consecutive closes below the lowest close of the prior `lookback` candles."""
    if len(bars) < lookback + 2:
        return None
    support = min(b.close for b in bars[-lookback - 2 : -2])
    if bars[-2].close < support and bars[-1].close < support:
        return _signal("support_breakdown", "SELL", bars, {"support": round(support, 4)})
    return None


STRATEGIES = {
    "opening_range_breakout": opening_range_breakout,
    "vwap_breakout": vwap_breakout,
    "vwap_reversal": vwap_reversal,
    "ema_crossover": ema_crossover,
    "momentum_breakout": momentum_breakout,
    "volume_breakout": volume_breakout,
    "rsi_reversal": rsi_reversal,
    "support_resistance_breakout": support_resistance_breakout,
    "pullback_continuation": pullback_continuation,
    "failed_breakout_reversal": failed_breakout_reversal,
    "opening_range_breakdown": opening_range_breakdown,
    "vwap_rejection": vwap_rejection,
    "ema_crossover_down": ema_crossover_down,
    "momentum_breakdown": momentum_breakdown,
    "volume_breakdown": volume_breakdown,
    "support_breakdown": support_breakdown,
}


def evaluate_all(bars: list[Bar]) -> list[Signal]:
    out = []
    for fn in STRATEGIES.values():
        sig = fn(bars)
        if sig is not None:
            out.append(sig)
    return out


# Every strategy starts with the default parameters; the table can then be edited per strategy.
for _name in STRATEGIES:
    STRATEGY_PARAMS.setdefault(_name, StrategyParams())
