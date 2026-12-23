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


INDEX_GROUPS = ("sectoral", "broad", "thematic")


def _indices(payload: Any) -> list[dict[str, Any]]:
    """Live index moves from the groups that matter for sectors and benchmarks."""
    groups = (payload or {}).get("indices") or {}
    out = []
    for group in INDEX_GROUPS:
        for r in groups.get(group) or []:
            if r.get("indexName") and r.get("percChange") is not None:
                out.append(
                    {
                        "name": str(r["indexName"]),
                        "close": r.get("last"),
                        "pct_change": float(r["percChange"]),
                        "points_change": r.get("change"),
                    }
                )
    return sorted(out, key=lambda x: x["pct_change"], reverse=True)


def _breadth(wrap: Any) -> dict[str, Any] | None:
    """Advancing and declining stocks from the live market summary."""
    stocks = (wrap or {}).get("stocks") or {}
    adv, dec = stocks.get("advanced"), stocks.get("declined")
    if adv is None or dec is None:
        return None
    return {
        "date": str((wrap or {}).get("date") or ""),
        "advances": int(adv),
        "declines": int(dec),
        "unchanged": int(stocks.get("unchanged") or 0),
        "total_stocks": int(stocks.get("count") or 0),
        "ad_ratio": round(int(adv) / int(dec), 3) if int(dec) else None,
    }


async def snapshot() -> dict[str, Any]:
    from app.infra.nse_mcp.client import cmmkt_client

    wrap_raw, indices_raw, movers = await asyncio.gather(
        _call(cmmkt_client, "cm_get_market_wrap"),
        _call(cmmkt_client, "cm_get_live_indices"),
        intraday._live_movers(),
    )
    breadth = _breadth(wrap_raw)
    indices = _indices(indices_raw)
    vix = (wrap_raw or {}).get("vix") or {}
    gainers = sorted(
        ((sym, pct, ltp) for sym, (pct, ltp, _) in movers.items() if pct is not None),
        key=lambda x: x[1],
        reverse=True,
    )
    return {
        "as_of": datetime.now(IST).isoformat(timespec="minutes"),
        "breadth": breadth,
        "vix": {"last": vix.get("last"), "pct_change": vix.get("percChange")} if vix else None,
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
        "note": "NSE live market data (observed). Sector view uses NSE's sectoral index moves.",
    }
