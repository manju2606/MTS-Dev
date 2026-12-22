"""Daily summary of the paper agent: what was called, what was eligible, what traded, and why not.

Built only from stored records (scan runs, saved calls, orders, risk events, activity log), so
the same date always gives the same summary. Nothing is estimated or filled in.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.db.agentic_paper_models import (
    AgentActivityLogORM,
    AIPredictionORM,
    PaperOrderORM,
    RiskEventORM,
    ScannerRunORM,
)

TRADEABLE_BUY_SCREENS = ("swing", "intraday_long")
# Which trade type a stock belongs to, by the screen it appears in (first match wins).
SCREEN_TO_TRADE = [
    ("intraday_long", "INTRADAY"),
    ("intraday_short", "INTRADAY"),
    ("swing", "SWING"),
    ("btst", "BTST"),
    ("short", "SHORT"),
    ("long_term", "LONG TERM"),
]
TRADE_TYPES = ["INTRADAY", "SWING", "BTST", "SHORT", "LONG TERM"]


def _trade_type(symbol: str, screens: dict[str, set[str]]) -> str:
    for key, label in SCREEN_TO_TRADE:
        if symbol in screens.get(key, set()):
            return label
    return "NONE"


def _fmt_time(t: datetime) -> str:
    return t.strftime("%H:%M")


def _dedupe_latest(rows: list[AIPredictionORM]) -> dict[tuple[str, str], AIPredictionORM]:
    out: dict[tuple[str, str], AIPredictionORM] = {}
    for r in rows:  # ordered oldest first, so the latest call per stock and side wins
        out[(r.symbol, r.decision)] = r
    return out


async def build_summary(db: AsyncSession, day: date) -> dict:
    start = datetime.combine(day, time.min)
    end = start + timedelta(days=1)

    calls = (
        (
            await db.execute(
                select(AIPredictionORM)
                .where(
                    AIPredictionORM.predicted_at >= start,
                    AIPredictionORM.predicted_at < end,
                    AIPredictionORM.decision.in_(["BUY", "SELL"]),
                    AIPredictionORM.horizon.in_(["scan", "call"]),
                )
                .order_by(AIPredictionORM.predicted_at)
            )
        )
        .scalars()
        .all()
    )
    calls_by_key = _dedupe_latest(list(calls))

    runs = (
        (
            await db.execute(
                select(ScannerRunORM)
                .where(ScannerRunORM.started_at >= start, ScannerRunORM.started_at < end)
                .order_by(ScannerRunORM.started_at)
            )
        )
        .scalars()
        .all()
    )
    acts = (
        (
            await db.execute(
                select(AgentActivityLogORM)
                .where(
                    AgentActivityLogORM.created_at >= start, AgentActivityLogORM.created_at < end
                )
                .order_by(AgentActivityLogORM.created_at)
            )
        )
        .scalars()
        .all()
    )
    orders = (
        (
            await db.execute(
                select(PaperOrderORM).where(
                    PaperOrderORM.created_at >= start, PaperOrderORM.created_at < end
                )
            )
        )
        .scalars()
        .all()
    )
    risks = (
        (
            await db.execute(
                select(RiskEventORM).where(
                    RiskEventORM.created_at >= start, RiskEventORM.created_at < end
                )
            )
        )
        .scalars()
        .all()
    )

    # Screens from the last successful scan of the day: the only place a trade can come from.
    ok_runs = [r for r in runs if r.status == "OK" and r.summary]
    screens: dict[str, set[str]] = {}
    if ok_runs:
        hs = (ok_runs[-1].summary or {}).get("horizon_screens") or {}
        screens = {k: set(v) for k, v in hs.items()}

    pauses = [a for a in acts if a.action in ("CONTROL_PAUSE", "CONTROL_STOP_ALL", "CONTROL_START")]
    order_symbols = {o.symbol for o in orders if o.status in ("FILLED", "PARTIAL")}
    rejected_symbols = {o.symbol for o in orders if o.status == "REJECTED"}

    buys = [c for (sym, side), c in calls_by_key.items() if side == "BUY"]
    sells = [c for (sym, side), c in calls_by_key.items() if side == "SELL"]
    buys.sort(key=lambda c: -(c.ai_score or 0))
    sells.sort(key=lambda c: -(c.ai_score or 0))

    def buy_reason(c: AIPredictionORM) -> str:
        if c.symbol in order_symbols:
            return "traded"
        if c.symbol in rejected_symbols:
            return "order rejected by the risk checks"
        in_screen = [s for s in TRADEABLE_BUY_SCREENS if c.symbol in screens.get(s, set())]
        if in_screen:
            return f"eligible ({' / '.join(in_screen)} screen) but no order filled"
        return "not in the swing or intraday screen, so the engine does not trade it"

    def sell_reason(c: AIPredictionORM) -> str:
        if c.symbol in order_symbols:
            return "traded"
        if c.symbol in screens.get("intraday_short", set()):
            return "eligible (intraday short screen)"
        return "not in the intraday short screen, so the engine does not trade it"

    buy_rows: list[dict[str, Any]] = [
        {
            "symbol": c.symbol,
            "ai_score": c.ai_score,
            "ltp_at_call": c.feature_snapshot.get("ltp_at_call") if c.feature_snapshot else None,
            "reference_price": float(c.reference_price) if c.reference_price is not None else None,
            "time": _fmt_time(c.predicted_at),
            "reason": buy_reason(c),
            "trade_type": _trade_type(c.symbol, screens),
        }
        for c in buys
    ]
    sell_rows: list[dict[str, Any]] = [
        {
            "symbol": c.symbol,
            "ai_score": c.ai_score,
            "ltp_at_call": c.feature_snapshot.get("ltp_at_call") if c.feature_snapshot else None,
            "reference_price": float(c.reference_price) if c.reference_price is not None else None,
            "time": _fmt_time(c.predicted_at),
            "reason": sell_reason(c),
            "trade_type": _trade_type(c.symbol, screens),
        }
        for c in sells
    ]
    eligible = [r["symbol"] for r in buy_rows if r["reason"].startswith(("eligible", "traded"))]

    reasons: list[str] = []
    in_market_scans = [r for r in runs]
    if not in_market_scans:
        failures = [a for a in acts if a.action in ("UNIVERSE_FALLBACK", "SCAN_SKIPPED")]
        if failures:
            reasons.append(
                f"No scan completed: {failures[-1].action.lower().replace('_', ' ')} "
                f"({_fmt_time(failures[-1].created_at)})."
            )
        else:
            reasons.append("No scan ran on this day. The engine was paused or not yet started.")
    if pauses:
        seq = ", ".join(
            f"{a.action.replace('CONTROL_', '').lower()} at {_fmt_time(a.created_at)}"
            for a in pauses
        )
        reasons.append(f"Engine controls: {seq}.")
    no_data = [a for a in acts if a.action == "DATA_UNAVAILABLE"]
    if no_data:
        reasons.append(
            f"{len(no_data)} entr{'y' if len(no_data) == 1 else 'ies'} skipped: no live NSE quote."
        )
    if buys and not order_symbols:
        reasons.append("No BUY call was placed as an order.")
    untradeable_sells = [r for r in sell_rows if not r["reason"].startswith(("eligible", "traded"))]
    if untradeable_sells:
        reasons.append(
            f"{len(untradeable_sells)} SELL call(s) are not in the intraday short screen."
        )
    risk_counts: dict[str, int] = {}
    for risk in risks:
        risk_counts[risk.code] = risk_counts.get(risk.code, 0) + 1
    if risk_counts:
        reasons.append(
            "Risk checks blocked: "
            + ", ".join(f"{k} ({v})" for k, v in sorted(risk_counts.items()))
            + "."
        )

    entered: dict[str, list[str]] = {t: [] for t in TRADE_TYPES}
    for o in orders:
        if o.status in ("FILLED", "PARTIAL"):
            entered.setdefault((o.strategy or "").upper(), []).append(o.symbol)
    by_type: dict[str, dict[str, list[str]]] = {}
    for t in TRADE_TYPES:
        by_type[t] = {
            "buy_calls": [r["symbol"] for r in buy_rows if r["trade_type"] == t],
            "sell_calls": [r["symbol"] for r in sell_rows if r["trade_type"] == t],
            "entered": sorted(set(entered.get(t, []))),
        }

    lines = [f"Summary for {day.strftime('%d %b %Y')} (Asia/Kolkata)."]
    for t in ("INTRADAY", "SWING", "BTST"):
        b = by_type[t]
        entered_txt = ", ".join(b["entered"]) if b["entered"] else "none"
        buy_txt = ", ".join(b["buy_calls"]) or "none"
        sell_txt = ", ".join(b["sell_calls"]) or "none"
        lines.append(f"{t}: BUY {buy_txt}; SELL {sell_txt}; entered: {entered_txt}.")
    if not screens.get("btst"):
        lines.append("BTST: no BTST screen result today.")
    lines.append(
        f"Scans completed: {len(ok_runs)}"
        + (f", last at {_fmt_time(ok_runs[-1].started_at)}." if ok_runs else ".")
    )
    lines.append(f"BUY calls: {len(buy_rows)}. SELL calls: {len(sell_rows)}.")
    for r in buy_rows:
        lines.append(
            f"  BUY {r['symbol']}: AI score {r['ai_score']}, "
            f"LTP {r['ltp_at_call'] or r['reference_price']}, "
            f"at {r['time']}. {r['reason']}."
        )
    for r in sell_rows:
        lines.append(
            f"  SELL {r['symbol']}: AI score {r['ai_score']}, "
            f"LTP {r['ltp_at_call'] or r['reference_price']}, "
            f"at {r['time']}. {r['reason']}."
        )
    lines.append(
        f"Orders placed: {len(order_symbols)} stock(s)."
        if order_symbols
        else "Orders placed: none."
    )
    lines.extend(f"Why: {x}" for x in reasons)

    return {
        "date": day.isoformat(),
        "scans_completed": len(ok_runs),
        "buy_calls": buy_rows,
        "sell_calls": sell_rows,
        "eligible_for_trade": eligible,
        "orders_placed": sorted(order_symbols),
        "reasons": reasons,
        "by_trade_type": by_type,
        "text": "\n".join(lines),
    }
