"""Intraday evidence: today's intraday orders from the paper engine, next to the replay validation.

Orders come from the paper engine (intraday signal strategies). The validation is a stored
snapshot of the five-minute replay in intelligence/intraday_validation.json. Nothing here
changes trading.
"""

from __future__ import annotations

import json
from datetime import datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.intraday import signals as S
from app.infra.db.agentic_paper_models import PaperOrderORM

IST = ZoneInfo("Asia/Kolkata")
VALIDATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "domain"
    / "services"
    / "intelligence"
    / "intraday_validation.json"
)
STATUS = "EVIDENCE ONLY: the intraday rules have not shown an edge out of sample."


def load_validation(path: Path = VALIDATION_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _f(v: Any) -> float | None:
    return None if v is None else float(v)


async def snapshot(db: AsyncSession) -> dict[str, Any]:
    today = datetime.now(IST).date()
    start = datetime.combine(today, time.min)
    rows = (
        (
            await db.execute(
                select(PaperOrderORM)
                .where(
                    PaperOrderORM.strategy.in_(list(S.STRATEGIES)),
                    PaperOrderORM.created_at >= start,
                )
                .order_by(PaperOrderORM.created_at.desc())
                .limit(100)
            )
        )
        .scalars()
        .all()
    )
    return {
        "status": STATUS,
        "date": today.isoformat(),
        "orders_today": [
            {
                "time": r.created_at.isoformat(timespec="minutes"),
                "symbol": r.symbol,
                "side": r.side,
                "strategy": r.strategy,
                "requested_price": _f(r.requested_price),
                "executed_price": _f(r.executed_price),
                "quantity": r.requested_quantity,
                "filled_quantity": r.filled_quantity,
                "status": r.status,
                "reason": r.reason,
            }
            for r in rows
        ],
        "validation": load_validation(),
        "note": "Orders are paper trades. The validation is an offline replay with no costs.",
    }
