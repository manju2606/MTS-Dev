"""Five-minute bars for MTS PRO from Yahoo Finance. Its own fetch, no other platform module."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import yfinance as yf

from app.domain.services.mts_pro.indicators import Bar

IST = ZoneInfo("Asia/Kolkata")
FETCH_TIMEOUT_SECONDS = 25.0
FRESH_WITHIN = timedelta(minutes=12)  # bars older than this are not used
UNIVERSE = [
    "RELIANCE",
    "TCS",
    "HDFCBANK",
    "ICICIBANK",
    "INFY",
    "SBIN",
    "BHARTIARTL",
    "ITC",
    "LT",
    "AXISBANK",
    "KOTAKBANK",
    "BAJFINANCE",
    "MARUTI",
    "SUNPHARMA",
    "TITAN",
    "ASIANPAINT",
    "HINDUNILVR",
    "NTPC",
    "POWERGRID",
    "ONGC",
    "TATAMOTORS",
    "TATASTEEL",
    "JSWSTEEL",
    "ADANIENT",
    "WIPRO",
    "HCLTECH",
    "M&M",
    "DRREDDY",
]


def _fetch_sync(symbol: str) -> tuple[list[Bar], datetime | None]:
    df = yf.Ticker(f"{symbol}.NS").history(period="5d", interval="5m", auto_adjust=False)
    if df is None or len(df) == 0:
        return [], None
    df = df.dropna()
    df.index = df.index.tz_convert(IST)
    bars = [
        Bar(
            float(r["Open"]),
            float(r["High"]),
            float(r["Low"]),
            float(r["Close"]),
            float(r["Volume"]),
            session=ts.date().isoformat(),
        )
        for ts, r in df.iterrows()
    ]
    return bars, df.index[-1].to_pydatetime()


async def fresh_bars(symbols: list[str], now: datetime) -> dict[str, list[Bar]]:
    """Bars for symbols whose latest bar is current. Stale or failed symbols are left out, so no
    agent trades on them."""
    out: dict[str, list[Bar]] = {}
    for sym in symbols:
        try:
            bars, last = await asyncio.wait_for(
                asyncio.to_thread(_fetch_sync, sym), timeout=FETCH_TIMEOUT_SECONDS
            )
        except Exception:
            continue
        if bars and last is not None and now - last <= FRESH_WITHIN:
            out[sym] = bars
    return out
