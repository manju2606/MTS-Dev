"""Corporate events and catalysts for the stocks with stored daily history.

Scheduled events (dividends, bonus issues, splits, demergers) come from NSE's corporate-action data
for each stock. News has no connected feed, so it is reported as unavailable, not estimated.
Results are cached for a few hours so the page does not query NSE on every load.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.intelligence import catalysts as C
from app.infra.db.agentic_paper_models import MarketDailyOHLCVORM
from app.infra.nse_mcp.client import bhavcopy_client

IST = ZoneInfo("Asia/Kolkata")
CACHE_SECONDS = 6 * 3600
PER_CALL_TIMEOUT = 15.0
BUDGET_SECONDS = 90.0
CONCURRENCY = 4
_cache: dict[str, Any] = {"at": 0.0, "actions": {}, "failed": []}


async def _actions_for(symbol: str, sem: asyncio.Semaphore) -> list[dict] | None:
    async with sem:
        try:
            raw = await asyncio.wait_for(
                bhavcopy_client.call_tool("get_corporate_actions", {"symbol": symbol}),
                timeout=PER_CALL_TIMEOUT,
            )
        except Exception:
            return None
    if not isinstance(raw, dict):
        return None
    return list(raw.get("actions") or [])


async def _fetch_all(symbols: list[str]) -> tuple[dict[str, list[dict]], list[str]]:
    sem = asyncio.Semaphore(CONCURRENCY)
    try:
        results = await asyncio.wait_for(
            asyncio.gather(*(_actions_for(s, sem) for s in symbols)), timeout=BUDGET_SECONDS
        )
    except Exception:
        return {}, symbols
    actions: dict[str, list[dict]] = {}
    failed: list[str] = []
    for sym, rows in zip(symbols, results, strict=True):
        if rows is None:
            failed.append(sym)
        else:
            actions[sym] = rows
    return actions, failed


async def snapshot(db: AsyncSession) -> dict[str, Any]:
    now = datetime.now(IST)
    if time.monotonic() - _cache["at"] > CACHE_SECONDS or not _cache["actions"]:
        symbols = sorted(
            (await db.execute(select(MarketDailyOHLCVORM.symbol).distinct())).scalars().all()
        )
        actions, failed = await _fetch_all(list(symbols))
        if actions:
            _cache.update(at=time.monotonic(), actions=actions, failed=failed)
    actions = _cache["actions"]
    events = C.scheduled_events(actions, now.date())
    return {
        "as_of": now.isoformat(timespec="minutes"),
        "scheduled": events,
        "scheduled_counts": {
            "upcoming": sum(1 for e in events if e["timing"] == "UPCOMING"),
            "recent": sum(1 for e in events if e["timing"] == "RECENT"),
        },
        "stocks_checked": len(actions),
        "stocks_unavailable": _cache["failed"],
        "news": C.catalyst_view(None, "", now),
        "note": "Ex-dates are not trade signals. News has no connected feed.",
    }
