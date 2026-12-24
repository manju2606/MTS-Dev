"""Multi-timeframe sweep over the agentic universe: score every stock, keep the top three.

One sweep calls Yahoo for each stock on four timeframes, so it runs on a quiet slot in the hour
(see the scheduler) and is capped in time. The full ranking is stored with the top three, so the
tab can show the evidence behind each pick, not only the names.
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

from app.infra.db.agentic_paper_models import AgentActivityLogORM
from app.services import agentic_mtf_service as mtf
from app.services import agentic_paper_scanner as scanner
from app.services import agentic_paper_service as svc

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
ACTION = "MTF_SWEEP"
CONCURRENCY = 3
PER_STOCK_TIMEOUT_SECONDS = 45.0
SWEEP_BUDGET_SECONDS = 240.0  # stays under the scheduler's job cap
TOP_N = 3
RANKING_SIZE = 50


async def _score(symbol: str, sem: asyncio.Semaphore) -> dict[str, Any] | None:
    async with sem:
        try:
            res = await asyncio.wait_for(mtf.analyse_symbol(symbol), PER_STOCK_TIMEOUT_SECONDS)
        except Exception as exc:
            log.warning("mtf_sweep.symbol_failed", symbol=symbol, error=type(exc).__name__)
            return None
    return {
        "symbol": symbol,
        "alignment_score": res.get("alignment_score"),
        "label": res.get("label"),
        "incomplete": res.get("incomplete"),
        "excluded_timeframes": res.get("excluded_timeframes") or [],
        "timeframes": {
            tf: {
                "trend": info.get("trend"),
                "score": info.get("score"),
                "breakout": info.get("breakout"),
                "relative_volume": info.get("relative_volume"),
            }
            for tf, info in (res.get("timeframes") or {}).items()
            if isinstance(info, dict)
        },
    }


async def sweep() -> dict[str, Any]:
    """Score the universe once and return the ranking with the top picks."""
    started = time.monotonic()
    universe = await scanner.default_universe(50)
    sem = asyncio.Semaphore(CONCURRENCY)
    tasks = [asyncio.create_task(_score(sym, sem)) for sym in universe]
    done, pending = await asyncio.wait(tasks, timeout=SWEEP_BUDGET_SECONDS)
    for t in pending:
        t.cancel()
    rows: list[dict[str, Any]] = []
    for t in done:
        row = t.result()
        if row is not None:
            rows.append(row)
    scored = [r for r in rows if r["alignment_score"] is not None]
    scored.sort(key=lambda r: float(r["alignment_score"]), reverse=True)
    top = scored[:TOP_N]
    return {
        "as_of": datetime.now(IST).isoformat(timespec="minutes"),
        "universe": len(universe),
        "scored": len(scored),
        "not_finished": len(pending),
        "seconds": round(time.monotonic() - started, 1),
        "top": top,
        "ranking": scored[:RANKING_SIZE],
        "source": "yfinance closed candles, 1W/1D/1H/15m/5m; observed data, not a forecast",
    }


async def record(db: AsyncSession) -> dict[str, Any]:
    result = await sweep()
    await svc.log_activity(db, "mtf", ACTION, None, result)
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
