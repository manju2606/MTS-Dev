"""Early-opportunity sweep over the agentic universe: bullish and bearish setups, ranked.

Each stock gets the daily early-opportunity analysis (direction and score). One sweep fetches the
Nifty series once and daily bars per stock, so it runs hourly at :50 on a quiet slot and is capped.
The full bullish and bearish lists are stored, so the tab can show what each pick rests on.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper import early
from app.infra.db.agentic_paper_models import AgentActivityLogORM
from app.services import agentic_mtf_service as mtf
from app.services import agentic_paper_scanner as scanner
from app.services import agentic_paper_service as svc

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
ACTION = "EARLY_SWEEP"
CONCURRENCY = 3
PER_STOCK_TIMEOUT_SECONDS = 30.0
SWEEP_BUDGET_SECONDS = 200.0
LIST_SIZE = 10


def _nifty_sync() -> list[float]:
    import yfinance as yf

    df = yf.Ticker("^NSEI").history(period="2y", interval="1d", auto_adjust=False)
    return [float(v) for v in df["Close"]]


def _stock_sync(symbol: str) -> tuple[Any, Any]:
    import yfinance as yf

    df = yf.Ticker(f"{symbol}.NS").history(period="2y", interval="1d", auto_adjust=False)
    return mtf._to_bars(df), df


async def _score(symbol: str, nifty: list[float], sem: asyncio.Semaphore) -> dict[str, Any] | None:
    async with sem:
        try:
            bars, _ = await asyncio.wait_for(
                asyncio.to_thread(_stock_sync, symbol), PER_STOCK_TIMEOUT_SECONDS
            )
        except Exception as exc:
            log.warning("early_sweep.symbol_failed", symbol=symbol, error=type(exc).__name__)
            return None
    b = early.Bars(bars.highs, bars.lows, bars.closes, bars.volumes)
    res = early.analyse(b, nifty)
    if res.get("status") != "ok":
        return None
    return {
        "symbol": symbol,
        "direction": res.get("direction"),
        "score": res.get("score"),
        "signals": res.get("signals"),
        "evidence": res.get("evidence"),
        "entry_confirmation": res.get("entry_confirmation"),
        "invalidation": res.get("invalidation"),
    }


async def sweep() -> dict[str, Any]:
    started = time.monotonic()
    universe = await scanner.default_universe(50)
    nifty = await asyncio.to_thread(_nifty_sync)
    sem = asyncio.Semaphore(CONCURRENCY)
    tasks = [asyncio.create_task(_score(sym, nifty, sem)) for sym in universe]
    done, pending = await asyncio.wait(tasks, timeout=SWEEP_BUDGET_SECONDS)
    for t in pending:
        t.cancel()
    rows: list[dict[str, Any]] = []
    for t in done:
        row = t.result()
        if row is not None:
            rows.append(row)

    def ranked(direction: str) -> list[dict[str, Any]]:
        picks = [r for r in rows if r["direction"] == direction]
        picks.sort(key=lambda r: float(r["score"] or 0), reverse=True)
        return picks

    bullish = ranked("bullish")
    bearish = ranked("bearish")
    return {
        "as_of": datetime.now(IST).isoformat(timespec="minutes"),
        "universe": len(universe),
        "scored": len(rows),
        "not_finished": len(pending),
        "seconds": round(time.monotonic() - started, 1),
        "bullish_count": len(bullish),
        "bearish_count": len(bearish),
        "bullish": bullish[:LIST_SIZE],
        "bearish": bearish[:LIST_SIZE],
        "source": "yfinance daily bars; observed data, not a forecast",
    }


async def record(db: AsyncSession) -> dict[str, Any]:
    result = await sweep()
    await svc.log_activity(db, "early", ACTION, None, result)
    return result


async def latest(db: AsyncSession) -> dict[str, Any] | None:
    row = (
        await db.execute(
            select(AgentActivityLogORM)
            .where(AgentActivityLogORM.action == ACTION)
            .order_by(AgentActivityLogORM.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return dict(row.detail or {}) if row else None
