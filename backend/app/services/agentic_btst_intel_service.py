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
from app.services import agentic_btst_calls_service as calls_svc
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


def _levels_for(ev: dict[str, Any]) -> dict[str, float | None]:
    """Call price, stop, expected price and % target from the close and ATR (None if missing)."""
    close, atr = ev.get("close"), ev.get("atr14")
    if not close or not atr:
        return {"call_price": None, "stop": None, "expected_price": None, "target_pct": None}
    lv = calls_svc.levels(float(close), float(atr))
    return {
        "call_price": float(close),
        "stop": round(lv["stop"], 2),
        "expected_price": round(lv["target"], 2),
        "target_pct": round(lv["target_pct"], 2),
    }


def _call_row(r: dict[str, Any], quote: dict[str, Any] | None) -> dict[str, Any]:
    """One eligible call: LTP, call price, expected price and the target in days."""
    ev = r.get("evidence") or {}
    close, atr = ev.get("close"), ev.get("atr14")
    lv = calls_svc.levels(float(close), float(atr)) if close and atr else None
    return {
        "symbol": r["symbol"],
        "score": r["score"],
        "ltp": quote["ltp"] if quote else None,
        "ltp_change_pct": quote["change_pct"] if quote else None,
        "call_price": close,
        "stop": round(lv["stop"], 2) if lv else None,
        "expected_price": round(lv["target"], 2) if lv else None,
        "target_pct": round(lv["target_pct"], 2) if lv else None,
        "target_days": 1,
    }


async def snapshot(db: AsyncSession, *, with_quotes: bool = True) -> dict[str, Any]:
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
                "levels": _levels_for(res.get("evidence") or {}),
            }
        )
    ranked = rank_candidates(rows)
    eligible = [r for r in ranked if r["eligible"] and r["status"] == "ok"]
    quotes = await calls_svc.live_quotes([r["symbol"] for r in eligible]) if with_quotes else {}
    return {
        "status": STATUS,
        "scan_started_at": run.started_at.isoformat() if run and run.started_at else None,
        "calls": [_call_row(r, quotes.get(r["symbol"])) for r in eligible],
        "candidates": ranked,
        "candidates_truncated": len(symbols) > MAX_CANDIDATES,
        "validation": load_validation(),
        "note": "Factor scores come from the existing BTST score. Gap risk is a heuristic.",
    }
