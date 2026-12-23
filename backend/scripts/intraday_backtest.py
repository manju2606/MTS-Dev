"""Replay the intraday engine on 60 days of 5-minute history and report hit rate by conviction.

Research only: no orders, no database writes. Run from the backend folder:
    python scripts/intraday_backtest.py RELIANCE HDFCBANK ...
Selection uses the first two thirds of the days; the report on the last third is out of sample.
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from datetime import time as dtime

import yfinance as yf

from app.domain.services.intraday import backtest as B
from app.domain.services.intraday import signals as S

IST = "Asia/Kolkata"
ENTRY_CUTOFF = dtime(15, 10)
PAUSE_SECONDS = 3.0
DEFAULT = [
    "RELIANCE",
    "HDFCBANK",
    "ICICIBANK",
    "INFY",
    "TCS",
    "SBIN",
    "ITC",
    "LT",
    "AXISBANK",
    "KOTAKBANK",
    "TITAN",
    "BHARTIARTL",
    "MARUTI",
    "ADANIENT",
    "WIPRO",
    "HCLTECH",
    "SUNPHARMA",
    "TATAMOTORS",
    "ASIANPAINT",
    "ULTRACEMCO",
    "NESTLEIND",
    "POWERGRID",
    "NTPC",
    "ONGC",
    "COALINDIA",
    "BAJFINANCE",
    "TECHM",
    "ETERNAL",
    "CIPLA",
]


def sessions_for(symbol: str) -> dict[str, tuple[list[S.Bar], int]]:
    """Per day: the session's bars and the index of the last bar that may start a trade."""
    df = yf.Ticker(f"{symbol}.NS").history(period="60d", interval="5m", auto_adjust=False)
    if df is None or len(df) == 0:
        return {}
    df = df.dropna()
    df.index = df.index.tz_convert(IST)
    bars_by_day: dict[str, list[tuple[dtime, S.Bar]]] = defaultdict(list)
    for ts, r in df.iterrows():
        bar = S.Bar(
            float(r["Open"]),
            float(r["High"]),
            float(r["Low"]),
            float(r["Close"]),
            float(r["Volume"]),
        )
        bars_by_day[ts.date().isoformat()].append((ts.time(), bar))
    out: dict[str, tuple[list[S.Bar], int]] = {}
    for day, rows in bars_by_day.items():
        bars = [bar for _, bar in rows]
        allowed = [i for i, (t, _) in enumerate(rows) if t <= ENTRY_CUTOFF]
        last_entry = allowed[-1] if allowed else -1
        out[day] = (bars, last_entry)
    return out


def main(symbols: list[str]) -> None:
    trades: list[B.SimTrade] = []
    days_seen: set[str] = set()
    for i, sym in enumerate(symbols):
        try:
            sessions = sessions_for(sym)
        except Exception as exc:
            print(f"skip {sym}: {exc}", file=sys.stderr)
            continue
        for day, (bars, last_entry) in sessions.items():
            days_seen.add(day)
            if last_entry < 0:
                continue
            trade = B.simulate_day(sym, day, bars, last_entry_index=last_entry)
            if trade is not None:
                trades.append(trade)
        if i < len(symbols) - 1:
            time.sleep(PAUSE_SECONDS)

    ordered_days = sorted(days_seen)
    split = int(len(ordered_days) * 2 / 3)
    train_days = set(ordered_days[:split])
    train = [t for t in trades if t.day in train_days]
    test = [t for t in trades if t.day not in train_days]
    report = {
        "symbols_requested": len(symbols),
        "days": len(ordered_days),
        "selection_period": [ordered_days[0], ordered_days[split - 1]] if split else [],
        "test_period": [ordered_days[split], ordered_days[-1]] if ordered_days else [],
        "selection": B.summarise(train),
        "out_of_sample": B.summarise(test),
        "losses_selection": B.loss_breakdown(train),
        "losses_out_of_sample": B.loss_breakdown(test),
        "note": "Replay on historical 5-minute bars. Not a forecast. Costs not included.",
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:] or DEFAULT)
