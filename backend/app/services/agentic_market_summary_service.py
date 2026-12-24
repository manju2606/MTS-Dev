"""Hourly market summary for the agentic paper engine: what matters now, what to watch, status.

Built only from observed NSE data (market wrap, index moves, live movers) and the stored regime.
No model is used: every line is computed from those inputs, so it can be checked against the
source numbers in the same record.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper.calendar import is_market_hours
from app.infra.db.agentic_paper_models import AgentActivityLogORM
from app.services import agentic_market_intel_service as mi
from app.services import agentic_paper_service as svc
from app.services import agentic_regime_service as regime_svc

IST = ZoneInfo("Asia/Kolkata")
ACTION = "MARKET_SUMMARY"
WATCH_SIZE = 6


def _points(snap: dict[str, Any], regime: dict[str, Any] | None) -> list[str]:
    """Plain-language lines, one fact each, built from the snapshot values."""
    out: list[str] = []
    indices = snap.get("indices") or []
    if indices:
        best, worst = indices[0], indices[-1]
        out.append(
            f"Best index {best['name']} {best['pct_change']:+.2f}%; "
            f"weakest {worst['name']} {worst['pct_change']:+.2f}%."
        )
    breadth = snap.get("breadth")
    if breadth:
        out.append(
            f"Breadth: {breadth['advances']} advancing vs {breadth['declines']} declining "
            f"(advance/decline ratio {breadth['ad_ratio']})."
        )
    vix = snap.get("vix") or {}
    if vix.get("last") is not None:
        out.append(f"India VIX {vix['last']} ({float(vix.get('pct_change') or 0):+.2f}%).")
    if regime and regime.get("trend"):
        out.append(
            f"Regime: {regime['trend']} trend, {regime.get('volatility', 'n/a')} volatility."
        )
    return out


async def build(db: AsyncSession) -> dict[str, Any]:
    snap = await mi.snapshot()
    regime = await regime_svc.current(db)
    portfolio = await svc.get_or_create_portfolio(db)
    now = datetime.now(IST)
    watch = (snap.get("movers") or [])[:WATCH_SIZE]
    points = _points(snap, regime)
    if watch:
        points.append(
            "Biggest movers today (size of move): "
            + ", ".join(f"{w['symbol']} {w['move_pct']:.2f}%" for w in watch)
            + "."
        )
    engine = (
        "emergency stop" if portfolio.emergency_stop else "paused" if portfolio.paused else "active"
    )
    return {
        "as_of": now.isoformat(timespec="minutes"),
        "status": {
            "session": "OPEN" if is_market_hours(now) else "CLOSED",
            "engine": engine,
        },
        "headline": points[0] if points else "No market data available for this hour.",
        "points": points,
        "watch": watch,
        "indices": {
            "top": snap.get("top_indices") or [],
            "bottom": snap.get("bottom_indices") or [],
        },
        "breadth": snap.get("breadth"),
        "vix": snap.get("vix"),
        "regime": regime,
        "sources": snap.get("sources") or {},
    }


async def record(db: AsyncSession) -> dict[str, Any]:
    """Build the summary and store it in the activity log, where the Intelligence tab reads it."""
    summary = await build(db)
    await svc.log_activity(db, "market_summary", ACTION, None, summary)
    return summary


async def recent(db: AsyncSession, limit: int = 24) -> list[dict[str, Any]]:
    rows = await db.execute(
        select(AgentActivityLogORM)
        .where(AgentActivityLogORM.action == ACTION)
        .order_by(AgentActivityLogORM.created_at.desc())
        .limit(limit)
    )
    return [{"logged_at": r.created_at.isoformat(), **(r.detail or {})} for r in rows.scalars()]
