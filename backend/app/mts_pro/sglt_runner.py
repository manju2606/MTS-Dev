"""Builds the SGLT snapshot (current levels and five-year backtest) from daily bars, once a day.

The snapshot is kept in memory, like the MTS PRO watchlist. It is rebuilt after each close, so a
restart shows "not built yet" until the next run. Paper only: nothing here places an order.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import structlog

from app.mts_pro import sglt

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
_snapshot: dict[str, Any] = {"status": "not built yet", "note": "Built daily after the close."}


def build(series: dict[str, list[list[Any]]], index_closes: dict[str, float]) -> dict[str, Any]:
    """Pure: scan the latest bars and backtest the full history for every stock given."""
    index_ok = sglt.index_trend_ok(index_closes)
    latest_index_date = max(index_ok) if index_ok else None
    index_today = bool(index_ok.get(latest_index_date, False)) if latest_index_date else False

    scans: list[dict[str, Any]] = []
    per_stock: list[dict[str, Any]] = []
    all_trades: list[dict[str, Any]] = []
    for symbol in sorted(series):
        rows = series[symbol]
        if not rows:
            continue
        scan = sglt.scan_one(symbol, rows, index_today)
        if scan is not None:
            scans.append(scan)
        trades = sglt.simulate(rows, index_ok)
        for t in trades:
            t["symbol"] = symbol
        all_trades.extend(trades)
        per_stock.append({"symbol": symbol, **sglt.summarise(trades)})

    all_trades.sort(key=lambda t: t["entry_date"], reverse=True)
    scans.sort(key=lambda s: s["distance_to_level1_pct"])
    return {
        "status": "ready",
        "built_at": datetime.now(IST).isoformat(timespec="minutes"),
        "index_as_of": latest_index_date,
        "index_above_50d": index_today,
        "assumptions": {
            "reference": "previous close",
            "level1_pct": sglt.L1_PCT * 100,
            "level2_pct": sglt.L2_PCT * 100,
            "rsi_max": sglt.RSI_MAX,
            "min_score": sglt.MIN_SCORE,
            "time_stop_days": sglt.TIME_STOP_DAYS,
            "final_target_pct": sglt.FINAL_TARGET_PCT * 100,
            "cost_pct": sglt.COST_PCT,
            "scoring": "rule score (gates), not a machine-learned or AI model",
        },
        "scan": scans,
        "backtest": {
            "summary": sglt.summarise(all_trades),
            "by_stock": per_stock,
            "trades": all_trades[:200],
        },
        "source": "yfinance daily bars; observed data, not a forecast",
    }


def current() -> dict[str, Any]:
    return _snapshot


async def run_daily() -> None:
    """Fetch five years of daily bars (slow, so off the event loop) and rebuild the snapshot."""
    global _snapshot
    from app.mts_pro import daily_data

    started = time.monotonic()
    try:
        series, index_closes = await asyncio.to_thread(daily_data.fetch_daily)
        _snapshot = build(series, index_closes)
        log.info(
            "mts_pro.sglt.built",
            stocks=len(series),
            trades=_snapshot["backtest"]["summary"]["trades"],
            seconds=round(time.monotonic() - started, 1),
        )
    except Exception as exc:
        log.error("mts_pro.sglt.failed", error=type(exc).__name__)
