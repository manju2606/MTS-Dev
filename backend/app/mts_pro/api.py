"""MTS PRO API: leaderboard and trades. Read-only. Nothing here places an order."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser
from app.infra.db.session import AsyncSessionLocal
from app.mts_pro import snapshot as snap
from app.mts_pro import store

router = APIRouter(prefix="/mts-pro", tags=["mts-pro"])


@router.get("/leaderboard")
async def leaderboard(_user: CurrentUser) -> dict:
    async with AsyncSessionLocal() as db:
        return await store.leaderboard(db)


@router.get("/trades")
async def trades(_user: CurrentUser, limit: int = Query(100, ge=1, le=500)) -> list[dict]:
    async with AsyncSessionLocal() as db:
        return await store.recent_trades(db, limit)


@router.get("/snapshot")
async def snapshot(_user: CurrentUser) -> dict:
    """Agents with their open positions, and the watchlist from the latest cycle."""
    async with AsyncSessionLocal() as db:
        board = await store.leaderboard(db)
        opens = await store.open_positions(db)
    return {"agents": board["agents"], "open_positions": opens, "market": snap.latest()}
