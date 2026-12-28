"""Five years of daily bars for the MTS PRO universe, and Nifty, for the daily dashboard."""

from __future__ import annotations

import time
from typing import Any

import yfinance as yf

from app.mts_pro import market

PAUSE_SECONDS = 3.0


def fetch_daily() -> tuple[dict[str, list[list[Any]]], dict[str, float]]:
    series: dict[str, list[list[Any]]] = {}
    for sym in market.UNIVERSE:
        try:
            df = yf.Ticker(f"{sym}.NS").history(period="5y", interval="1d", auto_adjust=False)
        except Exception:
            df = None
        if df is not None and len(df):
            series[sym] = [
                [
                    str(i.date()),
                    float(r["Open"]),
                    float(r["High"]),
                    float(r["Low"]),
                    float(r["Close"]),
                    float(r["Volume"]),
                ]
                for i, r in df.iterrows()
            ]
        time.sleep(PAUSE_SECONDS)
    idx_df = yf.Ticker("^NSEI").history(period="5y", interval="1d", auto_adjust=False)
    index = {str(i.date()): float(r["Close"]) for i, r in idx_df.iterrows()}
    return series, index
