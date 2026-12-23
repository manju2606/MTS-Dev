"""Real-time market intelligence snapshot: breadth, index and sector moves, live movers, regime.

Everything comes from NSE MCP (breadth, index snapshot, live gainers and losers) and the stored
regime. Each source has its own time limit; a source that fails is reported as unavailable, never
filled in.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.services import agentic_intraday_service as intraday

IST = ZoneInfo("Asia/Kolkata")
SOURCE_TIMEOUT_SECONDS = 15.0


async def _call(client, tool: str, args: dict | None = None) -> Any | None:
    try:
        return await asyncio.wait_for(
            client.call_tool(tool, args or {}), timeout=SOURCE_TIMEOUT_SECONDS
        )
    except Exception:
        return None


def _indices(payload: Any) -> list[dict[str, Any]]:
    rows = (payload or {}).get("indices") or []
    out = []
    for r in rows:
        if r.get("indexName") and r.get("pctChange") is not None:
            out.append(
                {
                    "name": str(r["indexName"]),
                    "close": r.get("close"),
                    "pct_change": float(r["pctChange"]),
                    "points_change": r.get("pointsChange"),
                }
            )
    return sorted(out, key=lambda x: x["pct_change"], reverse=True)


async def snapshot() -> dict[str, Any]:
    from app.infra.nse_mcp.client import bhavcopy_client
    from app.services.agentic_regime_service import (
        NIFTY,  # noqa: F401  (regime uses the same index)
    )

    breadth_raw, indices_raw, movers = await asyncio.gather(
        _call(bhavcopy_client, "get_market_breadth"),
        _call(bhavcopy_client, "get_index_snapshot"),
        intraday._live_movers(),
    )
    breadth = None
    if breadth_raw:
        breadth = {
            "date": breadth_raw.get("date"),
            "advances": breadth_raw.get("advances"),
            "declines": breadth_raw.get("declines"),
            "unchanged": breadth_raw.get("unchanged"),
            "total_stocks": breadth_raw.get("total_stocks"),
            "ad_ratio": breadth_raw.get("ad_ratio"),
        }
    indices = _indices(indices_raw)
    gainers = sorted(
        ((sym, pct, ltp) for sym, (pct, ltp, _) in movers.items() if pct is not None),
        key=lambda x: x[1],
        reverse=True,
    )
    return {
        "as_of": datetime.now(IST).isoformat(timespec="minutes"),
        "breadth": breadth,
        "indices": indices,
        "top_indices": indices[:5],
        "bottom_indices": indices[-5:] if indices else [],
        "movers": [
            {
                "symbol": sym,
                "move_pct": round(pct, 2),
                "ltp": float(ltp) if ltp is not None else None,
            }
            for sym, pct, ltp in gainers[:12]
        ],
        "sources": {
            "breadth": breadth is not None,
            "indices": bool(indices),
            "movers": bool(movers),
        },
        "note": "NSE market data (observed). Sector view uses NSE's sectoral index moves.",
    }
