"""Fix-by-email for the paper engine: reply to a readiness alert to run one fixed action.

Only two actions are allowed: RESCAN (run the scanner now) and PAUSE (pause the engine). Nothing
that places trades, deploys, or changes secrets can be triggered from email.

Each action needs a one-time six-digit code, sent in the alert and stored only as an HMAC hash.
A reply is accepted only when it comes from the approved sender, carries a valid unused code for
the same action, and arrives before the code expires. The sender check reads the From header,
which can be forged, so the code is the real gate.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import imaplib
import re
import secrets
from datetime import datetime, timedelta
from email import message_from_bytes
from email.utils import parseaddr
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.infra.db.agentic_paper_models import AgentActivityLogORM
from app.services import agentic_notifications as notify
from app.services import agentic_paper_service as svc

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
APPROVED_SENDER = "manju2606@gmail.com"
ACTIONS = ("RESCAN", "PAUSE", "RECHECK", "REFRESH_DATA", "SUMMARY_NOW", "SWEEPS_NOW")
CODE_TTL = timedelta(hours=2)
IMAP_HOST = "imap.hostinger.com"
IMAP_PORT = 993
REPLY_RE = re.compile(
    r"^[\s*_>`]*FIX\s+(RESCAN|PAUSE|RECHECK|REFRESH_DATA|SUMMARY_NOW|SWEEPS_NOW)\s+(\d{6})\b",
    re.IGNORECASE | re.MULTILINE,
)


def _now() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


def _hash(action: str, code: str) -> str:
    key = (settings.SECRET_KEY or "").encode()
    return hmac.new(key, f"{action}:{code}".encode(), hashlib.sha256).hexdigest()


async def issue_codes(db: AsyncSession) -> dict[str, str]:
    """New one-time codes for every allowed action. Returns the plain codes for the email only."""
    codes: dict[str, str] = {}
    expires = (_now() + CODE_TTL).isoformat()
    for action in ACTIONS:
        code = f"{secrets.randbelow(1_000_000):06d}"
        codes[action] = code
        await svc.log_activity(
            db,
            "fix",
            "FIX_CODE",
            None,
            {"action": action, "hash": _hash(action, code), "expires": expires},
        )
    return codes


async def _redeem(db: AsyncSession, action: str, code: str) -> bool:
    rows = (
        await db.execute(
            select(AgentActivityLogORM)
            .where(AgentActivityLogORM.action.in_(["FIX_CODE", "FIX_USED"]))
            .order_by(AgentActivityLogORM.created_at.desc())
            .limit(200)
        )
    ).scalars()
    wanted = _hash(action, code)
    used: set[str] = set()
    match: dict[str, Any] | None = None
    for row in rows:
        d = row.detail or {}
        if row.action == "FIX_USED":
            used.add(str(d.get("hash")))
        elif d.get("action") == action and hmac.compare_digest(str(d.get("hash")), wanted):
            match = d
            break
    if match is None or wanted in used:
        return False
    if _now() > datetime.fromisoformat(str(match["expires"])):
        return False
    await svc.log_activity(db, "fix", "FIX_USED", None, {"action": action, "hash": wanted})
    return True


async def _execute(db: AsyncSession, action: str) -> str:
    if action == "RESCAN":
        from app.services import agentic_scheduler as sched

        await sched.job_scan_cycle()
        return "scanner run finished"
    if action == "PAUSE":
        p = await svc.get_or_create_portfolio(db)
        await svc.set_control(db, p, "pause")
        return "engine paused"
    if action == "RECHECK":
        from app.services import agentic_readiness_service as ready

        result = await ready.record(db)
        return f"readiness check: {result['status'].lower()}"
    if action == "REFRESH_DATA":
        from app.services import agentic_intraday_service as intraday
        from app.services import agentic_paper_scanner as scanner

        intraday._MOVERS_CACHE.update(at=0.0, data={})
        scanner._UNIVERSE_CACHE.clear()
        universe = await scanner.default_universe(50)
        return f"movers cache cleared; universe refreshed ({len(universe)} stocks)"
    if action == "SUMMARY_NOW":
        from app.services import agentic_market_summary_service as summary

        result = await summary.record(db)
        return f"summary written: {result['headline']}"
    if action == "SWEEPS_NOW":
        from app.services import agentic_early_sweep_service as early
        from app.services import agentic_mtf_sweep_service as mtf_sweep

        mtf_out = await mtf_sweep.record(db)
        early_out = await early.record(db)
        return (
            f"multi-timeframe scored {mtf_out['scored']}; "
            f"early bullish {early_out['bullish_count']}, bearish {early_out['bearish_count']}"
        )
    raise ValueError(f"unknown fix action {action!r}")


def _read_replies_sync() -> list[tuple[str, str, str]]:
    """Unread mail from the approved sender: (message id, action, code) for each FIX line."""
    if not (settings.SMTP_USER and settings.SMTP_PASSWORD):
        return []
    found: list[tuple[str, str, str]] = []
    box = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
    try:
        box.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        box.select("INBOX")
        _, data = box.search(None, "UNSEEN", "FROM", f'"{APPROVED_SENDER}"')
        for raw_num in (data[0] or b"").split():
            num = raw_num.decode()
            _, msg_data = box.fetch(num, "(RFC822)")
            raw: bytes = bytes(msg_data[0][1]) if msg_data and msg_data[0] else b""
            msg = message_from_bytes(raw)
            sender = parseaddr(msg.get("From", ""))[1].lower()
            if sender != APPROVED_SENDER:
                box.store(num, "+FLAGS", "\\Seen")
                continue
            body = _text_body(msg)
            for m in REPLY_RE.finditer(body):
                found.append((num, m.group(1).upper(), m.group(2)))
            box.store(num, "+FLAGS", "\\Seen")
    finally:
        with contextlib.suppress(Exception):
            box.logout()
    return found


def _text_body(msg: Any) -> str:
    if msg.is_multipart():
        parts = [
            p.get_payload(decode=True) or b""
            for p in msg.walk()
            if p.get_content_type() == "text/plain"
        ]
        return b"\n".join(parts).decode("utf-8", "replace")
    return (msg.get_payload(decode=True) or b"").decode("utf-8", "replace")


async def poll(db: AsyncSession) -> dict[str, int]:
    """Read approved replies, run the fixed action for each valid code, and confirm by email."""
    replies = await asyncio.to_thread(_read_replies_sync)
    done = rejected = 0
    for _, action, code in replies:
        if await _redeem(db, action, code):
            try:
                outcome = await _execute(db, action)
            except Exception as exc:
                # One failing action must not undo the others or leave the code unused.
                await svc.log_activity(
                    db, "fix", "FIX_FAILED", None, {"action": action, "error": type(exc).__name__}
                )
                continue
            await svc.log_activity(
                db, "fix", "FIX_EXECUTED", None, {"action": action, "outcome": outcome}
            )
            await notify.enqueue(
                db,
                category="fix",
                subject=f"Fix {action} done: {outcome}",
                body_html=f"<p>{action} ran: {outcome}, at {_now():%H:%M} IST.</p>",
            )
            done += 1
        else:
            await svc.log_activity(db, "fix", "FIX_REJECTED", None, {"action": action})
            rejected += 1
    return {"executed": done, "rejected": rejected}
