"""Research layer: turns one stock's OHLCV history into indicators, levels and a snapshot.

Pure computation on pandas frames. Nothing here calls a provider or writes to the database.
Levels are ATR-based: stop 1.5 ATR away, target 1 at 3 ATR (2R), target 2 at 4.5 ATR (3R).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

import numpy as np
import pandas as pd

from app.domain.services.nse_mcp.horizons import StockSnapshot

STOP_ATR = 1.5
T1_ATR = 3.0
T2_ATR = 4.5
MIN_BARS = 30


@dataclass(frozen=True)
class Levels:
    stop: float
    target1: float
    target2: float
    risk_reward: float


def atr14(hist: pd.DataFrame) -> float | None:
    if len(hist) < 15:
        return None
    prev = hist["close"].shift(1)
    tr = pd.concat(
        [hist["high"] - hist["low"], (hist["high"] - prev).abs(), (hist["low"] - prev).abs()],
        axis=1,
    ).max(axis=1)
    val = tr.rolling(14).mean().iloc[-1]
    return None if pd.isna(val) else float(val)


def rsi14(close: pd.Series) -> float | None:
    if len(close) < 15:
        return None
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean().iloc[-1]
    loss = (-delta.clip(upper=0)).rolling(14).mean().iloc[-1]
    if pd.isna(gain) or pd.isna(loss):
        return None
    if loss == 0:
        return 100.0
    return float(100 - 100 / (1 + gain / loss))


def trade_levels(side: str, close: float, atr: float) -> Levels | None:
    """Stop, target 1 and target 2 for a long (BUY) or short (SELL) from the last close."""
    if atr is None or atr <= 0 or close <= 0:
        return None
    if side == "BUY":
        stop, t1, t2 = close - STOP_ATR * atr, close + T1_ATR * atr, close + T2_ATR * atr
    elif side == "SELL":
        stop, t1, t2 = close + STOP_ATR * atr, close - T1_ATR * atr, close - T2_ATR * atr
    else:
        return None
    return Levels(
        stop=round(stop, 2),
        target1=round(t1, 2),
        target2=round(t2, 2),
        risk_reward=round(T1_ATR / STOP_ATR, 2),
    )


def snapshot_from_history(symbol: str, hist: pd.DataFrame) -> StockSnapshot | None:
    """Build the same StockSnapshot the scanner uses, from history instead of a live quote."""
    if len(hist) < MIN_BARS:
        return None
    close = hist["close"]
    last = hist.iloc[-1]
    prev_close = float(close.iloc[-2]) if len(close) > 1 else None
    vol = hist["volume"]
    avg_vol = float(vol.tail(30).mean())
    last_vol = float(vol.iloc[-1])

    def ma(n: int) -> float | None:
        return float(close.tail(n).mean()) if len(close) >= n else None

    def ret(n: int) -> float | None:
        return float((close.iloc[-1] / close.iloc[-1 - n] - 1) * 100) if len(close) > n else None

    window = hist.tail(252)
    hi, lo = float(window["high"].max()), float(window["low"].min())
    pos = (float(last["close"]) - lo) / (hi - lo) * 100 if hi > lo else None
    rets = close.pct_change().tail(30).dropna()
    ann_vol = float(rets.std() * np.sqrt(252) * 100) if len(rets) > 1 else None
    return StockSnapshot(
        symbol=symbol,
        ltp=float(last["close"]),
        open=float(last["open"]),
        high=float(last["high"]),
        low=float(last["low"]),
        prev_close=prev_close,
        pct_change=(float(last["close"]) / prev_close - 1) * 100 if prev_close else None,
        volume=last_vol,
        avg_volume=avg_vol,
        volume_vs_avg_pct=(last_vol / avg_vol - 1) * 100 if avg_vol > 0 else None,
        ma20=ma(20),
        ma50=ma(50),
        ma200=ma(200),
        high52=hi,
        low52=lo,
        pos52=pos,
        perf_1w=ret(5),
        perf_1m=ret(21),
        perf_6m=ret(126),
        perf_1y=ret(252),
        ann_vol_pct=ann_vol,
        quote_time=str(pd.Timestamp(last.name).date()) if hasattr(last, "name") else None,
    )


def expected_rr(expected_return_pct: float, atr_pct: float | None) -> float:
    """Reward-to-risk implied by the model's expected move against a 1.5 ATR stop, capped at 3."""
    if not atr_pct or atr_pct <= 0:
        return 0.0
    return float(min(abs(expected_return_pct) / (STOP_ATR * atr_pct), 3.0))


def to_decimal(v: float | None) -> Decimal | None:
    return None if v is None else Decimal(str(round(v, 4)))
