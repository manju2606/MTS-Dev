"""Scheduled jobs for the agentic paper engine (IST). Registered only when the feature flag is on.

Every job is a no-op on non-trading days and while the engine is paused or in emergency stop.
Each job opens its own database session and records its outcome in the activity log.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal as D
from zoneinfo import ZoneInfo

import structlog
from apscheduler.triggers.cron import CronTrigger

from app.core.config import settings
from app.domain.services.agentic_paper.calendar import is_market_hours, is_trading_day
from app.domain.services.agentic_paper.exits import Bar
from app.infra.db.session import AsyncSessionLocal
from app.services import agentic_insights_service as insights
from app.services import agentic_intraday_service as intraday_svc
from app.services import agentic_model_service as ms
from app.services import agentic_notifications as notify
from app.services import agentic_paper_scanner as scanner
from app.services import agentic_paper_service as svc
from app.services import agentic_regime_service as regime_svc

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
DEFAULT_UNIVERSE_LIMIT = 50


def _today() -> date:
    return datetime.now(IST).date()


async def _engine_active(db) -> bool:
    p = await svc.get_or_create_portfolio(db)
    return not (p.paused or p.emergency_stop)


async def job_regime() -> None:
    """Before the open: classify the market regime from daily index bars and store it."""
    if not is_trading_day(_today()):
        return
    async with AsyncSessionLocal() as db:
        out = await regime_svc.refresh(db)
        latest = out["latest"] or {}
        await svc.log_activity(
            db,
            "regime",
            "REGIME_CLASSIFIED",
            None,
            {
                "days_stored": out["days_stored"],
                "trend": latest.get("trend"),
                "volatility": latest.get("volatility"),
                "confidence": latest.get("confidence"),
            },
        )
        await db.commit()


async def job_daily_forecast_refresh() -> None:
    """Before the post-market BTST step: refresh today's daily forecasts.

    The BTST gate only accepts a forecast from the same trading day, so without this refresh
    every BTST candidate is blocked. A missing champion raises and is recorded as FAILED.
    """
    if not is_trading_day(_today()):
        return
    from app.services import agentic_model_service as ms

    async with AsyncSessionLocal() as db:
        symbols = await scanner.last_good_universe(db) or []
        if not symbols:
            await svc.log_activity(
                db,
                "scheduler",
                "FORECAST_REFRESH_SKIPPED",
                None,
                {"reason": "no universe available"},
            )
            await db.commit()
            return
        rows = await ms.record_forecasts(db, "daily", symbols)
        written = sum(1 for r in rows if r.get("status") != "NO_DATA")
        await svc.log_activity(
            db,
            "scheduler",
            "FORECAST_REFRESHED",
            None,
            {"symbols": len(symbols), "written": written},
        )
        await db.commit()
        log.info("agentic_forecast_refresh", symbols=len(symbols), written=written)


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
        cfg = await insights.effective_config(db)
        exits = await svc.process_exits(db, p, await _open_bars(db, p), cfg=cfg)
        await db.commit()
        if exits:
            log.info("agentic_exit_check", exits=len(exits))


INTRADAY_UNIVERSE_LIMIT = 30


async def job_mtf_sweep() -> None:
    """Hourly at :40 in the session: score the universe on several timeframes, keep top 3."""
    if not is_trading_day(_today()):
        return
    from app.services import agentic_mtf_sweep_service as sweep_svc

    async with AsyncSessionLocal() as db:
        result = await sweep_svc.record(db)
        await db.commit()
        log.info(
            "agentic_mtf_sweep",
            scored=result["scored"],
            not_finished=result["not_finished"],
            seconds=result["seconds"],
        )


async def job_fix_poll() -> None:
    """Every 5 minutes, 08:00-17:00 IST on trading days: run fixes from approved replies."""
    if not is_trading_day(_today()):
        return
    from app.services import agentic_fix_service as fix

    try:
        async with AsyncSessionLocal() as db:
            out = await fix.poll(db)
            await db.commit()
        if out["executed"] or out["rejected"]:
            log.info("agentic_fix_poll", **out)
    except Exception as exc:
        log.error("agentic_fix_poll.failed", error=type(exc).__name__)


async def job_readiness() -> None:
    """Every 15 minutes, 08:00-16:45 IST on trading days: can the engine trade, and if not, why."""
    if not is_trading_day(_today()):
        return
    from app.services import agentic_readiness_service as ready_svc

    try:
        async with AsyncSessionLocal() as db:
            result = await ready_svc.record(db)
            await db.commit()
        log.info("agentic_readiness", status=result["status"], failing=result["failing"])
    except Exception as exc:
        # The database or the queue is down, so the normal path cannot send the alert.
        log.error("agentic_readiness.crashed", error=type(exc).__name__)
        if settings.AGENTIC_PAPER_NOTIFY_EMAIL:
            from app.infra.email.client import send_email

            await send_email(
                to=settings.AGENTIC_PAPER_NOTIFY_EMAIL,
                subject="NOT READY for trading: readiness check could not run",
                html=(
                    "<p>The readiness check failed to run at "
                    f"{datetime.now(IST).strftime('%H:%M')} IST ({type(exc).__name__}). "
                    "Trading status is unknown until it runs again.</p>"
                ),
                priority=True,
            )


async def job_early_sweep() -> None:
    """Hourly at :50 in the session: early-opportunity bullish and bearish lists, ranked."""
    if not is_trading_day(_today()):
        return
    from app.services import agentic_early_sweep_service as early_svc

    async with AsyncSessionLocal() as db:
        result = await early_svc.record(db)
        await db.commit()
        log.info(
            "agentic_early_sweep",
            scored=result["scored"],
            bullish=result["bullish_count"],
            bearish=result["bearish_count"],
            seconds=result["seconds"],
        )


async def job_market_summary() -> None:
    """Every hour, 09:00 to 16:00 IST on trading days: market summary for the Intelligence tab."""
    if not is_trading_day(_today()):
        return
    from app.services import agentic_market_summary_service as summary_svc

    async with AsyncSessionLocal() as db:
        summary = await summary_svc.record(db)
        await db.commit()
        log.info("agentic_market_summary", points=len(summary["points"]))


async def job_intraday_scan() -> None:
    """Every 5 minutes during the entry window: intraday signals on closed 5-minute candles."""
    now = datetime.now(IST)
    if not is_market_hours(now) or not _before_entry_cutoff(now):
        return
    timings: dict[str, float] = {}
    t0 = time.monotonic()
    try:
        await _intraday_cycle(timings)
    finally:
        # Stored even when the job is cancelled at its time limit, so a slow stage stays visible.
        timings["total"] = round(time.monotonic() - t0, 2)
        log.info("agentic_intraday_timing", **timings)
        await _store_timing("INTRADAY_TIMING", timings)


async def _intraday_cycle(timings: dict[str, float]) -> None:
    async with AsyncSessionLocal() as db:
        if not await _engine_active(db):
            return
        p = await svc.get_or_create_portfolio(db)
        # Shortlist of today's movers, with NSE's last prices; the wider universe only as fallback.
        t = time.monotonic()
        prices = await intraday_svc.live_shortlist_prices()
        symbols = list(prices)
        if not symbols:
            try:
                symbols = await scanner.default_universe(INTRADAY_UNIVERSE_LIMIT)
            except Exception:
                symbols = await scanner.last_good_universe(db) or []
            prices = {}
        timings["shortlist"] = round(time.monotonic() - t, 2)
        if not symbols:
            return
        results = await intraday_svc.intraday_entries(
            db, p, symbols[:INTRADAY_UNIVERSE_LIMIT], timings=timings, prices=prices
        )
        await db.commit()
        log.info("agentic_intraday_scan", symbols=len(symbols), evaluated=len(results))


async def _store_timing(action: str, timings: dict[str, float]) -> None:
    """Write stage timings to the activity log, in a session of their own."""
    try:
        async with AsyncSessionLocal() as db:
            await svc.log_activity(db, "scanner", action, None, dict(timings))
            await db.commit()
    except Exception as exc:  # the timing record must never break the job
        log.warning("agentic_timing_not_stored", action=action, error=str(exc)[:160])


async def job_scan_cycle() -> None:
    """Every 5 minutes during the session: score the universe and place new entries.

    If NSE cannot supply the top-traded list, the last successful universe is reused and the
    failure is recorded, so a single NSE error does not stop the engine for the day.
    """
    now = datetime.now(IST)
    if not is_market_hours(now) or not _before_entry_cutoff(now):
        return
    timings: dict[str, float] = {}
    t0 = time.monotonic()
    try:
        await _scan_cycle(timings)
    finally:
        # Logged even when the job is cancelled at its time limit, so a slow stage is visible.
        timings["total"] = round(time.monotonic() - t0, 2)
        log.info("agentic_scan_timing", **timings)
        await _store_scan_timing(timings)


async def _store_scan_timing(timings: dict[str, float]) -> None:
    """Write the stage timings to the activity log, in a session of their own."""
    try:
        async with AsyncSessionLocal() as db:
            await svc.log_activity(db, "scanner", "SCAN_TIMING", None, dict(timings))
            await db.commit()
    except Exception as exc:  # the timing record must never break the job
        log.warning("agentic_scan_timing_not_stored", error=str(exc)[:160])


async def _scan_cycle(timings: dict[str, float]) -> None:
    async with AsyncSessionLocal() as db:
        if not await _engine_active(db):
            return
        p = await svc.get_or_create_portfolio(db)
        t = time.monotonic()
        try:
            symbols = await scanner.default_universe(DEFAULT_UNIVERSE_LIMIT)
            timings["universe"] = round(time.monotonic() - t, 2)
            source = "nse"
        except Exception as exc:
            symbols = await scanner.last_good_universe(db) or []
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
        cfg = await insights.effective_config(db)
        t = time.monotonic()
        scan = await scanner.run_scan(db, symbols, cfg=cfg)
        timings["scan"] = round(time.monotonic() - t, 2)
        t = time.monotonic()
        entries = await scanner.place_scan_entries(db, p, scan, cfg=cfg)
        timings["entries"] = round(time.monotonic() - t, 2)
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
        cfg = await insights.effective_config(db)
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
                cfg=cfg,
            )
        await db.commit()


async def _record_btst_calls() -> None:
    """Record today's eligible BTST calls and resolve earlier ones. Runs after the daily report and
    never raises, so it cannot hold up the report."""
    from app.services import agentic_btst_calls_service as calls
    from app.services import agentic_btst_intel_service as bi

    today = _today()
    try:
        async with AsyncSessionLocal() as db:
            snap = await bi.snapshot(db, with_quotes=False)
            recorded = await calls.record_calls(db, snap["candidates"], today)
            from app.services import agentic_swing_intel_service as swing_svc

            swing_snap = await swing_svc.snapshot(db)
            swing_recorded = await calls.record_swing_calls(db, swing_snap["candidates"], today)
            resolved = await calls.resolve_open(db, today)
            await svc.log_activity(
                db,
                "scheduler",
                "BTST_CALLS_BOOK",
                detail={"recorded": recorded, "swing_recorded": swing_recorded, **resolved},
            )
            await db.commit()
    except Exception as exc:
        log.warning("btst_calls_book_failed", error=str(exc)[:300])


async def job_post_market() -> None:
    """After the close: validate the day's data, score past forecasts, record BTST candidates,
    send the daily report."""
    if not is_trading_day(_today()):
        return
    async with AsyncSessionLocal() as db:
        p = await svc.get_or_create_portfolio(db)
        outcomes = await ms.evaluate_outcomes(db)
        cfg = await insights.effective_config(db)
        btst = await scanner.build_btst_candidates(db, cfg=cfg)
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
    await _record_btst_calls()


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


# ── Agent registry: one entry per scheduled job, shared by the scheduler and the status page ──


def _market_gate() -> tuple[bool, str]:
    now = datetime.now(IST)
    return is_market_hours(now), "outside market hours (09:15-15:30 IST, trading days)"


def _trading_day_gate() -> tuple[bool, str]:
    return is_trading_day(datetime.now(IST).date()), "not a trading day"


def _always_gate() -> tuple[bool, str]:
    return True, ""


AGENT_JOBS: list[dict] = [
    {
        "id": "agentic_regime",
        "label": "Market regime (from index bars)",
        "schedule": "Mon-Fri 08:50",
        "func": lambda: job_regime(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="mon-fri", hour=8, minute=50),
    },
    {
        "id": "agentic_forecast_refresh",
        "label": "Daily forecast refresh (before post-market BTST)",
        "schedule": "Mon-Fri 15:20",
        "func": lambda: job_daily_forecast_refresh(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="mon-fri", hour=15, minute=20),
    },
    {
        "id": "agentic_pre_market",
        "label": "Pre-market check",
        "schedule": "Mon-Fri 08:45",
        "func": lambda: job_pre_market(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="mon-fri", hour=8, minute=45),
    },
    {
        "id": "agentic_exit_check",
        "label": "Exit and stop check",
        "schedule": "Every minute, 09:15-15:30",
        "func": lambda: job_exit_check(),
        "gate": _market_gate,
        "trigger": dict(day_of_week="mon-fri", hour="9-15", minute="*", second=20),
    },
    {
        "id": "agentic_intraday_scan",
        "label": "Intraday signals (5-minute candles)",
        "schedule": "Every 5 minutes, 09:15-15:15",
        "func": lambda: job_intraday_scan(),
        "gate": _market_gate,
        "trigger": dict(day_of_week="mon-fri", hour="9-15", minute="*/5", second=10),
    },
    {
        "id": "agentic_mtf_sweep",
        "label": "Multi-timeframe sweep (top 3)",
        "schedule": "Hourly at :40, 10:40-15:40 on trading days",
        "func": lambda: job_mtf_sweep(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="mon-fri", hour="10-15", minute=40, second=0),
    },
    {
        "id": "agentic_fix_poll",
        "label": "Fix replies from email (5-minute check)",
        "schedule": "Every 5 minutes, 08:00-17:00 on trading days",
        "func": lambda: job_fix_poll(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="mon-fri", hour="8-16", minute="*/5", second=25),
    },
    {
        "id": "agentic_readiness",
        "label": "Trade readiness check (emails on problems)",
        "schedule": "Every 15 minutes, 08:00-16:45 on trading days",
        "func": lambda: job_readiness(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="mon-fri", hour="8-16", minute="*/15", second=40),
    },
    {
        "id": "agentic_early_sweep",
        "label": "Early opportunity sweep (bullish and bearish)",
        "schedule": "Hourly at :50, 10:50-15:50 on trading days",
        "func": lambda: job_early_sweep(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="mon-fri", hour="10-15", minute=50, second=0),
    },
    {
        "id": "agentic_market_summary",
        "label": "Market summary (hourly)",
        "schedule": "Every hour, 09:00-16:00 on trading days",
        "func": lambda: job_market_summary(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="mon-fri", hour="9-16", minute=0, second=5),
    },
    {
        "id": "agentic_scan_cycle",
        "label": "Scanner and entries",
        "schedule": "Every 5 minutes, 09:15-15:15",
        "func": lambda: job_scan_cycle(),
        "gate": _market_gate,
        "trigger": dict(day_of_week="mon-fri", hour="9-15", minute="*/5", second=45),
    },
    {
        "id": "agentic_btst_open",
        "label": "BTST entries at the open",
        "schedule": "Mon-Fri 09:20",
        "func": lambda: job_btst_open(),
        "gate": _market_gate,
        "trigger": dict(day_of_week="mon-fri", hour=9, minute=20),
    },
    {
        "id": "agentic_post_market",
        "label": "Post-market: BTST calls, outcomes, daily report",
        "schedule": "Mon-Fri 15:40",
        "func": lambda: job_post_market(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="mon-fri", hour=15, minute=40),
    },
    {
        "id": "agentic_weekly_report",
        "label": "Weekly report",
        "schedule": "Fri 15:50",
        "func": lambda: job_weekly_report(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="fri", hour=15, minute=50),
    },
    {
        "id": "agentic_monthly_report",
        "label": "Monthly report",
        "schedule": "1st of month 09:00",
        "func": lambda: job_monthly_report(),
        "gate": _always_gate,
        "trigger": dict(day=1, hour=9, minute=0),
    },
    {
        "id": "agentic_research_nightly",
        "label": "Nightly research refresh",
        "schedule": "Mon-Fri 16:05",
        "func": lambda: job_research_nightly(),
        "gate": _trading_day_gate,
        "trigger": dict(day_of_week="mon-fri", hour=16, minute=5),
    },
    {
        "id": "agentic_email_flush",
        "label": "Email sender",
        "schedule": "Every 2 minutes",
        "func": lambda: job_flush_email(),
        "gate": _always_gate,
        "trigger": dict(minute="*/2"),
    },
]


async def _record_run(job_id: str, started: datetime, status: str, detail: str) -> None:
    from app.infra.db.agentic_paper_models import AgentJobRunORM

    async with AsyncSessionLocal() as db:
        db.add(
            AgentJobRunORM(
                id=uuid.uuid4(),
                job_id=job_id,
                started_at=started,
                finished_at=datetime.now(IST).replace(tzinfo=None),
                status=status,
                detail=detail[:500] if detail else None,
            )
        )
        await db.commit()


# A run that hangs (for example on an external call with no timeout) must not hold its job slot.
# The scheduler runs one instance per job, so a hung run would silently skip every later slot.
JOB_TIMEOUT_SECONDS = 300


def _recorded(spec: dict):
    """Wrap a job so every run leaves a row: OK, SKIPPED (with reason), or FAILED (with error)."""

    async def run() -> None:
        started = datetime.now(IST).replace(tzinfo=None)
        ok, reason = spec["gate"]()
        if not ok:
            await _record_run(spec["id"], started, "SKIPPED", reason)
            return
        try:
            await asyncio.wait_for(spec["func"](), timeout=JOB_TIMEOUT_SECONDS)
            await _record_run(spec["id"], started, "OK", "ran")
        except Exception as exc:
            log.error("agentic_job_failed", job=spec["id"], error=str(exc)[:200])
            await _record_run(
                spec["id"], started, "FAILED", f"{type(exc).__name__}: {str(exc)[:300]}"
            )

    run.__name__ = spec["id"]
    return run


def register_agentic_jobs(scheduler) -> None:
    """Add the agentic jobs to the existing scheduler. Does nothing unless the flag is on."""
    if not settings.AGENTIC_PAPER_ENABLED:
        return
    for spec in AGENT_JOBS:
        scheduler.add_job(
            _recorded(spec),
            CronTrigger(timezone="Asia/Kolkata", **spec["trigger"]),
            id=spec["id"],
            replace_existing=True,
            max_instances=1,
            # The server is shared and sometimes busy: a run due a little late still happens,
            # and missed runs collapse into one instead of being dropped.
            misfire_grace_time=120,
            coalesce=True,
        )
