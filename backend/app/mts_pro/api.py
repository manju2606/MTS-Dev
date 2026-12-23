"""MTS PRO API: leaderboard and trades. Read-only. Nothing here places an order."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser
from app.infra.db.session import AsyncSessionLocal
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
