"""BTST call book: record eligible BTST-intel calls after the close, resolve them on the next
session, and report history by day, week, month and year.

Levels are absolute prices set from the call close: stop 1 ATR below, target 2 ATR above. A call is
resolved on the next session with the validation's rules: a stop or target touch exits at that
level (a gap through the level fills at the open), otherwise exit at that session's close.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.db.agentic_paper_models import BtstCallORM
from app.infra.nse_mcp.client import cmmkt_client
from app.services import agentic_model_service as ms

STOP_ATR = 1.0
TARGET_ATR = 2.0
QUOTE_TIMEOUT_SECONDS = 10.0
MAX_QUOTES = 20
PERIOD_DAYS = {"day": 0, "week": 7, "month": 30, "year": 365}


@dataclass(frozen=True)
class Resolution:
    status: str  # STOP | TARGET | TIME
    exit_price: float


def levels(close: float, atr: float) -> dict[str, float]:
    target = close + TARGET_ATR * atr
    return {
        "stop": close - STOP_ATR * atr,
        "target": target,
        "target_pct": (target - close) / close * 100,
    }


def resolve_next_session(
    call_price: float, stop: float, target: float, bar: tuple[float, float, float, float]
) -> Resolution:
    """bar = (open, high, low, close) of the session after the call."""
    open_, high, low, close = bar
    if low <= stop:
        return Resolution("STOP", min(open_, stop))
    if high >= target:
        return Resolution("TARGET", max(open_, target))
    return Resolution("TIME", close)


def return_pct(call_price: float, exit_price: float) -> float:
    return (exit_price / call_price - 1) * 100


def window_start(period: str, today: date) -> date:
    if period not in PERIOD_DAYS:
        raise ValueError(f"unknown period: {period}")
    return today if period == "day" else today - timedelta(days=PERIOD_DAYS[period])


async def record_calls(db: AsyncSession, candidates: list[dict[str, Any]], call_date: date) -> int:
    """Store each eligible candidate once per symbol per day. Returns the number inserted."""
    inserted = 0
    for c in candidates:
        if not c.get("eligible") or c.get("status") != "ok" or c.get("score") is None:
            continue
        close = (c.get("evidence") or {}).get("close")
        atr = (c.get("evidence") or {}).get("atr14")
        if close is None or atr is None or atr <= 0:
            continue
        lv = levels(float(close), float(atr))
        stmt = (
            pg_insert(BtstCallORM)
            .values(
                id=uuid.uuid4(),
                symbol=c["symbol"],
                call_date=call_date,
                call_price=Decimal(str(round(float(close), 4))),
                stop=Decimal(str(round(lv["stop"], 4))),
                target=Decimal(str(round(lv["target"], 4))),
                target_pct=Decimal(str(round(lv["target_pct"], 4))),
                target_days=1,
                score=int(c["score"]),
                factors=c.get("factors"),
                status="OPEN",
            )
            .on_conflict_do_nothing(constraint="uq_btst_calls_symbol_day")
        )
        result = await db.execute(stmt)
        inserted += int(getattr(result, "rowcount", 0) or 0)
    await db.flush()
    return inserted


async def resolve_open(db: AsyncSession, today: date) -> dict[str, int]:
    """Resolve open calls whose next session is in the stored history."""
    rows = (
        (
            await db.execute(
                select(BtstCallORM).where(
                    BtstCallORM.status == "OPEN", BtstCallORM.call_date < today
                )
            )
        )
        .scalars()
        .all()
    )
    resolved = waiting = 0
    for call in rows:
        hist = await ms.load_history(db, call.symbol)
        after = hist[hist.index.date > call.call_date] if not hist.empty else hist
        if after.empty:
            waiting += 1
            continue
        bar = after.iloc[0]
        res = resolve_next_session(
            float(call.call_price),
            float(call.stop),
            float(call.target),
            (float(bar["open"]), float(bar["high"]), float(bar["low"]), float(bar["close"])),
        )
        call.status = res.status
        call.exit_date = after.index[0].date()
        call.exit_price = Decimal(str(round(res.exit_price, 4)))
        call.return_pct = Decimal(str(round(return_pct(float(call.call_price), res.exit_price), 4)))
        resolved += 1
    await db.flush()
    return {"resolved": resolved, "waiting": waiting}


async def history(db: AsyncSession, period: str, today: date) -> dict[str, Any]:
    start = window_start(period, today)
    rows = (
        (
            await db.execute(
                select(BtstCallORM)
                .where(BtstCallORM.call_date >= start, BtstCallORM.call_date <= today)
                .order_by(BtstCallORM.call_date.desc(), BtstCallORM.symbol)
            )
        )
        .scalars()
        .all()
    )
    closed = [r for r in rows if r.status != "OPEN" and r.return_pct is not None]
    rets = [float(r.return_pct) for r in closed if r.return_pct is not None]
    wins = [x for x in rets if x > 0]
    avg = sum(rets) / len(rets) if rets else None
    return {
        "period": period,
        "from": start.isoformat(),
        "to": today.isoformat(),
        "summary": {
            "calls": len(rows),
            "open": len(rows) - len(closed),
            "closed": len(closed),
            "target": sum(1 for r in closed if r.status == "TARGET"),
            "stop": sum(1 for r in closed if r.status == "STOP"),
            "time": sum(1 for r in closed if r.status == "TIME"),
            "win_rate_pct": round(len(wins) / len(rets) * 100, 1) if rets else None,
            "avg_return_pct": round(avg, 2) if avg is not None else None,
        },
        "calls": [
            {
                "symbol": r.symbol,
                "call_date": r.call_date.isoformat(),
                "call_price": float(r.call_price),
                "stop": float(r.stop),
                "target": float(r.target),
                "target_pct": float(r.target_pct),
                "target_days": r.target_days,
                "score": r.score,
                "status": r.status,
                "exit_date": r.exit_date.isoformat() if r.exit_date else None,
                "exit_price": float(r.exit_price) if r.exit_price is not None else None,
                "return_pct": float(r.return_pct) if r.return_pct is not None else None,
            }
            for r in rows
        ],
    }


async def live_quotes(symbols: list[str]) -> dict[str, dict[str, Any] | None]:
    """Last traded price and day change from NSE. None where a quote fails or times out."""

    async def one(sym: str) -> tuple[str, dict[str, Any] | None]:
        try:
            raw = await asyncio.wait_for(
                cmmkt_client.call_tool("cm_get_stock_quote", {"symbol": sym}),
                timeout=QUOTE_TIMEOUT_SECONDS,
            )
        except Exception:
            return sym, None
        stock = (raw or {}).get("stock") or {}
        ltp = stock.get("lastTradedPrice")
        if ltp is None:
            return sym, None
        change = stock.get("perChange")
        return sym, {
            "ltp": float(ltp),
            "change_pct": float(change) if change is not None else None,
            "as_of": stock.get("latestTimestamp"),
        }

    pairs = await asyncio.gather(*(one(s) for s in symbols[:MAX_QUOTES]))
    return dict(pairs)


def now_date() -> date:
    from zoneinfo import ZoneInfo

    return datetime.now(ZoneInfo("Asia/Kolkata")).date()
