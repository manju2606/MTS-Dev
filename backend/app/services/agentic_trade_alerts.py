"""Trade emails for the paper agent: calls, fills, stop and target hits, and loss-limit lockouts.

Each email goes through the existing queue (agentic_notifications), with a dedupe key, so a
repeated scan or retry never sends the same event twice. Every email carries the simulated banner.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import agentic_notifications as notify

IST = ZoneInfo("Asia/Kolkata")


def _n(v, digits: int = 2) -> str:
    if v is None:
        return "—"
    return f"{float(v):,.{digits}f}"


def _now_text() -> str:
    return datetime.now(IST).strftime("%d %b %Y %H:%M:%S IST")


def _day() -> str:
    return datetime.now(IST).date().isoformat()


async def alert_call(
    db: AsyncSession,
    *,
    symbol: str,
    side: str,
    score: int | None,
    reference: Decimal | float | None,
    expected_price=None,
    expected_return_pct=None,
    prob_up=None,
    prob_down=None,
    horizon: str,
    model_version: str | None,
    stop=None,
    target1=None,
    target2=None,
    source: str,
) -> None:
    """A new BUY or SELL call. One email per stock and side per day."""
    subject = f"{side} call: {symbol} (AI score {score})"
    fields = {
        "Stock": symbol,
        "Direction": side,
        "AI Score": score,
        "Probability UP": _n(prob_up, 2) if prob_up is not None else "—",
        "Probability DOWN": _n(prob_down, 2) if prob_down is not None else "—",
        "Expected Upside": f"{_n(expected_return_pct)}%"
        if expected_return_pct is not None
        else "—",
        "Expected Downside": "—",
        "Entry": _n(reference),
        "Stop Loss": _n(stop),
        "Target 1": _n(target1),
        "Target 2": _n(target2),
        "Quantity": "—",
        "Investment": "—",
        "Risk": "—",
        "Capital Remaining": "—",
        "Prediction Horizon": f"{horizon} ({source})",
        "Timestamp": _now_text(),
        "Model Version": model_version or "rule-based",
    }
    if expected_price is not None:
        fields["Expected Upside"] = f"{_n(expected_price)} ({_n(expected_return_pct)}%)"
    await notify.enqueue(
        db,
        category="trade_call",
        subject=subject,
        body_html=notify.render_trade_email(fields),
        dedupe_key=f"call:{symbol}:{side}:{_day()}",
    )


async def alert_fill(
    db: AsyncSession,
    *,
    order_id,
    symbol: str,
    side: str,
    strategy: str,
    quantity: int,
    price: Decimal,
    fees: Decimal,
    stop,
    target1,
    target2,
    capital_remaining,
    investment,
    risk,
    score: int | None,
) -> None:
    """A simulated BUY or SELL was filled."""
    subject = f"{side} filled: {symbol} · {strategy} · {quantity} shares @ {_n(price)}"
    fields = {
        "Stock": symbol,
        "Direction": side,
        "AI Score": score,
        "Entry": _n(price),
        "Stop Loss": _n(stop),
        "Target 1": _n(target1),
        "Target 2": _n(target2),
        "Quantity": quantity,
        "Investment": _n(investment),
        "Risk": _n(risk),
        "Capital Remaining": _n(capital_remaining),
        "Prediction Horizon": strategy,
        "Timestamp": _now_text(),
        "Model Version": "rule-based",
    }
    await notify.enqueue(
        db,
        category="trade_fill",
        subject=subject,
        body_html=notify.render_trade_email(fields) + f"<p>Fees: ₹{_n(fees)}</p>",
        dedupe_key=f"fill:{order_id}",
    )


async def alert_exit(
    db: AsyncSession,
    *,
    trade_id,
    symbol: str,
    kind: str,
    quantity: int,
    exit_price: Decimal,
    net_pnl: Decimal,
    strategy: str,
) -> None:
    """A stop or target was hit and a part of the position was closed."""
    label = {"STOP": "Stop loss hit", "TARGET1": "Target 1 hit", "TARGET2": "Target 2 hit"}.get(
        kind, kind
    )
    subject = f"{label}: {symbol} · net P&L ₹{_n(net_pnl)}"
    fields = {
        "Stock": symbol,
        "Direction": "EXIT",
        "Entry": "—",
        "Stop Loss": "—",
        "Quantity": quantity,
        "Capital Remaining": "—",
        "Prediction Horizon": strategy,
        "Timestamp": _now_text(),
        "Model Version": "rule-based",
    }
    body = (
        notify.render_trade_email(fields)
        + f"<p>{label} at ₹{_n(exit_price)}. Net P&amp;L ₹{_n(net_pnl)}.</p>"
    )
    await notify.enqueue(
        db, category="trade_exit", subject=subject, body_html=body, dedupe_key=f"exit:{trade_id}"
    )


async def alert_lockout(db: AsyncSession, *, code: str, message: str) -> None:
    """A loss limit or emergency lockout blocked new entries. One email per lockout per day."""
    subject = f"Trading halted: {code.replace('_', ' ').lower()}"
    body = notify.render_trade_email({"Timestamp": _now_text()}) + f"<p>{message}</p>"
    await notify.enqueue(
        db,
        category="risk_lockout",
        subject=subject,
        body_html=body,
        dedupe_key=f"lockout:{code}:{_day()}",
    )
