"""Agentic paper-trading API. Simulated trading only; disabled unless AGENTIC_PAPER_ENABLED."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import CurrentUser, DBSession, require_role
from app.core.config import settings
from app.domain.models.user import UserRole
from app.infra.db.agentic_paper_models import (
    AgentActivityLogORM,
    EmailNotificationORM,
    PaperOrderORM,
    PaperTradeORM,
    RiskEventORM,
    ScannerRunORM,
)
from app.services import agentic_insights_service as insights
from app.services import agentic_mtf_service as mtf
from app.services import agentic_paper_scanner as scanner
from app.services import agentic_paper_service as svc
from app.services import agentic_regime_service as regime_svc

router = APIRouter(prefix="/agentic-paper", tags=["agentic-paper"])
_admin = Depends(require_role(UserRole.ADMIN))


def _enabled() -> None:
    if not settings.AGENTIC_PAPER_ENABLED:
        raise HTTPException(status_code=404, detail="Agentic paper trading is not enabled")


class ControlBody(BaseModel):
    action: Literal["pause", "start", "resume", "stop_all"]


def _money(v) -> float | None:
    return None if v is None else float(v)


def _trading_window() -> dict:
    """OPEN during the NSE session on trading days, otherwise CLOSED with the next opening time."""
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo

    from app.domain.services.agentic_paper.calendar import is_market_hours, next_market_open

    ist = ZoneInfo("Asia/Kolkata")
    now = _dt.now(ist)
    open_now = is_market_hours(now)
    return {
        "status": "OPEN" if open_now else "CLOSED",
        "now": now.isoformat(timespec="seconds"),
        "next_open": None if open_now else next_market_open(now).isoformat(timespec="minutes"),
        "session": "09:15-15:30 IST, Mon-Fri, NSE holidays excluded",
    }


@router.get("/overview", dependencies=[Depends(_enabled)])
async def overview(_: CurrentUser, db: DBSession) -> dict:
    p = await svc.get_or_create_portfolio(db)
    state = await svc.build_state(db, p, data_ok=True, quote_age_seconds=0.0)
    opens = await svc.open_positions(db, p)
    invested = sum((o.invested for o in opens), 0.0)
    trades = (await db.execute(select(PaperTradeORM))).scalars().all()
    wins = [t for t in trades if float(t.net_pnl) > 0]
    realized = sum(float(t.net_pnl) for t in trades)
    await db.commit()
    return {
        "starting_capital": _money(p.starting_capital),
        "available_cash": _money(p.cash),
        "invested": float(invested),
        "equity": float(state.current_equity),
        "peak_equity": float(state.peak_equity),
        "realized_pnl": realized,
        "daily_pnl": float(state.daily_realized_pnl),
        "weekly_pnl": float(state.weekly_realized_pnl),
        "open_positions": len(opens),
        "closed_trades": len(trades),
        "win_rate": round(len(wins) / len(trades) * 100, 2) if trades else None,
        "paused": p.paused,
        "emergency_stop": p.emergency_stop,
        "mode": "PAPER - SIMULATED - NO REAL MONEY",
        "trading_window": _trading_window(),
    }


@router.post("/control", dependencies=[Depends(_enabled), _admin])
async def control(body: ControlBody, db: DBSession) -> dict:
    p = await svc.get_or_create_portfolio(db)
    try:
        p = await svc.set_control(db, p, body.action)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await db.commit()
    return {"paused": p.paused, "emergency_stop": p.emergency_stop}


@router.get("/positions", dependencies=[Depends(_enabled)])
async def positions(_: CurrentUser, db: DBSession) -> list[dict]:
    p = await svc.get_or_create_portfolio(db)
    rows = await svc.open_positions(db, p)
    await db.commit()
    return [
        {
            "symbol": r.symbol,
            "sector": r.sector,
            "side": r.side,
            "strategy": r.strategy,
            "quantity": r.quantity,
            "avg_entry": _money(r.avg_entry),
            "stop_loss": _money(r.stop_loss),
            "target1": _money(r.target1),
            "target2": _money(r.target2),
            "target1_hit": r.target1_hit,
            "invested": _money(r.invested),
            "opened_at": r.opened_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/trades", dependencies=[Depends(_enabled)])
async def trades(
    _: CurrentUser, db: DBSession, limit: int = Query(200, ge=1, le=1000)
) -> list[dict]:
    p = await svc.get_or_create_portfolio(db)
    rows = await db.execute(
        select(PaperTradeORM)
        .where(PaperTradeORM.portfolio_id == p.id)
        .order_by(PaperTradeORM.closed_at.desc())
        .limit(limit)
    )
    await db.commit()
    return [
        {
            "symbol": t.symbol,
            "strategy": t.strategy,
            "quantity": t.quantity,
            "entry_price": _money(t.entry_price),
            "exit_price": _money(t.exit_price),
            "exit_reason": t.exit_reason,
            "gross_pnl": _money(t.gross_pnl),
            "fees": _money(t.fees),
            "net_pnl": _money(t.net_pnl),
            "closed_at": t.closed_at.isoformat(),
        }
        for t in rows.scalars().all()
    ]


@router.get("/orders", dependencies=[Depends(_enabled)])
async def orders(
    _: CurrentUser, db: DBSession, limit: int = Query(200, ge=1, le=1000)
) -> list[dict]:
    p = await svc.get_or_create_portfolio(db)
    rows = await db.execute(
        select(PaperOrderORM)
        .where(PaperOrderORM.portfolio_id == p.id)
        .order_by(PaperOrderORM.created_at.desc())
        .limit(limit)
    )
    await db.commit()
    return [
        {
            "id": str(o.id),
            "symbol": o.symbol,
            "side": o.side,
            "product": o.product,
            "order_type": o.order_type,
            "strategy": o.strategy,
            "status": o.status,
            "requested_quantity": o.requested_quantity,
            "filled_quantity": o.filled_quantity,
            "requested_price": _money(o.requested_price),
            "executed_price": _money(o.executed_price),
            "fees": _money(o.fees),
            "reason": o.reason,
            "created_at": o.created_at.isoformat(),
        }
        for o in rows.scalars().all()
    ]


@router.get("/ledger", dependencies=[Depends(_enabled)])
async def ledger(_: CurrentUser, db: DBSession) -> dict:
    from app.infra.db.agentic_paper_models import PaperTransactionORM

    p = await svc.get_or_create_portfolio(db)
    rows = await db.execute(
        select(PaperTransactionORM)
        .where(PaperTransactionORM.portfolio_id == p.id)
        .order_by(PaperTransactionORM.created_at.desc())
        .limit(500)
    )
    issues = await svc.reconcile_portfolio(db, p)
    await db.commit()
    return {
        "reconciles": not issues,
        "issues": issues,
        "entries": [
            {
                "kind": t.kind,
                "symbol": t.symbol,
                "quantity": t.quantity,
                "cash_delta": _money(t.cash_delta),
                "ref": t.ref,
                "created_at": t.created_at.isoformat(),
            }
            for t in rows.scalars().all()
        ],
    }


@router.get("/predictions", dependencies=[Depends(_enabled)])
async def predictions(_: CurrentUser, db: DBSession, symbol: str | None = None) -> list[dict]:
    rows = await svc.predictions_for(db, symbol.upper() if symbol else None)
    return [
        {
            "id": str(r.id),
            "symbol": r.symbol,
            "horizon": r.horizon,
            "predicted_at": r.predicted_at.isoformat(),
            "reference_price": _money(r.reference_price),
            "predicted_price": _money(r.predicted_price),
            "expected_return_pct": _money(r.expected_return_pct),
            "prob_up": _money(r.prob_up),
            "prob_down": _money(r.prob_down),
            "ai_score": r.ai_score,
            "decision": r.decision,
            "model_version": r.model_version,
            "explanation": r.explanation,
        }
        for r in rows
    ]


@router.get("/activity", dependencies=[Depends(_enabled)])
async def activity(
    _: CurrentUser, db: DBSession, limit: int = Query(200, ge=1, le=1000)
) -> list[dict]:
    rows = await db.execute(
        select(AgentActivityLogORM).order_by(AgentActivityLogORM.created_at.desc()).limit(limit)
    )
    return [
        {
            "agent": a.agent,
            "action": a.action,
            "symbol": a.symbol,
            "detail": a.detail,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows.scalars().all()
    ]


@router.get("/risk-events", dependencies=[Depends(_enabled)])
async def risk_events(
    _: CurrentUser, db: DBSession, limit: int = Query(200, ge=1, le=1000)
) -> list[dict]:
    rows = await db.execute(
        select(RiskEventORM).order_by(RiskEventORM.created_at.desc()).limit(limit)
    )
    return [
        {
            "code": r.code,
            "symbol": r.symbol,
            "message": r.message,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows.scalars().all()
    ]


@router.get("/emails", dependencies=[Depends(_enabled)])
async def emails(
    _: CurrentUser, db: DBSession, limit: int = Query(100, ge=1, le=500)
) -> list[dict]:
    rows = await db.execute(
        select(EmailNotificationORM).order_by(EmailNotificationORM.created_at.desc()).limit(limit)
    )
    return [
        {
            "category": e.category,
            "subject": e.subject,
            "status": e.status,
            "attempts": e.attempts,
            "last_error": e.last_error,
            "created_at": e.created_at.isoformat(),
            "sent_at": e.sent_at.isoformat() if e.sent_at else None,
        }
        for e in rows.scalars().all()
    ]


class ScanBody(BaseModel):
    symbols: list[str] | None = None  # 1 to 100; omitted = top traded NSE equities
    place_orders: bool = False


@router.post("/scan", dependencies=[Depends(_enabled), _admin])
async def run_scan(body: ScanBody, db: DBSession) -> dict:
    """Score a universe and, if requested, route ideas to the paper engine. Respects pause."""
    try:
        symbols = body.symbols or await scanner.default_universe(50)
        scan = await scanner.run_scan(db, symbols)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    orders: list[dict] = []
    p = await svc.get_or_create_portfolio(db)
    if body.place_orders and not p.paused and not p.emergency_stop:
        orders = await scanner.place_scan_entries(db, p, scan)
    await db.commit()
    scan.pop("rows", None)
    return {**scan, "orders": orders}


@router.get("/scanner/latest", dependencies=[Depends(_enabled)])
async def latest_scan(_: CurrentUser, db: DBSession) -> dict | None:
    row = (
        (await db.execute(select(ScannerRunORM).order_by(ScannerRunORM.started_at.desc()).limit(1)))
        .scalars()
        .first()
    )
    if row is None:
        return None
    return {
        "run_id": str(row.id),
        "status": row.status,
        "universe_size": row.universe_size,
        "started_at": row.started_at.isoformat(),
        "summary": row.summary,
        "error": row.error,
    }


class HorizonBody(BaseModel):
    horizon: Literal["daily", "weekly", "monthly"]
    symbols: list[str] = []
    algorithm: Literal[
        "xgboost", "lightgbm", "random_forest", "extra_trees", "logistic_regression"
    ] = "xgboost"


class PromoteBody(BaseModel):
    note: str = Field(min_length=3, max_length=500)


class CsvHistoryBody(BaseModel):
    symbol: str
    csv: str


class ZerodhaHistoryBody(BaseModel):
    symbol: str


@router.post("/history/csv", dependencies=[Depends(_enabled), _admin])
async def import_history_csv(body: CsvHistoryBody, db: DBSession) -> dict:
    from app.services import agentic_model_service as ms

    try:
        report = await ms.import_csv_history(db, body.symbol, body.csv)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return report


@router.post("/history/zerodha", dependencies=[Depends(_enabled), _admin])
async def import_history_zerodha(body: ZerodhaHistoryBody, db: DBSession) -> dict:
    from app.services import agentic_model_service as ms

    try:
        report = await ms.fetch_zerodha_history(db, body.symbol)
    except RuntimeError as exc:
        await db.commit()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return report


@router.post("/models/train", dependencies=[Depends(_enabled), _admin])
async def train(body: HorizonBody, db: DBSession) -> dict:
    from app.services import agentic_model_service as ms

    symbols = [s.upper() for s in body.symbols]
    if not symbols:
        raise HTTPException(status_code=422, detail="provide the symbols to train on")
    try:
        result = await ms.train_horizon(db, body.horizon, symbols, algorithm=body.algorithm)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await db.commit()
    return result


@router.post("/forecasts", dependencies=[Depends(_enabled), _admin])
async def forecasts(body: HorizonBody, db: DBSession) -> dict:
    from app.services import agentic_model_service as ms

    try:
        rows = await ms.record_forecasts(db, body.horizon, [s.upper() for s in body.symbols])
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await db.commit()
    return {"forecasts": rows}


@router.post("/outcomes/evaluate", dependencies=[Depends(_enabled), _admin])
async def evaluate(db: DBSession) -> dict:
    from app.services import agentic_model_service as ms

    result = await ms.evaluate_outcomes(db)
    await db.commit()
    return result


@router.get("/accuracy", dependencies=[Depends(_enabled)])
async def accuracy(_: CurrentUser, db: DBSession) -> dict:
    from app.services import agentic_model_service as ms

    return await ms.accuracy_summary(db)


class ResearchRunBody(BaseModel):
    symbols: list[str] | None = None  # 1 to 100; omitted = top traded NSE equities
    months: int = Field(13, ge=3, le=24)  # history depth per symbol
    sync: bool = True


@router.post("/research/run", dependencies=[_admin])
async def research_run(body: ResearchRunBody, db: DBSession) -> dict:
    """Start a background research job: sync history, train, analyze. Returns a job id at once."""
    from app.services import agentic_research_service as rsvc
    from app.services.agentic_paper_scanner import validate_universe

    try:
        symbols = validate_universe(body.symbols) if body.symbols else None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    job_id = await rsvc.start_job(db, "research", symbols, months=body.months)
    await db.commit()
    return {"job_id": str(job_id), "status": "RUNNING"}


@router.get("/research/jobs/{job_id}")
async def research_job(job_id: uuid.UUID, _: CurrentUser, db: DBSession) -> dict:
    from app.infra.db.agentic_paper_models import ResearchJobORM

    job = await db.get(ResearchJobORM, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return {
        "job_id": str(job.id),
        "kind": job.kind,
        "status": job.status,
        "progress": job.progress,
        "started_at": job.started_at.isoformat(),
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "error": job.error,
    }


@router.get("/research/latest")
async def research_latest(_: CurrentUser, db: DBSession) -> dict | None:
    from app.services import agentic_research_service as rsvc

    job = await rsvc.latest_done(db)
    if job is None:
        return None
    return {
        "job_id": str(job.id),
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        **(job.summary or {}),
    }


@router.get("/research/stock/{symbol}")
async def research_stock(symbol: str, _: CurrentUser, db: DBSession) -> dict:
    from app.services import agentic_research_service as rsvc

    return await rsvc.stock_view(db, symbol.upper())


@router.get("/target-tracker")
async def target_tracker(
    _: CurrentUser, db: DBSession, days: int = Query(60, ge=7, le=365)
) -> dict:
    from app.services import agentic_research_service as rsvc

    p = await svc.get_or_create_portfolio(db)
    out = await rsvc.target_tracker(db, p.id, float(p.starting_capital), days)
    await db.commit()
    return out


@router.get("/research/ltp")
async def research_ltp(_: CurrentUser, symbols: str = Query(..., max_length=1000)) -> dict:
    """Live last-traded prices for up to 100 symbols (comma separated)."""
    from app.services import agentic_research_service as rsvc
    from app.services.agentic_paper_scanner import validate_universe

    try:
        names = validate_universe(symbols.split(","))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"prices": await rsvc.live_ltp(names)}


@router.get("/calls")
async def saved_calls(
    _: CurrentUser,
    db: DBSession,
    side: Literal["BUY", "SELL", "ALL"] = "ALL",
    limit: int = Query(200, ge=1, le=1000),
) -> list[dict]:
    """Every saved BUY and SELL call, newest first, with the LTP and expected price at the time."""
    from app.infra.db.agentic_paper_models import AIPredictionORM

    q = select(AIPredictionORM).where(AIPredictionORM.decision.in_(["BUY", "SELL"]))
    if side != "ALL":
        q = q.where(AIPredictionORM.decision == side)
    rows = (
        (await db.execute(q.order_by(AIPredictionORM.predicted_at.desc()).limit(limit)))
        .scalars()
        .all()
    )
    out = []
    for r in rows:
        snap = r.feature_snapshot or {}
        out.append(
            {
                "id": str(r.id),
                "time": r.predicted_at.isoformat(),
                "symbol": r.symbol,
                "side": r.decision,
                "source": "research" if r.horizon == "call" else "scanner",
                "ltp_at_call": snap.get("ltp_at_call") or _money(r.reference_price),
                "expected_price": _money(r.predicted_price),
                "expected_return_pct": _money(r.expected_return_pct),
                "ai_score": r.ai_score,
                "prob_up": _money(r.prob_up),
                "prob_down": _money(r.prob_down),
                "stop_loss": snap.get("stop_loss"),
                "target1": snap.get("target1"),
                "target2": snap.get("target2"),
                "reason": r.explanation,
            }
        )
    return out


@router.get("/daily-summary")
async def daily_summary(
    _: CurrentUser,
    db: DBSession,
    day: str | None = Query(None, description="YYYY-MM-DD in Asia/Kolkata; default today"),
) -> dict:
    """What the agent did on one day: calls, eligibility, orders, and why nothing traded."""
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo

    from app.services import agentic_daily_summary as ds

    try:
        target = _dt.fromisoformat(day).date() if day else _dt.now(ZoneInfo("Asia/Kolkata")).date()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="day must be YYYY-MM-DD") from exc
    return await ds.build_summary(db, target)


@router.get("/agents")
async def agents_status(_: CurrentUser, db: DBSession) -> list[dict]:
    """Each scheduled agent with its last run: ran, skipped, or failed."""
    from sqlalchemy import select as _select

    from app.infra.db.agentic_paper_models import AgentJobRunORM
    from app.services.agentic_scheduler import AGENT_JOBS

    out = []
    for spec in AGENT_JOBS:
        last = (
            (
                await db.execute(
                    _select(AgentJobRunORM)
                    .where(AgentJobRunORM.job_id == spec["id"])
                    .order_by(AgentJobRunORM.started_at.desc())
                    .limit(1)
                )
            )
            .scalars()
            .first()
        )
        out.append(
            {
                "id": spec["id"],
                "label": spec["label"],
                "schedule": spec["schedule"],
                "last_run": last.started_at.isoformat() if last else None,
                "status": last.status if last else "NOT RUN YET",
                "detail": last.detail if last else None,
            }
        )
    return out


class SettingBody(BaseModel):
    key: str
    applied: bool


@router.get("/insights/missed", dependencies=[Depends(_enabled)])
async def insights_missed(db: DBSession, days: int = Query(7, ge=1, le=30)) -> dict:
    return await insights.missed_opportunities(db, days)


@router.get("/insights/quality", dependencies=[Depends(_enabled)])
async def insights_quality(db: DBSession, days: int = Query(30, ge=1, le=180)) -> dict:
    return await insights.decision_quality(db, days)


@router.get("/insights/allocation", dependencies=[Depends(_enabled)])
async def insights_allocation(db: DBSession) -> dict:
    return await insights.allocation(db)


@router.get("/insights/optimizer", dependencies=[Depends(_enabled)])
async def insights_optimizer(db: DBSession) -> dict:
    return await insights.optimizer(db)


@router.post("/insights/settings", dependencies=[Depends(_enabled), _admin])
async def insights_set_setting(body: SettingBody, db: DBSession) -> dict:
    try:
        out = await insights.set_setting(db, body.key, body.applied)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await db.commit()
    return out


@router.get("/regime/current", dependencies=[Depends(_enabled)])
async def regime_current(db: DBSession) -> dict:
    row = await regime_svc.current(db)
    return row or {
        "detail": "No regime classified yet. It is computed before the open each trading day."
    }


@router.get("/regime/history", dependencies=[Depends(_enabled)])
async def regime_history(db: DBSession, days: int = Query(60, ge=1, le=366)) -> list[dict]:
    return await regime_svc.recent(db, days)


@router.post("/regime/refresh", dependencies=[Depends(_enabled), _admin])
async def regime_refresh(db: DBSession) -> dict:
    out = await regime_svc.refresh(db)
    await db.commit()
    return out


@router.get("/mtf/{symbol}")
async def multi_timeframe(symbol: str) -> dict:
    """Alignment across weekly, daily, hourly, 15-minute and 5-minute bars for one stock."""
    if not symbol.replace("-", "").replace("&", "").isalnum():
        raise HTTPException(status_code=422, detail="invalid symbol")
    return await mtf.analyse_symbol(symbol)


@router.get("/early/{symbol}")
async def early_opportunity(symbol: str) -> dict:
    """Early setup radar for one stock. A watch item only: it never authorizes a trade."""
    if not symbol.replace("-", "").replace("&", "").isalnum():
        raise HTTPException(status_code=422, detail="invalid symbol")
    return await mtf.analyse_early(symbol)


@router.get("/models/leaderboard", dependencies=[Depends(_enabled)])
async def model_leaderboard(
    _: CurrentUser, db: DBSession, horizon: Literal["daily", "weekly", "monthly"] = "daily"
) -> list[dict]:
    from app.services import agentic_model_service as ms

    return await ms.leaderboard(db, horizon)


@router.post("/models/{version_id}/promote", dependencies=[Depends(_enabled), _admin])
async def model_promote(
    version_id: uuid.UUID, body: PromoteBody, user: CurrentUser, db: DBSession
) -> dict:
    """Admin approval: make a challenger the champion. Gates must pass; nothing promotes itself."""
    from app.services import agentic_model_service as ms

    try:
        out = await ms.promote(db, version_id, approver=user.email, note=body.note)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await db.commit()
    return out


@router.get("/models/drift", dependencies=[Depends(_enabled)])
async def model_drift(
    _: CurrentUser, db: DBSession, horizon: Literal["daily", "weekly", "monthly"] = "daily"
) -> dict:
    from app.services import agentic_model_service as ms

    try:
        out = await ms.drift(db, horizon)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await db.commit()
    return out


@router.get("/winrate", dependencies=[Depends(_enabled)])
async def winrate(db: DBSession) -> dict:
    """Win rate, expectancy and profit factor of closed paper trades, by strategy, exit and time."""
    from app.domain.services.analytics.winrate import win_rate_report

    trades = await svc.closed_trades_for_report(db)
    return win_rate_report(trades)


@router.get("/market-intel", dependencies=[Depends(_enabled)])
async def market_intel() -> dict:
    """Breadth, index and sector moves, live movers, and the regime. Observed NSE data only."""
    from app.services import agentic_market_intel_service as mi

    return await mi.snapshot()


@router.get("/market-summary", dependencies=[Depends(_enabled)])
async def market_summary(
    _: CurrentUser, db: DBSession, limit: int = Query(24, ge=1, le=100)
) -> list[dict]:
    """Hourly market summaries, newest first: headline, points, watch list and status."""
    from app.services import agentic_market_summary_service as summary_svc

    return await summary_svc.recent(db, limit)


@router.get("/mtf-top", dependencies=[Depends(_enabled)])
async def mtf_top(db: DBSession) -> dict:
    """Latest multi-timeframe sweep: top three stocks by alignment score, plus the ranking."""
    from app.services import agentic_mtf_sweep_service as sweep_svc

    latest = await sweep_svc.latest(db)
    return latest or {"top": [], "ranking": [], "note": "No sweep has run yet today."}


@router.get("/early-top", dependencies=[Depends(_enabled)])
async def early_top(db: DBSession) -> dict:
    """Latest early-opportunity sweep: bullish and bearish lists, ranked by score."""
    from app.services import agentic_early_sweep_service as early_svc

    latest = await early_svc.latest(db)
    return latest or {"bullish": [], "bearish": [], "note": "No sweep has run yet today."}


@router.get("/btst-intel", dependencies=[Depends(_enabled)])
async def btst_intel(db: DBSession) -> dict:
    """Today's BTST candidates with factor breakdown, next to the replay validation."""
    from app.services import agentic_btst_intel_service as bi

    return await bi.snapshot(db)


