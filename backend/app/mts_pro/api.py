"""MTS PRO API: leaderboard and trades. Read-only. Nothing here places an order."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import CurrentUser
from app.infra.db.session import AsyncSessionLocal
from app.mts_pro import backtest_runner, store
from app.mts_pro import snapshot as snap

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


@router.post("/backtests")
async def start_backtest(_user: CurrentUser) -> dict:
    """Start a five-minute, 60-day replay of the six agents. If one is already running, return it,
    so repeated clicks do not start duplicate runs."""
    current = await backtest_runner.get()
    if current and current["status"] == "RUNNING":
        return {"id": current["id"], "status": "RUNNING", "already_running": True}
    run_id = await backtest_runner.start()
    return {"id": str(run_id), "status": "RUNNING", "already_running": False}


@router.get("/backtests/latest")
async def latest_backtest(_user: CurrentUser) -> dict:
    run = await backtest_runner.get()
    if run is None:
        raise HTTPException(status_code=404, detail="No backtest has been run yet.")
    return run


@router.get("/backtests/{run_id}")
async def backtest_by_id(run_id: uuid.UUID, _user: CurrentUser) -> dict:
    run = await backtest_runner.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Backtest not found.")
    return run
