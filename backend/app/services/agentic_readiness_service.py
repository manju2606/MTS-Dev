"""Trade-readiness check for the agentic paper engine.

Answers one question: can the engine trade right now, and if not, what is broken. Each run checks
the database, the engine state, NSE, Yahoo, the scanner, the intraday data, the movers feed and the
hourly summary. The result goes to the activity log. When something is not ready, an email is
queued (once per distinct problem per day). If the database itself is down, the email is sent
directly, because the queue lives in the database.

Read-only: it changes no positions, orders or settings.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.domain.services.agentic_paper.calendar import is_market_hours
from app.infra.db.agentic_paper_models import AgentActivityLogORM
from app.services import agentic_notifications as notify
from app.services import agentic_paper_service as svc

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
FRESH = timedelta(minutes=15)
CHECK_TIMEOUT_SECONDS = 40.0


def _now() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


async def _latest(db: AsyncSession, action: str) -> AgentActivityLogORM | None:
    return (
        await db.execute(
            select(AgentActivityLogORM)
            .where(AgentActivityLogORM.action == action)
            .order_by(AgentActivityLogORM.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


def _check(cid: str, label: str, ok: bool, detail: str) -> dict[str, Any]:
    return {"id": cid, "label": label, "ok": ok, "detail": detail}


async def run_checks(db: AsyncSession) -> dict[str, Any]:
    from app.infra.nse_mcp.client import cmmkt_client
    from app.services import agentic_intraday_service as intraday

    now = datetime.now(IST)
    market_open = is_market_hours(now)
    checks: list[dict[str, Any]] = []

    # 1. Database
    t0 = asyncio.get_running_loop().time()
    try:
        await asyncio.wait_for(db.execute(text("select 1")), CHECK_TIMEOUT_SECONDS)
        ms = round((asyncio.get_running_loop().time() - t0) * 1000)
        checks.append(_check("database", "Database", True, f"answering in {ms} ms"))
    except Exception as exc:
        checks.append(_check("database", "Database", False, f"{type(exc).__name__}: {exc}"[:200]))
        return {
            "at": now.isoformat(timespec="minutes"),
            "market_open": market_open,
            "checks": checks,
        }

    # 2. Engine state
    p = await svc.get_or_create_portfolio(db)
    if p.emergency_stop:
        checks.append(_check("engine", "Engine state", False, "emergency stop is on"))
    elif p.paused:
        checks.append(_check("engine", "Engine state", False, "engine is paused"))
    else:
        checks.append(_check("engine", "Engine state", True, "active"))

    # 3. NSE market data
    try:
        await asyncio.wait_for(
            cmmkt_client.call_tool("cm_get_data_status", {}), CHECK_TIMEOUT_SECONDS
        )
        checks.append(_check("nse", "NSE market data", True, "answering"))
    except Exception as exc:
        checks.append(_check("nse", "NSE market data", False, f"{type(exc).__name__}"))

    # 4. Yahoo price history (intraday bars)
    try:
        bars = await asyncio.wait_for(
            asyncio.to_thread(intraday._fetch_many_sync, ["RELIANCE", "TCS", "INFY"]),
            CHECK_TIMEOUT_SECONDS,
        )
        n = sum(1 for v in bars.values() if v)
        checks.append(
            _check("yahoo", "Yahoo price bars", n > 0, f"{n} of 3 test stocks returned bars")
        )
    except Exception as exc:
        checks.append(_check("yahoo", "Yahoo price bars", False, f"{type(exc).__name__}"))

    if market_open:
        # 5. Scanner ran recently
        row = await _latest(db, "SCAN_COMPLETED")
        fresh = row is not None and _now() - row.created_at <= FRESH
        checks.append(
            _check(
                "scanner",
                "Scanner",
                fresh,
                "last run " + row.created_at.strftime("%H:%M") if row else "no run recorded",
            )
        )

        # 6. Intraday data reached the evaluation
        row = await _latest(db, "INTRADAY_TIMING")
        bulk = float((row.detail or {}).get("bulk_symbols", 0)) if row else 0.0
        fresh = row is not None and _now() - row.created_at <= FRESH
        checks.append(
            _check(
                "intraday_data",
                "Intraday price data",
                fresh and bulk > 0,
                f"{int(bulk)} stocks with bars in the last scan" if row else "no scan recorded",
            )
        )

        # 7. Movers feed (NSE, with bhavcopy fallback)
        movers = await intraday._live_movers()
        checks.append(
            _check(
                "movers",
                "Movers feed (shortlist source)",
                bool(movers),
                f"{len(movers)} stocks" if movers else "empty: no shortlist this run",
            )
        )

        # 8. Hourly market summary
        row = await _latest(db, "MARKET_SUMMARY")
        if now.hour >= 9:
            fresh = row is not None and _now() - row.created_at <= timedelta(hours=1, minutes=15)
            checks.append(
                _check(
                    "summary",
                    "Hourly market summary",
                    fresh,
                    "last at " + row.created_at.strftime("%H:%M") if row else "none recorded",
                )
            )

    return {"at": now.isoformat(timespec="minutes"), "market_open": market_open, "checks": checks}


async def record(db: AsyncSession) -> dict[str, Any]:
    result = await run_checks(db)
    failing = [c for c in result["checks"] if not c["ok"]]
    result["status"] = "NOT READY" if failing else "READY"
    result["failing"] = [c["id"] for c in failing]
    await svc.log_activity(db, "readiness", "READINESS", None, result)
    await _notify(db, result, failing)
    return result


def _html(
    result: dict[str, Any], failing: list[dict[str, Any]], codes: dict[str, str] | None = None
) -> str:
    rows = "".join(
        f"<tr><td style='padding:4px 10px'>{'OK' if c['ok'] else 'FAILED'}</td>"
        f"<td style='padding:4px 10px'>{c['label']}</td>"
        f"<td style='padding:4px 10px'>{c['detail']}</td></tr>"
        for c in result["checks"]
    )
    intro = (
        f"<p><b>Not ready for trading</b> at {result['at']} IST: "
        + ", ".join(c["label"] for c in failing)
        + "</p>"
        if failing
        else f"<p><b>Ready for trading</b> at {result['at']} IST.</p>"
    )
    return (
        "<div style='font-family:Arial,sans-serif'>"
        + intro
        + "<table style='border-collapse:collapse' border='1' cellpadding='0'>"
        + rows
        + "</table>"
        + _reply_block(codes)
        + "</div>"
    )


def _reply_block(codes: dict[str, str] | None) -> str:
    if not codes:
        return ""
    lines = "".join(
        f"<li>Reply with <b>FIX {a} {c}</b> to {_describe(a)}</li>" for a, c in codes.items()
    )
    return (
        "<p><b>Fix by reply</b> (reply from manju2606@gmail.com; codes expire in 2 hours):</p>"
        f"<ul>{lines}</ul>"
    )


def _describe(action: str) -> str:
    return {
        "RESCAN": "run the scanner now",
        "PAUSE": "pause the engine",
        "RECHECK": "run the readiness check now",
        "REFRESH_DATA": "refresh the movers and universe lists",
        "SUMMARY_NOW": "write the market summary now",
        "SWEEPS_NOW": "run the multi-timeframe and early-opportunity sweeps now",
    }.get(action, action)


async def _notify(db: AsyncSession, result: dict[str, Any], failing: list[dict[str, Any]]) -> None:
    today = _now().date().isoformat()
    to = settings.AGENTIC_PAPER_NOTIFY_EMAIL
    if failing:
        subject = "NOT READY for trading: " + ", ".join(c["label"] for c in failing)
        key = f"readiness-fail:{today}:{','.join(sorted(result['failing']))}"
    else:
        # One "ready" email per day, at the first check of the session.
        if _now().hour != 9:
            return
        subject = "READY for trading (daily check)"
        key = f"readiness-ready:{today}"
    codes = None
    if failing:
        from app.services import agentic_fix_service as fix

        codes = await fix.issue_codes(db)
    html = _html(result, failing, codes)
    try:
        await notify.enqueue(
            db, category="readiness", subject=subject, body_html=html, dedupe_key=key
        )
    except Exception as exc:
        log.error("readiness.enqueue_failed", error=type(exc).__name__)
        if to:
            from app.infra.email.client import send_email

            await send_email(to=to, subject=subject, html=html, priority=True)
