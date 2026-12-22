"""Email queue, trade emails and performance reports for the paper agent.

Every email carries the simulated banner. Sending is asynchronous: callers enqueue, and a
flush job delivers with retries. Each attempt and its error is recorded.
"""

from __future__ import annotations

import html
import uuid
from collections.abc import Awaitable, Callable, Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.infra.db.agentic_paper_models import EmailNotificationORM, PaperTradeORM

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
BANNER = "PAPER TRADE – SIMULATED – NO REAL MONEY"
MAX_ATTEMPTS = 3

Sender = Callable[..., Awaitable[None]]


def _now() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


def _esc(v: object) -> str:
    return html.escape("" if v is None else str(v))


def render_trade_email(fields: Mapping[str, Any]) -> str:
    """The spec's trade-email layout. Unknown fields are shown as '—', never invented."""
    order = [
        "Stock",
        "Direction",
        "AI Score",
        "Probability UP",
        "Probability DOWN",
        "Expected Upside",
        "Expected Downside",
        "Entry",
        "Stop Loss",
        "Target 1",
        "Target 2",
        "Quantity",
        "Investment",
        "Risk",
        "Capital Remaining",
        "Prediction Horizon",
        "Timestamp",
        "Model Version",
    ]
    rows = "".join(
        f"<tr><td style='padding:4px 10px;color:#555'>{_esc(k)}</td>"
        f"<td style='padding:4px 10px'><b>{_esc(fields.get(k, '—'))}</b></td></tr>"
        for k in order
    )
    return (
        f"<div style='font-family:Arial,sans-serif'>"
        f"<p style='background:#fff3cd;padding:8px;font-weight:bold'>{BANNER}</p>"
        f"<table>{rows}</table>"
        f"<p style='color:#777;font-size:12px'>Educational and simulated only. "
        f"This is not investment "
        f"advice and no order was sent to any broker.</p></div>"
    )


async def enqueue(
    db: AsyncSession,
    *,
    category: str,
    subject: str,
    body_html: str,
    dedupe_key: str | None = None,
    recipient: str | None = None,
) -> EmailNotificationORM | None:
    to = recipient or settings.AGENTIC_PAPER_NOTIFY_EMAIL
    if not to:
        log.warning("agentic_email_skipped_no_recipient", category=category)
        return None
    if dedupe_key:
        exists = await db.scalar(
            select(func.count(EmailNotificationORM.id)).where(
                EmailNotificationORM.dedupe_key == dedupe_key
            )
        )
        if exists:
            return None  # the same event never sends twice
    full = body_html if BANNER in body_html else f"<p><b>{BANNER}</b></p>{body_html}"
    row = EmailNotificationORM(
        id=uuid.uuid4(),
        category=category,
        subject=f"[SIMULATED] {subject}"[:200],
        body_html=full,
        recipient=to,
        status="QUEUED",
        attempts=0,
        dedupe_key=dedupe_key,
        created_at=_now(),
    )
    db.add(row)
    await db.flush()
    return row


async def flush_queue(db: AsyncSession, sender: Sender | None = None, limit: int = 50) -> dict:
    """Deliver queued emails. Failures are retried until MAX_ATTEMPTS, then marked FAILED."""
    if sender is None:
        from app.infra.email.client import send_email as default_sender  # noqa: PLC0415

        sender = default_sender
    rows = await db.execute(
        select(EmailNotificationORM)
        .where(EmailNotificationORM.status == "QUEUED")
        .order_by(EmailNotificationORM.created_at)
        .limit(limit)
    )
    sent = failed = 0
    for row in rows.scalars().all():
        row.attempts += 1
        try:
            await sender(to=row.recipient, subject=row.subject, html=row.body_html)
            row.status = "SENT"
            row.sent_at = _now()
            row.last_error = None
            sent += 1
        except Exception as exc:  # delivery errors are recorded, never raised to the scheduler
            row.last_error = str(exc)[:500]
            if row.attempts >= MAX_ATTEMPTS:
                row.status = "FAILED"
                failed += 1
            log.warning("agentic_email_failed", attempts=row.attempts, error=str(exc)[:200])
    await db.flush()
    return {"sent": sent, "failed": failed}


async def performance_report(
    db: AsyncSession, portfolio_id: uuid.UUID, since: date, until: date
) -> dict:
    start = datetime.combine(since, datetime.min.time())
    end = datetime.combine(until + timedelta(days=1), datetime.min.time())
    trades = (
        (
            await db.execute(
                select(PaperTradeORM).where(
                    PaperTradeORM.portfolio_id == portfolio_id,
                    PaperTradeORM.closed_at >= start,
                    PaperTradeORM.closed_at < end,
                )
            )
        )
        .scalars()
        .all()
    )
    nets = [Decimal(str(t.net_pnl)) for t in trades]
    wins = [n for n in nets if n > 0]
    losses = [n for n in nets if n < 0]
    gross_win, gross_loss = sum(wins, Decimal("0")), -sum(losses, Decimal("0"))
    return {
        "period": f"{since.isoformat()} to {until.isoformat()}",
        "closed_trades": len(trades),
        "net_pnl": float(sum(nets, Decimal("0"))),
        "win_rate": round(len(wins) / len(trades) * 100, 2) if trades else None,
        "profit_factor": round(float(gross_win / gross_loss), 2) if gross_loss > 0 else None,
        "average_win": float(sum(wins, Decimal("0")) / len(wins)) if wins else None,
        "average_loss": float(sum(losses, Decimal("0")) / len(losses)) if losses else None,
        "largest_loss": float(min(nets)) if nets else None,
    }


def render_report(kind: str, rep: dict) -> tuple[str, str]:
    subject = f"{kind.title()} paper-trading report: {rep['period']}"
    rows = "".join(
        f"<tr><td style='padding:4px 10px;color:#555'>{_esc(k.replace('_', ' ').title())}</td>"
        f"<td style='padding:4px 10px'><b>{_esc(v if v is not None else '—')}</b></td></tr>"
        for k, v in rep.items()
        if k != "period"
    )
    body = (
        f"<div style='font-family:Arial,sans-serif'><p style='background:#fff3cd;padding:8px;"
        f"font-weight:bold'>{BANNER}</p><p>{_esc(kind.title())} report, {_esc(rep['period'])}</p>"
        f"<table>{rows}</table>"
        f"<p style='color:#777;font-size:12px'>Realized P&amp;L only. Open positions "
        f"are not counted as profit.</p></div>"
    )
    return subject, body
