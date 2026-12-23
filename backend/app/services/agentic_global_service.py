"""Global markets and commodities for the Market tab.

Indices come from the existing global indices service. USD/INR, crude oil, gold and silver come from
Yahoo Finance daily closes. Anything without a connected source is listed as not available, with the
reason. Nothing is estimated or filled in.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.services import global_indices_service as gis

IST = ZoneInfo("Asia/Kolkata")
SOURCE_TIMEOUT_SECONDS = 25.0

# key -> (Yahoo ticker, name, kind)
COMMODITIES: dict[str, tuple[str, str, str]] = {
    "USDINR": ("USDINR=X", "USD / INR", "FX"),
    "WTI": ("CL=F", "WTI crude oil", "Commodity"),
    "BRENT": ("BZ=F", "Brent crude oil", "Commodity"),
    "GOLD": ("GC=F", "Gold", "Commodity"),
    "SILVER": ("SI=F", "Silver", "Commodity"),
}

NOT_AVAILABLE: list[dict[str, str]] = [
    {"item": "FII and DII cash activity", "reason": "No official or licensed feed is connected."},
    {"item": "Index futures premium or discount", "reason": "No derivatives feed is connected."},
    {"item": "Open interest changes", "reason": "No derivatives feed is connected."},
    {"item": "Put-call ratio", "reason": "No options feed is connected to this page."},
    {"item": "Implied volatility", "reason": "No options feed is connected to this page."},
    {
        "item": "Options chain",
        "reason": "The app has an options API, but its data source is not verified for this page.",
    },
    {"item": "Futures rollover", "reason": "No derivatives feed is connected."},
    {"item": "Delivery volume", "reason": "No delivery-volume feed is connected."},
    {"item": "Gift Nifty", "reason": "Not provided by the connected sources."},
]


def pct_change(prev: float | None, last: float | None) -> float | None:
    if prev is None or last is None or prev == 0:
        return None
    return round((last - prev) / prev * 100, 2)


def _fetch_commodity_sync(ticker: str) -> tuple[float | None, float | None]:
    import yfinance as yf

    df = yf.Ticker(ticker).history(period="5d", auto_adjust=False)
    closes = [float(x) for x in df["Close"].dropna()] if df is not None and len(df) else []
    if len(closes) < 2:
        return (closes[-1] if closes else None), None
    return closes[-1], pct_change(closes[-2], closes[-1])


async def _commodity(key: str, ticker: str, name: str, kind: str) -> dict[str, Any]:
    try:
        last, chg = await asyncio.wait_for(
            asyncio.to_thread(_fetch_commodity_sync, ticker), timeout=SOURCE_TIMEOUT_SECONDS
        )
    except Exception:
        last, chg = None, None
    return {
        "key": key,
        "name": name,
        "kind": kind,
        "price": last and round(last, 4),
        "change_pct": chg,
    }


async def _indices() -> list[dict[str, Any]]:
    try:
        quotes = await asyncio.wait_for(gis.get_quotes(), timeout=SOURCE_TIMEOUT_SECONDS)
    except Exception:
        return []
    return [
        {
            "name": q.get("name"),
            "region": q.get("region"),
            "price": q.get("price"),
            "change_pct": q.get("change_pct"),
        }
        for q in quotes
    ]


async def snapshot() -> dict[str, Any]:
    indices, *commodities = await asyncio.gather(
        _indices(), *(_commodity(k, t, n, kind) for k, (t, n, kind) in COMMODITIES.items())
    )
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in indices:
        groups.setdefault(str(row.get("region") or "Other"), []).append(row)
    return {
        "as_of": datetime.now(IST).isoformat(timespec="minutes"),
        "index_groups": groups,
        "commodities": commodities,
        "not_available": NOT_AVAILABLE,
        "sources": {
            "indices": len(indices) > 0,
            "commodities": any(c["price"] is not None for c in commodities),
        },
        "note": "Observed quotes: Yahoo Finance and the global indices feed.",
    }
