"""BTST evidence page: today's BTST candidates with their factor breakdown, next to the validation.

Candidates come from the latest successful scanner run's BTST screen and the existing BTST score.
The validation numbers are a stored snapshot of the replay in
app/domain/services/intelligence/btst_validation.json. The page labels both: nothing here changes
trading, and the score has not shown an edge over its control.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.db.agentic_paper_models import ScannerRunORM
from app.services import agentic_scoring_gates as gates

VALIDATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "domain"
    / "services"
    / "intelligence"
    / "btst_validation.json"
)
MAX_CANDIDATES = 20
STATUS = "NOT VALIDATED: the BTST gate has not beaten its no-gate control out of sample."


def load_validation(path: Path = VALIDATION_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def rank_candidates(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Highest score first; rows without a score go last; symbol breaks ties."""
    return sorted(
        rows,
        key=lambda r: (r.get("score") is None, -(r.get("score") or 0.0), r.get("symbol", "")),
    )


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
        list(((run.summary or {}).get("horizon_screens") or {}).get("btst", [])) if run else []
    )
    rows: list[dict[str, Any]] = []
    for sym in symbols[:MAX_CANDIDATES]:
        res = await gates.btst_gate(db, sym)
        rows.append(
            {
                "symbol": sym,
                "status": res.get("status", "ok"),
                "score": res.get("score"),
                "eligible": bool(res.get("eligible")),
                "factors": res.get("factors") or {},
                "evidence": res.get("evidence") or {},
            }
        )
    return {
        "status": STATUS,
        "scan_started_at": run.started_at.isoformat() if run and run.started_at else None,
        "candidates": rank_candidates(rows),
        "candidates_truncated": len(symbols) > MAX_CANDIDATES,
        "validation": load_validation(),
        "note": "Factor scores come from the existing BTST score. Gap risk is a heuristic.",
    }
