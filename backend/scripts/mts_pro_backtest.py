"""MTS PRO replay of the six agents on five-minute Yahoo history. Self-contained: it does not import
any other platform module.

Run from the backend folder with PYTHONPATH set to it. Output is JSON on stdout.
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from datetime import time as dtime
from typing import Any
from zoneinfo import ZoneInfo

import yfinance as yf

from app.domain.services.mts_pro import backtest as BT
from app.domain.services.mts_pro.indicators import Bar
from app.domain.services.mts_pro.strategies import AGENTS

IST = ZoneInfo("Asia/Kolkata")
SYMBOLS = [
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
WARMUP = 30
ENTRY_CUTOFF = dtime(15, 10)
PAUSE_SECONDS = 3.0


def load_days(symbol: str) -> dict[str, tuple[list[Bar], int, int]]:
    """Per day: bars (previous session tail as warm-up, then today), last entry and first index."""
    df = yf.Ticker(f"{symbol}.NS").history(period="60d", interval="5m", auto_adjust=False)
    if df is None or len(df) == 0:
        return {}
    df = df.dropna()
    df.index = df.index.tz_convert(IST)
    rows: dict[str, list[tuple[dtime, Bar]]] = defaultdict(list)
    for ts, r in df.iterrows():
        day = ts.date().isoformat()
        rows[day].append(
            (
                ts.time(),
                Bar(
                    float(r["Open"]),
                    float(r["High"]),
                    float(r["Low"]),
                    float(r["Close"]),
                    float(r["Volume"]),
                    session=day,
                ),
            )
        )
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


def main() -> None:
    sessions = {}
    for i, sym in enumerate(SYMBOLS):
        try:
            data = load_days(sym)
        except Exception as exc:
            print(f"skip {sym}: {exc}", file=sys.stderr)
            continue
        if data:
            sessions[sym] = data
        if i < len(SYMBOLS) - 1:
            time.sleep(PAUSE_SECONDS)
    days = sorted({d for data in sessions.values() for d in data})
    split = int(len(days) * 2 / 3)
    selection, test = set(days[:split]), set(days[split:])
    trades: dict[str, list] = defaultdict(list)
    for agent in AGENTS:
        for sym, data in sessions.items():
            for day, (bars, last_entry, first) in data.items():
                if last_entry < 0:
                    continue
                t = BT.replay_day(agent, sym, day, bars, first, last_entry)
                if t is not None:
                    trades[agent].append(t)
    report = {
        "symbols": len(sessions),
        "days": len(days),
        "selection_period": [days[0], days[split - 1]] if split else [],
        "out_of_sample_period": [days[split], days[-1]] if days else [],
        "cost_pct_round_trip": BT.COST_PCT,
        "agents": {},
    }
    agents: dict[str, Any] = {}
    report["agents"] = agents
    for agent, ts in trades.items():
        agents[agent] = {
            "selection": BT.summarise([t for t in ts if t.day in selection]),
            "out_of_sample": BT.summarise([t for t in ts if t.day in test]),
        }
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
