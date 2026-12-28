"""Latest MTS PRO market snapshot, kept in memory and refreshed by every cycle.

It holds, per stock: the last price, the change from the previous session close, VWAP, RSI, the
trend (EMA 9 against EMA 21), recent bars for a chart, and which agents see a signal. Display only.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.domain.services.mts_pro.indicators import Bar, ema, latest_session, rsi, vwap_series
from app.domain.services.mts_pro.strategies import AGENTS

CHART_BARS = 78  # about one full session of five-minute bars
_latest: dict[str, Any] = {"as_of": None, "watchlist": []}


def build(bars_by_symbol: dict[str, list[Bar]], as_of: datetime) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for symbol in sorted(bars_by_symbol):
        bars = bars_by_symbol[symbol]
        session = latest_session(bars)
        if not session:
            continue
        prior = [b for b in bars if b.session != session[0].session]
        prev_close = prior[-1].close if prior else None
        closes = [b.close for b in session]
        e9, e21 = ema(closes, 9), ema(closes, 21)
        trend = "FLAT"
        if e9 and e21:
            trend = "UP" if e9[-1] > e21[-1] else "DOWN" if e9[-1] < e21[-1] else "FLAT"
        vw = vwap_series(session)
        last = session[-1].close
        change = round((last - prev_close) / prev_close * 100, 2) if prev_close else None
        signals = [key for key, fn in AGENTS.items() if fn(bars) is not None]
        r = rsi(closes)
        rows.append(
            {
                "symbol": symbol,
                "last": round(last, 2),
                "change_pct": change,
                "vwap": round(vw[-1], 2),
                "rsi": round(r, 1) if r is not None else None,
                "trend": trend,
                "signals": signals,
                "bars": [round(c, 2) for c in closes[-CHART_BARS:]],
                "vwap_line": [round(v, 2) for v in vw[-CHART_BARS:]],
            }
        )
    _latest.update(as_of=as_of.isoformat(timespec="minutes"), watchlist=rows)
    return _latest


def latest() -> dict[str, Any]:
    return _latest
