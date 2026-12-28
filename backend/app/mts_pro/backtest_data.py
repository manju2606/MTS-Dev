"""Five-minute bars for backtests: the same shape the live fetch uses, from Yahoo Finance."""

from __future__ import annotations

from collections import defaultdict
from datetime import time as dtime
from zoneinfo import ZoneInfo

import yfinance as yf

from app.domain.services.mts_pro.indicators import Bar

IST = ZoneInfo("Asia/Kolkata")
WARMUP = 30
ENTRY_CUTOFF = dtime(15, 10)


def load_days(symbol: str) -> dict[str, tuple[list[Bar], int, int]]:
    df = yf.Ticker(f"{symbol}.NS").history(period="60d", interval="5m", auto_adjust=False)
    if df is None or len(df) == 0:
        return {}
    df = df.dropna()
    df.index = df.index.tz_convert(IST)
    rows: dict[str, list[tuple[dtime, Bar]]] = defaultdict(list)
    for ts, r in df.iterrows():
        day = ts.date().isoformat()
        bar = Bar(
            float(r["Open"]),
            float(r["High"]),
            float(r["Low"]),
            float(r["Close"]),
            float(r["Volume"]),
            session=day,
        )
        rows[day].append((ts.time(), bar))
    days = sorted(rows)
    out: dict[str, tuple[list[Bar], int, int]] = {}
    for n, day in enumerate(days):
        today = rows[day]
        warm = [b for _, b in rows[days[n - 1]][-WARMUP:]] if n > 0 else []
        bars = warm + [b for _, b in today]
        first = len(warm)
        allowed = [first + i for i, (t, _) in enumerate(today) if t <= ENTRY_CUTOFF]
        out[day] = (bars, allowed[-1] if allowed else -1, first)
    return out
