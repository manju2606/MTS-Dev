"""Execution quality for the paper engine's orders in a period."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services import execution_quality as eq
from app.infra.db.agentic_paper_models import PaperOrderORM
from app.services.agentic_btst_calls_service import window_start


def _record(o: PaperOrderORM) -> eq.OrderRecord:
    def d(v: Any) -> Decimal | None:
        return Decimal(str(v)) if v is not None else None

    return eq.OrderRecord(
        strategy=o.strategy,
        side=o.side,
        status=o.status,
        requested_qty=int(o.requested_quantity or 0),
        filled_qty=int(o.filled_quantity or 0),
        expected_price=d(o.requested_price),
        executed_price=d(o.executed_price),
        fees=Decimal(str(o.fees or 0)),
        reason=o.reason,
    )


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
    records = [_record(o) for o in orders]
    return {
        "period": period,
        "from": start.isoformat(),
        "to": today.isoformat(),
        "overall": eq.overall(records),
        "by_strategy": eq.summarise(records),
        "reject_reasons": eq.reject_reasons(records),
        "note": "Simulated fills. Slippage is fill against the signal price.",
    }
