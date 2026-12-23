"""Market breadth and sector rotation.

Market-wide figures (advances, declines, 52-week highs and lows, benchmark move) come from NSE's
live market summary. Stock-level figures (moving averages, volume breadth, sector rotation) come
from stocks with stored daily history; the response says how many. Nothing is estimated.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import distinct, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.intelligence import breadth as B
from app.infra.db.agentic_paper_models import MarketDailyOHLCVORM
from app.infra.nse_mcp.client import cmmkt_client
from app.infra.scanner.universe import SYMBOL_SECTOR
from app.services import agentic_model_service as ms
from app.services import agentic_scoring_gates as gates

IST = ZoneInfo("Asia/Kolkata")
SOURCE_TIMEOUT_SECONDS = 15.0
HISTORY_BARS = 260  # enough for the 200-day average and a 252-day high and low
INDEX_TIMEOUT_SECONDS = 20.0  # Yahoo index history can stall; breadth must not wait on it


async def _index_closes() -> list[float]:
    try:
        return await asyncio.wait_for(gates.nifty_closes(), timeout=INDEX_TIMEOUT_SECONDS)
    except Exception:
        return []


async def _market_wide() -> dict[str, Any] | None:
    try:
        raw = await asyncio.wait_for(
            cmmkt_client.call_tool("cm_get_market_wrap", {}), timeout=SOURCE_TIMEOUT_SECONDS
        )
    except Exception:
        return None
    if not raw:
        return None
    stocks = raw.get("stocks") or {}
    high_low = raw.get("fiftyTwoWeek") or {}
    bench = raw.get("benchmark") or {}
    adv, dec = stocks.get("advanced"), stocks.get("declined")
    return {
        "as_of": raw.get("nseTimestamp"),
        "advancing": adv,
        "declining": dec,
        "unchanged": stocks.get("unchanged"),
        "ad_ratio": round(adv / dec, 3) if adv is not None and dec else None,
        "new_52w_highs": high_low.get("newHighs"),
        "new_52w_lows": high_low.get("newLows"),
        "benchmark_name": bench.get("name"),
        "benchmark_pct": float(bench["percChange"])
        if bench.get("percChange") is not None
        else None,
    }


async def snapshot(db: AsyncSession) -> dict[str, Any]:
    symbols = (await db.execute(select(distinct(MarketDailyOHLCVORM.symbol)))).scalars().all()
    series: list[B.StockSeries] = []
    for sym in sorted(symbols):
        hist = await ms.load_history(db, sym)
        if hist.empty:
            continue
        tail = hist.tail(HISTORY_BARS)
        series.append(
            B.StockSeries(
                symbol=sym,
                sector=SYMBOL_SECTOR.get(sym),
                closes=[float(x) for x in tail["close"]],
                highs=[float(x) for x in tail["high"]],
                lows=[float(x) for x in tail["low"]],
                volumes=[float(x) for x in tail["volume"]],
            )
        )
    index_closes, market = await asyncio.gather(_index_closes(), _market_wide())
    index_pct = (
        market["benchmark_pct"] if market and market.get("benchmark_pct") is not None else None
    )
    if index_pct is None and len(index_closes) >= 2:
        index_pct = (index_closes[-1] / index_closes[-2] - 1) * 100
    market_adv = market["advancing"] if market and market.get("advancing") is not None else 0
    market_dec = market["declining"] if market and market.get("declining") is not None else 0
    return {
        "as_of": datetime.now(IST).isoformat(timespec="minutes"),
        "market_wide": market,
        "divergence": B.divergence(index_pct, market_adv, market_dec),
        "universe": {
            "stocks_with_history": len(series),
            "stocks_with_sector": sum(1 for s in series if s.sector),
            "note": "Moving averages, volume and sectors use these stocks only.",
        },
        "universe_breadth": B.breadth(series),
        "volume_breadth": B.volume_breadth(series),
        "sectors": B.sector_rotation(series, index_closes),
        "sources": {
            "market_wide": market is not None,
            "index_history": len(index_closes) >= 22,
            "stock_history": len(series) > 0,
        },
    }
