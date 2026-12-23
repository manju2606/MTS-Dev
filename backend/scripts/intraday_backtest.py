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


OPEN_RANGE_START = dtime(9, 45)


WARMUP_BARS = 30  # previous session's last bars, so indicators are ready from the open


SessionData = tuple[list[S.Bar], int, int, int, list[int]]

WINDOWS = [
    ("09:15-10:15", 9 * 60 + 15, 10 * 60 + 15),
    ("10:15-12:00", 10 * 60 + 15, 12 * 60),
    ("12:00-13:30", 12 * 60, 13 * 60 + 30),
    ("13:30-15:10", 13 * 60 + 30, 15 * 60 + 10),
]


def sessions_for(symbol: str) -> dict[str, SessionData]:
    """Per day: bars = previous session's tail (warm-up) + today's session, each labelled with its
    day. Also the index of the last bar that may start a trade (15:10), the first bar of 09:45,
    and where today's bars begin."""
    df = yf.Ticker(f"{symbol}.NS").history(period="60d", interval="5m", auto_adjust=False)
    if df is None or len(df) == 0:
        return {}
    df = df.dropna()
    df.index = df.index.tz_convert(IST)
    rows_by_day: dict[str, list[tuple[dtime, S.Bar]]] = defaultdict(list)
    for ts, r in df.iterrows():
        day = ts.date().isoformat()
        bar = S.Bar(
            float(r["Open"]),
            float(r["High"]),
            float(r["Low"]),
            float(r["Close"]),
            float(r["Volume"]),
            session=day,
        )
        rows_by_day[day].append((ts.time(), bar))
    days = sorted(rows_by_day)
    out: dict[str, SessionData] = {}
    for n, day in enumerate(days):
        rows = rows_by_day[day]
        warm = [bar for _, bar in rows_by_day[days[n - 1]][-WARMUP_BARS:]] if n > 0 else []
        first_index = len(warm)
        bars = warm + [bar for _, bar in rows]
        allowed = [first_index + i for i, (t, _) in enumerate(rows) if t <= ENTRY_CUTOFF]
        last_entry = allowed[-1] if allowed else -1
        open_start = next(
            (first_index + i for i, (t, _) in enumerate(rows) if t >= OPEN_RANGE_START),
            len(bars),
        )
        warm_times = [t for t, _ in rows_by_day[days[n - 1]][-WARMUP_BARS:]] if n > 0 else []
        minutes = [t.hour * 60 + t.minute for t in warm_times + [t for t, _ in rows]]
        out[day] = (bars, last_entry, open_start, first_index, minutes)
    return out


def replay(sessions: dict[str, dict[str, SessionData]], variant: str) -> list[B.SimTrade]:
    trades: list[B.SimTrade] = []
    for sym, days in sessions.items():
        for day, (bars, last_entry, open_start, first_index, minutes) in days.items():
            if last_entry < 0:
                continue
            start = open_start if variant == "opening_after_0945" else 0
            trade = B.simulate_day(
                sym,
                day,
                bars,
                last_entry_index=last_entry,
                opening_range_start_index=start,
                first_index=first_index,
                minutes=minutes,
            )
            if trade is not None:
                trades.append(trade)
    return trades


def report_for(trades: list[B.SimTrade], train_days: set[str], test_days: set[str]) -> dict:
    train = [t for t in trades if t.day in train_days]
    test = [t for t in trades if t.day in test_days]
    return {
        "selection": B.summarise(train),
        "out_of_sample": B.summarise(test),
        "losses_out_of_sample": B.loss_breakdown(test),
    }


def window_report(trades: list[B.SimTrade], test_days: set[str]) -> dict:
    """Out-of-sample results by time of entry (IST). Each window is summarised on its own."""
    test = [t for t in trades if t.day in test_days]
    out: dict[str, dict] = {}
    for label, start, end in WINDOWS:
        group = [t for t in test if start <= t.entry_minute < end]
        out[label] = B.summarise(group)
    return out


def main(symbols: list[str]) -> None:
    sessions: dict[str, dict[str, SessionData]] = {}
    for i, sym in enumerate(symbols):
        try:
            data = sessions_for(sym)
        except Exception as exc:
            print(f"skip {sym}: {exc}", file=sys.stderr)
            continue
        if data:
            sessions[sym] = data
        if i < len(symbols) - 1:
            time.sleep(PAUSE_SECONDS)

    days = sorted({day for data in sessions.values() for day in data})
    split = int(len(days) * 2 / 3)
    train_days, test_days = set(days[:split]), set(days[split:])
    report = {
        "symbols_fetched": len(sessions),
        "days": len(days),
        "selection_period": [days[0], days[split - 1]] if split else [],
        "test_period": [days[split], days[-1]] if days else [],
        "baseline": report_for(replay(sessions, "all_day"), train_days, test_days),
        "opening_after_0945": report_for(
            replay(sessions, "opening_after_0945"), train_days, test_days
        ),
        "session_windows_out_of_sample": window_report(replay(sessions, "all_day"), test_days),
        "note": "Replay on historical 5-minute bars. Not a forecast. Costs not included.",
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:] or DEFAULT)
