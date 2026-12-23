"""Execution quality for the paper engine's orders in a period."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.analytics.execution_quality import OrderRow, summarise
from app.infra.db.agentic_paper_models import PaperOrderORM
from app.services.agentic_btst_calls_service import window_start


async def snapshot(db: AsyncSession, period: str, today: date) -> dict[str, Any]:
    start = window_start(period, today)
    lo = datetime.combine(start, time.min)
    hi = datetime.combine(today + timedelta(days=1), time.min)
    orders = (
        (
            await db.execute(
                select(PaperOrderORM).where(
                    PaperOrderORM.created_at >= lo, PaperOrderORM.created_at < hi
                )
            )
        )
        .scalars()
        .all()
    )
    rows = [
        OrderRow(
            side=o.side,
            strategy=o.strategy,
            status=o.status,
            requested_price=float(o.requested_price) if o.requested_price is not None else None,
            executed_price=float(o.executed_price) if o.executed_price is not None else None,
            filled_quantity=int(o.filled_quantity or 0),
            fees=float(o.fees or 0),
            reason=o.reason,
        )
        for o in orders
    ]
    return {
        "period": period,
        "from": start.isoformat(),
        "to": today.isoformat(),
        **summarise(rows),
        "note": "Simulated fills. Slippage is fill against signal price.",
    }
