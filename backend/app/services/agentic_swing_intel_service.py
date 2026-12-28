"""Swing evidence page: the latest scan's swing candidates with factor breakdown and levels, next to
the gate-against-control validation.

Candidates come from the latest successful scanner run's swing screen and the existing swing score.
The validation numbers are the stored snapshot in
app/domain/services/intelligence/btst_validation.json (it holds both gates). The page labels both:
nothing here changes trading, and the swing score has not shown an edge over its control.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.db.agentic_paper_models import ScannerRunORM
from app.services import agentic_scoring_gates as gates
from app.services.agentic_btst_intel_service import load_validation, rank_candidates

MAX_CANDIDATES = 20
STATUS = "NOT VALIDATED: the swing gate has not beaten its no-gate control out of sample."


async def snapshot(db: AsyncSession) -> dict[str, Any]:
    run = (
        (
            await db.execute(
                select(ScannerRunORM)
                .where(ScannerRunORM.status == "OK")
                .order_by(ScannerRunORM.started_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    symbols = (
        list(((run.summary or {}).get("horizon_screens") or {}).get("swing", [])) if run else []
    )
    rows: list[dict[str, Any]] = []
    for sym in symbols[:MAX_CANDIDATES]:
        res = await gates.swing_gate(db, sym)
        rows.append(
            {
                "symbol": sym,
                "status": res.get("status", "ok"),
                "score": res.get("score"),
                "eligible": bool(res.get("eligible")),
                "factors": res.get("factors") or {},
                "levels": res.get("levels") or {},
            }
        )
    return {
        "status": STATUS,
        "scan_started_at": run.started_at.isoformat() if run and run.started_at else None,
        "candidates": rank_candidates(rows),
        "candidates_truncated": len(symbols) > MAX_CANDIDATES,
        "validation": load_validation(),
        "note": "Factor scores come from the existing swing score. Stop: 10-day low. Target: 2R.",
    }
