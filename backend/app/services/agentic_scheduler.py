"""Scheduled jobs for the agentic paper engine (IST). Registered only when the feature flag is on.

Every job is a no-op on non-trading days and while the engine is paused or in emergency stop.
Each job opens its own database session and records its outcome in the activity log.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal as D
from zoneinfo import ZoneInfo

import structlog
from apscheduler.triggers.cron import CronTrigger

from app.core.config import settings
from app.domain.services.agentic_paper.calendar import is_market_hours, is_trading_day
from app.domain.services.agentic_paper.exits import Bar
from app.infra.db.session import AsyncSessionLocal
from app.services import agentic_model_service as ms
from app.services import agentic_notifications as notify
from app.services import agentic_paper_scanner as scanner
from app.services import agentic_paper_service as svc

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
DEFAULT_UNIVERSE_LIMIT = 50


def _today() -> date:
    return datetime.now(IST).date()


async def _engine_active(db) -> bool:
    p = await svc.get_or_create_portfolio(db)
    return not (p.paused or p.emergency_stop)


async def job_pre_market() -> None:
    """Before the open: confirm NSE MCP is answering, so the session can trade on real prices."""
    if not is_trading_day(_today()):
        return
    from app.infra.nse_mcp.client import cmmkt_client

    async with AsyncSessionLocal() as db:
        try:
            await cmmkt_client.call_tool("cm_get_data_status", {})
            ok, detail = True, "NSE MCP answering"
        except Exception as exc:
            ok, detail = False, f"NSE MCP unavailable: {type(exc).__name__}"
        await scanner.record_health(db, "nse_mcp", ok, detail)
        await svc.log_activity(db, "scheduler", "PRE_MARKET_CHECK", detail={"nse_mcp": ok})
        await db.commit()


async def _open_bars(db, p) -> dict[str, Bar]:
    bars: dict[str, Bar] = {}
    for pos in await svc.open_positions(db, p):
        bar = await scanner.nse_bar(pos.symbol)
        if bar is not None:
            bars[pos.symbol] = bar
    return bars


ENTRY_CUTOFF = (15, 15)  # no new entries after 15:15 IST, so nothing is opened into the close


def _before_entry_cutoff(now: datetime) -> bool:
    return (now.hour, now.minute) < ENTRY_CUTOFF


async def job_exit_check() -> None:
    """Every minute during the session: check stops and targets on open positions.

    Runs even when the engine is paused, so an open position is never left unprotected.
    """
    if not is_market_hours(datetime.now(IST)):
        return
    async with AsyncSessionLocal() as db:
        p = await svc.get_or_create_portfolio(db)
        exits = await svc.process_exits(db, p, await _open_bars(db, p))
        await db.commit()
        if exits:
            log.info("agentic_exit_check", exits=len(exits))


async def job_scan_cycle() -> None:
    """Every 5 minutes during the session: score the universe and place new entries.

    If NSE cannot supply the top-traded list, the last successful universe is reused and the
    failure is recorded, so a single NSE error does not stop the engine for the day.
    """
    now = datetime.now(IST)
    if not is_market_hours(now) or not _before_entry_cutoff(now):
        return
    async with AsyncSessionLocal() as db:
        if not await _engine_active(db):
            return
        p = await svc.get_or_create_portfolio(db)
        try:
            symbols = await scanner.default_universe(DEFAULT_UNIVERSE_LIMIT)
            source = "nse"
        except Exception as exc:
            symbols = await scanner.last_good_universe(db)
            source = "last_good"
            await svc.log_activity(
                db,
                "scanner",
                "UNIVERSE_FALLBACK",
                None,
                {"error": str(exc)[:200], "universe_from": "last_good" if symbols else "none"},
            )
            if not symbols:
                await svc.log_activity(
                    db, "scanner", "SCAN_SKIPPED", None, {"reason": "no universe available"}
                )
                await db.commit()
                return
        scan = await scanner.run_scan(db, symbols)
        entries = await scanner.place_scan_entries(db, p, scan)
        await db.commit()
        log.info("agentic_scan_cycle", universe_source=source, entries=len(entries))


async def job_btst_open() -> None:
    """At the open: place the BTST entries recorded after yesterday's close, at the real open.

    Stop and targets are the ATR levels set after the close, re-anchored to today's open.
    """
    if not is_market_hours(datetime.now(IST)):
        return
    from sqlalchemy import select

    from app.domain.services.agentic_paper import research as rs
    from app.infra.db.agentic_paper_models import AIPredictionORM
    from app.services.agentic_paper_service import Candidate

    async with AsyncSessionLocal() as db:
        if not await _engine_active(db):
            return
        p = await svc.get_or_create_portfolio(db)
        rows = (
            (
                await db.execute(
                    select(AIPredictionORM).where(
                        AIPredictionORM.horizon == "btst",
                        AIPredictionORM.decision == "BUY",
                        AIPredictionORM.target_date == datetime.now(IST).date(),
                    )
                )
            )
            .scalars()
            .all()
        )
        for pred in rows:
            bar = await scanner.nse_bar(pred.symbol)
            quote = await scanner.nse_quote(pred.symbol)
            if bar is None or quote is None or not pred.feature_snapshot:
                await svc.log_activity(db, "execution", "BTST_SKIPPED_NO_DATA", pred.symbol)
                continue
            open_px = float(bar.open)
            levels = rs.trade_levels("BUY", open_px, float(pred.feature_snapshot["atr"]))
            if levels is None:
                continue
            ref = D(str(pred.reference_price))
            await svc.place_entry(
                db,
                p,
                Candidate(
                    symbol=pred.symbol,
                    sector="UNKNOWN",
                    side="BUY",
                    product="CNC",
                    strategy="BTST",
                    entry=D(str(open_px)),
                    stop_loss=D(str(levels.stop)),
                    target1=D(str(levels.target1)),
                    target2=D(str(levels.target2)),
                    quote=quote,
                    idempotency_key=f"btst:{pred.id}",
                    prediction_id=pred.id,
                    model_version=pred.model_version,
                    order_type="BTST_OPEN",
                    reference_close=ref,
                    open_price=bar.open,
                    entry_low=ref * D("0.99"),
                    entry_high=ref * D("1.01"),
                ),
            )
        await db.commit()


async def job_post_market() -> None:
    """After the close: validate the day's data, score past forecasts, record BTST candidates,
    send the daily report."""
    if not is_trading_day(_today()):
        return
    async with AsyncSessionLocal() as db:
        p = await svc.get_or_create_portfolio(db)
        outcomes = await ms.evaluate_outcomes(db)
        btst = await scanner.build_btst_candidates(db)
        await svc.log_activity(db, "scheduler", "BTST_CALLS_RECORDED", detail={"count": len(btst)})
        await svc.log_activity(db, "scheduler", "POST_MARKET", detail=outcomes)
        today = _today()
        rep = await notify.performance_report(db, p.id, today, today)
        subj, body = notify.render_report("daily", rep)
        await notify.enqueue(
            db,
            category="report_daily",
            subject=subj,
            body_html=body,
            dedupe_key=f"report_daily:{today}",
        )
        await db.commit()


async def job_weekly_report() -> None:
    if not is_trading_day(_today()):
        return
    async with AsyncSessionLocal() as db:
        p = await svc.get_or_create_portfolio(db)
        end = _today()
        start = end - timedelta(days=end.weekday())
        rep = await notify.performance_report(db, p.id, start, end)
        subj, body = notify.render_report("weekly", rep)
        await notify.enqueue(
            db,
            category="report_weekly",
            subject=subj,
            body_html=body,
            dedupe_key=f"report_weekly:{end.isocalendar()[:2]}",
        )
        await db.commit()


async def job_monthly_report() -> None:
    async with AsyncSessionLocal() as db:
        p = await svc.get_or_create_portfolio(db)
        first_this = _today().replace(day=1)
        end = first_this - timedelta(days=1)
        start = end.replace(day=1)
        rep = await notify.performance_report(db, p.id, start, end)
        subj, body = notify.render_report("monthly", rep)
        await notify.enqueue(
            db,
            category="report_monthly",
            subject=subj,
            body_html=body,
            dedupe_key=f"report_monthly:{end:%Y-%m}",
        )
        await db.commit()


async def job_research_nightly() -> None:
    """After the close on trading days: refresh two months of history, retrain, and analyze."""
    if not is_trading_day(_today()):
        return
    from app.services import agentic_research_service as rsvc

    async with AsyncSessionLocal() as db:
        await rsvc.start_job(db, "nightly", None, months=2)
        await db.commit()


async def job_flush_email() -> None:
    async with AsyncSessionLocal() as db:
        await notify.flush_queue(db)
        await db.commit()


def register_agentic_jobs(scheduler) -> None:
    """Add the agentic jobs to the existing scheduler. Does nothing unless the flag is on."""
    if not settings.AGENTIC_PAPER_ENABLED:
        return
    tz = "Asia/Kolkata"
    scheduler.add_job(
        job_pre_market,
        CronTrigger(day_of_week="mon-fri", hour=8, minute=45, timezone=tz),
        id="agentic_pre_market",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_exit_check,
        CronTrigger(day_of_week="mon-fri", hour="9-15", minute="*", second=20, timezone=tz),
        id="agentic_exit_check",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_scan_cycle,
        CronTrigger(day_of_week="mon-fri", hour="9-15", minute="*/5", second=45, timezone=tz),
        id="agentic_scan_cycle",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_btst_open,
        CronTrigger(day_of_week="mon-fri", hour=9, minute=20, timezone=tz),
        id="agentic_btst_open",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_post_market,
        CronTrigger(day_of_week="mon-fri", hour=15, minute=40, timezone=tz),
        id="agentic_post_market",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_weekly_report,
        CronTrigger(day_of_week="fri", hour=15, minute=50, timezone=tz),
        id="agentic_weekly_report",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_monthly_report,
        CronTrigger(day=1, hour=9, minute=0, timezone=tz),
        id="agentic_monthly_report",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_research_nightly,
        CronTrigger(day_of_week="mon-fri", hour=16, minute=5, timezone=tz),
        id="agentic_research_nightly",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        job_flush_email,
        CronTrigger(minute="*/2", timezone=tz),
        id="agentic_email_flush",
        replace_existing=True,
        max_instances=1,
    )
