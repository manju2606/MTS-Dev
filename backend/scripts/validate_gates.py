"""Validate the BTST and swing gates on 2 years of daily history, against a no-gate control.

Research only: no orders, no database writes. Run from the backend folder with PYTHONPATH set.
The gate sees only past bars. Selection uses the first two thirds of the dates; the rest is
out of sample.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import date

import yfinance as yf

from app.domain.services.intelligence import validate as V
from app.domain.services.intraday import backtest as B

SYMBOLS = [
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
    "ASIANPAINT",
    "ULTRACEMCO",
    "NESTLEIND",
    "POWERGRID",
    "NTPC",
    "ONGC",
    "COALINDIA",
    "BAJFINANCE",
    "TECHM",
    "CIPLA",
    "DIVISLAB",
    "EICHERMOT",
    "HINDUNILVR",
    "M&M",
    "TATASTEEL",
]
PAUSE = 2.0
Row = tuple[date, str, float]


def _history(ticker: str):
    return yf.Ticker(ticker).history(period="2y", interval="1d", auto_adjust=False).dropna()


def _stats(rs: list[float]) -> dict:
    n = len(rs)
    wins = sum(1 for r in rs if r > 0)
    lo, hi = B.wilson_interval(wins, n)
    e_lo, e_hi = B.expectancy_interval(rs)
    return {
        "trades": n,
        "hit_rate_pct": round(wins / n * 100, 1) if n else None,
        "hit_rate_ci95_pct": [round(lo * 100, 1), round(hi * 100, 1)],
        "expectancy_r": round(sum(rs) / n, 3) if n else None,
        "expectancy_ci95_r": [e_lo, e_hi],
        "enough_sample": n >= 30,
    }


def main() -> None:
    index_df = _history("^NSEI")
    index_by_day = {
        d.date(): float(c) for d, c in zip(index_df.index, index_df["Close"], strict=True)
    }

    results: dict[str, list[Row]] = {
        "btst": [],
        "swing": [],
        "btst_control": [],
        "swing_control": [],
    }
    all_days: set[date] = set()
    for n, sym in enumerate(SYMBOLS):
        try:
            df = _history(f"{sym}.NS")
        except Exception as exc:
            print(f"skip {sym}: {exc}", file=sys.stderr)
            continue
        if len(df) < 260:
            continue
        s = V.DailySeries(
            [float(x) for x in df["Open"]],
            [float(x) for x in df["High"]],
            [float(x) for x in df["Low"]],
            [float(x) for x in df["Close"]],
            [float(x) for x in df["Volume"]],
        )
        days = [d.date() for d in df.index]
        idx = [index_by_day.get(d, float("nan")) for d in days]
        for t in range(210, len(days) - 17):
            if any(v != v for v in idx[: t + 1]):
                continue
            all_days.add(days[t])
            trades = {
                "btst": V.btst_trade(s, t),
                "btst_control": V.btst_trade(s, t, require_gate=False),
                "swing": V.swing_trade(s, t, idx),
                "swing_control": V.swing_trade(s, t, idx, require_gate=False),
            }
            for name, trade in trades.items():
                if trade is not None:
                    results[name].append((days[t], sym, trade.r_multiple))
        if n < len(SYMBOLS) - 1:
            time.sleep(PAUSE)

    ordered = sorted(all_days)
    split = ordered[int(len(ordered) * 2 / 3)] if ordered else None

    def block(rows: list[Row]) -> dict:
        sel = [r for d, _, r in rows if split is not None and d < split]
        oos = [r for d, _, r in rows if split is not None and d >= split]
        return {"selection": _stats(sel), "out_of_sample": _stats(oos)}

    report = {
        "period": [str(ordered[0]), str(ordered[-1])] if ordered else [],
        "out_of_sample_from": str(split),
        "gates": {"btst": block(results["btst"]), "swing": block(results["swing"])},
        "controls_same_rules_no_gate": {
            "btst": block(results["btst_control"]),
            "swing": block(results["swing_control"]),
        },
        "note": "Daily-bar replay of the gate rules. Not a forecast. Costs not included.",
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
