"""Scanner gates from the BTST and swing scores (Module 3 and 4 wiring).

The scanner calls these before a BTST call is recorded or a swing idea reaches the engine. A
gate only removes candidates. It never adds one, and it never changes a risk limit. Each
decision carries its score and factors so the activity log can show why a stock was blocked.
"""

from __future__ import annotations

import time
from typing import Any

import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.intelligence import btst as btst_score
from app.domain.services.intelligence import swing as swing_score

INDEX_CACHE_SECONDS = 3600
_index_cache: dict[str, Any] = {"at": 0.0, "closes": []}


def _lists(hist: pd.DataFrame) -> tuple[list[float], list[float], list[float], list[float]]:
    return (
        hist["high"].astype(float).tolist(),
        hist["low"].astype(float).tolist(),
        hist["close"].astype(float).tolist(),
        hist["volume"].astype(float).tolist(),
    )


async def nifty_closes() -> list[float]:
    """Nifty daily closes from yfinance, cached for an hour. Empty when the fetch fails."""
    if time.monotonic() - _index_cache["at"] < INDEX_CACHE_SECONDS and _index_cache["closes"]:
        return list(_index_cache["closes"])
    from app.services.agentic_regime_service import NIFTY, fetch_series

    series = await fetch_series("2y")
    closes = [float(r[3]) for r in series.get(NIFTY) or []]
    _index_cache["at"] = time.monotonic()
    _index_cache["closes"] = closes
    return closes


async def btst_gate(db: AsyncSession, symbol: str) -> dict[str, Any]:
    from app.services import agentic_model_service as ms

    hist = await ms.load_history(db, symbol)
    if hist.empty:
        return {"status": "no_history", "eligible": False, "score": None}
    h, lo, c, v = _lists(hist)
    return btst_score.btst_score(btst_score.BtstBars(h, lo, c, v))


async def swing_gate(db: AsyncSession, symbol: str) -> dict[str, Any]:
    from app.services import agentic_model_service as ms

    hist = await ms.load_history(db, symbol)
    if hist.empty:
        return {"status": "no_history", "eligible": False, "score": None}
    h, lo, c, v = _lists(hist)
    idx = await nifty_closes()
    if not idx:
        return {"status": "no_index_data", "eligible": False, "score": None}
    return swing_score.swing_score(swing_score.DailyBars(h, lo, c, v), idx)


def block_reason(score: dict[str, Any], kind: str) -> str | None:
    """None when the gate lets the candidate through; otherwise a short reason for the log."""
    if score.get("status") != "ok":
        return f"{kind} score unavailable: {score.get('status')}"
    if not score.get("eligible"):
        return f"{kind} score {score.get('score')} below the eligibility threshold"
    return None

