"""Market opening and closing intelligence from NSE's open-bell and closing-bell data.

Opening: the Nifty gap against the previous close, the opening breadth, and the strongest and
weakest indices at the open. Closing: where the Nifty closed in its day range, the closing breadth,
the sector leaders and laggards, and VIX. Each figure states whether NSE marked it final.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.domain.services.intelligence import session as SE
from app.infra.nse_mcp.client import cmmkt_client

IST = ZoneInfo("Asia/Kolkata")
SOURCE_TIMEOUT_SECONDS = 20.0


async def _bell(tool: str) -> dict[str, Any] | None:
    try:
        raw = await asyncio.wait_for(
            cmmkt_client.call_tool(tool, {}), timeout=SOURCE_TIMEOUT_SECONDS
        )
    except Exception:
        return None
    return raw if isinstance(raw, dict) else None


def _f(v: Any) -> float | None:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def opening(bell: dict[str, Any] | None) -> dict[str, Any]:
    if not bell:
        return {"status": "unavailable"}
    bench = bell.get("benchmark") or {}
    prev, op = _f(bench.get("previousClose")), _f(bench.get("open"))
    gap = SE.opening_gap(prev, op) if prev and op else {"status": "unavailable"}
    b = bell.get("breadth") or {}
    indices = [
        {
            "name": i.get("name"),
            "pct_change": _f(i.get("percChange")),
            "ahead_of_nifty": i.get("aheadOfNifty50"),
        }
        for i in (bell.get("indices") or [])
        if _f(i.get("percChange")) is not None
    ]
    indices.sort(key=lambda r: r["pct_change"] or 0, reverse=True)
    usd = bell.get("usdInrFutures") or {}
    return {
        "status": "ok",
        "as_of": bell.get("nseTimestamp"),
        "live": bool(bell.get("live")),
        "benchmark": bench.get("name"),
        "open": op,
        "previous_close": prev,
        "gap": gap,
        "breadth": SE.breadth_share(int(b.get("advanced") or 0), int(b.get("declined") or 0)),
        "top_indices": indices[:5],
        "bottom_indices": indices[-5:][::-1] if indices else [],
        "usd_inr_futures": _f(usd.get("last")),
    }


def closing(bell: dict[str, Any] | None) -> dict[str, Any]:
    if not bell:
        return {"status": "unavailable"}
    hook = bell.get("hook") or {}
    high, low, last = _f(hook.get("high")), _f(hook.get("low")), _f(hook.get("last"))
    loc = SE.close_location(high, low, last) if high and low and last else {"status": "unavailable"}
    b = bell.get("breadth") or {}
    sectors = bell.get("sectors") or {}
    vix = bell.get("vix") or {}
    return {
        "status": "ok",
        "as_of": bell.get("nseTimestamp"),
        "final": bool(bell.get("final")),
        "benchmark_close": last,
        "day_open": _f(hook.get("open")),
        "day_high": high,
        "day_low": low,
        "change_pct": _f(hook.get("percChange")),
        "close_location": loc,
        "breadth": SE.breadth_share(int(b.get("advanced") or 0), int(b.get("declined") or 0)),
        "sectors_rose": sectors.get("rose"),
        "sectors_fell": sectors.get("fell"),
        "hero": sectors.get("hero"),
        "villain": sectors.get("villain"),
        "vix": _f(vix.get("last")),
        "vix_change_pct": _f(vix.get("percChange")),
    }


async def snapshot() -> dict[str, Any]:
    open_bell, close_bell = await asyncio.gather(
        _bell("cm_get_open_bell"), _bell("cm_get_closing_bell")
    )
    return {
        "as_of": datetime.now(IST).isoformat(timespec="minutes"),
        "opening": opening(open_bell),
        "closing": closing(close_bell),
        "note": "NSE open and closing bell data. Figures marked not final are still changing.",
    }