@router.get("/btst-calls", dependencies=[Depends(_enabled)])
async def btst_calls(
    db: DBSession,
    period: Literal["day", "week", "month", "year"] = "day",
) -> dict:
    """BTST call history for the day, week, month or year, with outcomes and a summary."""
    from app.services import agentic_btst_calls_service as calls

    return await calls.history(db, period, calls.now_date())


@router.get("/swing-intel", dependencies=[Depends(_enabled)])
async def swing_intel(db: DBSession) -> dict:
    """Latest scan's swing candidates with factor breakdown and levels, next to the validation."""
    from app.services import agentic_swing_intel_service as si

    return await si.snapshot(db)


@router.get("/intraday-intel", dependencies=[Depends(_enabled)])
async def intraday_intel(db: DBSession) -> dict:
    """Today's intraday paper orders, next to the five-minute replay validation."""
    from app.services import agentic_intraday_intel_service as ii

    return await ii.snapshot(db)


@router.get("/breadth", dependencies=[Depends(_enabled)])
async def breadth(db: DBSession) -> dict:
    """Market-wide breadth, stock-level breadth and volume, the divergence flag, sector rotation."""
    from app.services import agentic_breadth_service as bs

    return await bs.snapshot(db)


@router.get("/call-tracker", dependencies=[Depends(_enabled)])
async def call_tracker(
    db: DBSession,
    period: Literal["day", "week", "month", "year"] = "day",
    horizon: Literal["all", "btst", "swing", "intraday"] = "all",
) -> dict:
    """Calls by horizon with target date, target price and %, and open or closed status."""
    from app.services import agentic_btst_calls_service as calls

    return await calls.tracker(db, period, calls.now_date(), horizon)


@router.get("/global-markets", dependencies=[Depends(_enabled)])
async def global_markets() -> dict:
    """Global indices, USD/INR, crude, gold and silver. Lists data with no connected source."""
    from app.services import agentic_global_service as gs

    return await gs.snapshot()


@router.get("/execution-quality", dependencies=[Depends(_enabled)])
async def execution_quality(
    db: DBSession, period: Literal["day", "week", "month", "year"] = "week"
) -> dict:
    """Fill rate, simulated slippage, fees, rejects and reject reasons for the paper orders."""
    from app.services import agentic_btst_calls_service as calls
    from app.services import agentic_execution_service as ex

    return await ex.snapshot(db, period, calls.now_date())


@router.get("/session-intel", dependencies=[Depends(_enabled)])
async def session_intel() -> dict:
    """Market opening gap and breadth, and closing position, breadth and sectors, from NSE."""
    from app.services import agentic_session_service as ss

    return await ss.snapshot()


@router.get("/catalysts", dependencies=[Depends(_enabled)])
async def catalysts(db: DBSession) -> dict:
    """Scheduled corporate actions for the stored stocks. News is reported as unavailable."""
    from app.services import agentic_catalyst_service as cs

    return await cs.snapshot(db)
