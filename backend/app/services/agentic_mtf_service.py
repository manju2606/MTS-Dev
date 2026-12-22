"""Multi-timeframe analysis for one NSE stock, from yfinance bars (SYMBOL.NS).

An intraday candle still forming is dropped, so the analysis only uses closed candles.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.domain.services.agentic_paper import timeframes as T

IST = ZoneInfo("Asia/Kolkata")
# timeframe -> (yfinance interval, yfinance period, bar length)
SPECS: dict[str, tuple[str, str, timedelta]] = {
    "1D": ("1d", "2y", timedelta(days=1)),
    "1H": ("1h", "730d", timedelta(hours=1)),
    "15m": ("15m", "60d", timedelta(minutes=15)),
    "5m": ("5m", "60d", timedelta(minutes=5)),
}


def _closed_only(df, bar: timedelta):
    """Drop the last row if its candle has not closed yet."""
    if len(df) == 0:
        return df
    last_start = df.index[-1]
    now = datetime.now(IST)
    if last_start.tzinfo is None:
        now = now.replace(tzinfo=None)
    if last_start + bar > now:
        return df.iloc[:-1]
    return df


def _fetch_sync(symbol: str) -> dict[str, T.TimeframeBars]:
    import yfinance as yf

    out: dict[str, T.TimeframeBars] = {}
    for tf, (interval, period, bar) in SPECS.items():
        try:
            df = yf.Ticker(f"{symbol}.NS").history(
                period=period, interval=interval, auto_adjust=False
            )
        except Exception:
            continue
        if df is None or len(df) == 0:
            continue
        df = _closed_only(df, bar)
        out[tf] = _to_bars(df)
        if tf == "1D":
            weekly = (
                df.resample("W-FRI")
                .agg({"High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
                .dropna()
            )
            out["1W"] = _to_bars(weekly)
    return out


def _to_bars(df) -> T.TimeframeBars:
    return T.TimeframeBars(
        highs=[float(v) for v in df["High"]],
        lows=[float(v) for v in df["Low"]],
        closes=[float(v) for v in df["Close"]],
        volumes=[float(v) for v in df["Volume"]],
    )


async def analyse_symbol(symbol: str) -> dict[str, Any]:
    symbol = symbol.upper().replace(".NS", "")
    frames = await asyncio.to_thread(_fetch_sync, symbol)
    out = T.alignment(frames)
    out["symbol"] = symbol
    out["source"] = "yfinance bars (closed candles only); observed market data, not a forecast"
    out["as_of"] = datetime.now(IST).isoformat(timespec="minutes")
    return out


def _daily_sync(symbol: str) -> tuple[T.TimeframeBars, list[float]]:
    import yfinance as yf

    df = yf.Ticker(f"{symbol}.NS").history(period="2y", interval="1d", auto_adjust=False)
    nifty = yf.Ticker("^NSEI").history(period="2y", interval="1d", auto_adjust=False)
    return _to_bars(df), [float(v) for v in nifty["Close"]]


async def analyse_early(symbol: str) -> dict[str, Any]:
    from app.domain.services.agentic_paper import early

    symbol = symbol.upper().replace(".NS", "")
    bars, nifty_closes = await asyncio.to_thread(_daily_sync, symbol)
    b = early.Bars(bars.highs, bars.lows, bars.closes, bars.volumes)
    out = early.analyse(b, nifty_closes)
    out["symbol"] = symbol
    out["source"] = "yfinance daily bars; observed market data, not a forecast"
    out["as_of"] = datetime.now(IST).isoformat(timespec="minutes")
    return out
