"""Call tracker: records eligible calls after the close, resolves them, and reports them by day,
week, month and year.

Horizons:
- btst: one session. Stop and target from the close with 1 and 2 ATR; resolved on the next session.
- swing: up to 15 sessions. Stop, entry and target from the swing score's levels; target date is the
  15th trading session after the call.
- intraday: not recorded here. These are the paper engine's intraday positions, read directly, since
  they already hold entry, stop, target, exit and P&L.

Resolution uses the validation rules: a stop or target touch ends the call at that level (a gap
through fills at the open; if both are touched in one session the stop wins). Otherwise the call
ends at the close of the last session in its hold window.
"""

from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper.calendar import is_trading_day
from app.domain.services.intraday import signals as S
from app.infra.db.agentic_paper_models import BtstCallORM, PaperPositionORM, PaperTradeORM
from app.infra.nse_mcp.client import cmmkt_client
from app.services import agentic_model_service as ms

STOP_ATR = 1.0
TARGET_ATR = 2.0
QUOTE_TIMEOUT_SECONDS = 10.0
MAX_QUOTES = 20
PERIOD_DAYS = {"day": 0, "week": 7, "month": 30, "year": 365}
HOLD_SESSIONS = {"btst": 1, "swing": 15}
UNIQUE = "uq_call_horizon_symbol_day"
IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Resolution:
    status: str  # STOP | TARGET | TIME
    exit_price: float
    exit_index: int  # session within the hold window that ended the call


def levels(close: float, atr: float) -> dict[str, float]:
    target = close + TARGET_ATR * atr
    return {
        "stop": close - STOP_ATR * atr,
        "target": target,
        "target_pct": (target - close) / close * 100,
    }


def resolve_path(
    stop: float, target: float, bars: list[tuple[float, float, float, float]], hold: int
) -> Resolution | None:
    """Walk up to hold sessions after the call. bars are (open, high, low, close). None while the
    window is incomplete and nothing was touched."""
    window = bars[:hold]
    for i, (open_, high, low, _close) in enumerate(window):
        if low <= stop:
            return Resolution("STOP", min(open_, stop), i)
        if high >= target:
            return Resolution("TARGET", max(open_, target), i)
    if len(window) >= hold:
        return Resolution("TIME", window[-1][3], len(window) - 1)
    return None


def resolve_next_session(
    call_price: float, stop: float, target: float, bar: tuple[float, float, float, float]
) -> Resolution:
    """One-session resolution (BTST). call_price is not needed for the exit itself."""
    res = resolve_path(stop, target, [bar], 1)
    if res is None:
        raise ValueError("one session always completes a one-session hold")
    return res


def return_pct(call_price: float, exit_price: float) -> float:
    return (exit_price / call_price - 1) * 100


def window_start(period: str, today: date) -> date:
    if period not in PERIOD_DAYS:
        raise ValueError(f"unknown period: {period}")
    return today if period == "day" else today - timedelta(days=PERIOD_DAYS[period])


def session_after(day: date, n: int) -> date:
    """The nth trading session after day."""
    d, count = day, 0
    while count < n:
        d = d + timedelta(days=1)
        if is_trading_day(d):
            count += 1
    return d


async def _insert(db: AsyncSession, row: dict[str, Any]) -> int:
    stmt = (
        pg_insert(BtstCallORM)
        .values(id=uuid.uuid4(), status="OPEN", **row)
        .on_conflict_do_nothing(constraint=UNIQUE)
    )
    result = await db.execute(stmt)
    return int(getattr(result, "rowcount", 0) or 0)


async def record_calls(db: AsyncSession, candidates: list[dict[str, Any]], call_date: date) -> int:
    """BTST calls from eligible candidates, levels set from the close and the 14-day ATR."""
    inserted = 0
    for c in candidates:
        if not c.get("eligible") or c.get("status") != "ok" or c.get("score") is None:
            continue
        ev = c.get("evidence") or {}
        close, atr = ev.get("close"), ev.get("atr14")
        if close is None or atr is None or atr <= 0:
            continue
        lv = levels(float(close), float(atr))
        inserted += await _insert(
            db,
            {
                "horizon": "btst",
                "symbol": c["symbol"],
                "call_date": call_date,
                "target_date": session_after(call_date, HOLD_SESSIONS["btst"]),
                "call_price": Decimal(str(round(float(close), 4))),
                "stop": Decimal(str(round(lv["stop"], 4))),
                "target": Decimal(str(round(lv["target"], 4))),
                "target_pct": Decimal(str(round(lv["target_pct"], 4))),
                "target_days": HOLD_SESSIONS["btst"],
                "score": int(c["score"]),
                "factors": c.get("factors"),
            },
        )
    await db.flush()
    return inserted


async def record_swing_calls(
    db: AsyncSession, candidates: list[dict[str, Any]], call_date: date
) -> int:
    """Swing calls from eligible candidates, with the swing score's own entry, stop and target."""
    inserted = 0
    for c in candidates:
        lv = c.get("levels") or {}
        if not c.get("eligible") or c.get("status") != "ok" or c.get("score") is None:
            continue
        entry, stop, target = lv.get("entry"), lv.get("stop"), lv.get("target")
        if entry is None or stop is None or target is None or entry <= 0:
            continue
        hold = HOLD_SESSIONS["swing"]
        inserted += await _insert(
            db,
            {
                "horizon": "swing",
                "symbol": c["symbol"],
                "call_date": call_date,
                "target_date": session_after(call_date, hold),
                "call_price": Decimal(str(round(float(entry), 4))),
                "stop": Decimal(str(round(float(stop), 4))),
                "target": Decimal(str(round(float(target), 4))),
                "target_pct": Decimal(
                    str(round((float(target) - float(entry)) / float(entry) * 100, 4))
                ),
                "target_days": hold,
                "score": int(c["score"]),
                "factors": c.get("factors"),
            },
        )
    await db.flush()
    return inserted


async def resolve_open(db: AsyncSession, today: date) -> dict[str, int]:
    """Resolve open BTST and swing calls once their hold window is in the stored history."""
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
        hold = HOLD_SESSIONS.get(call.horizon, 1)
        window = after.head(hold)
        bars = [
            (float(r.open), float(r.high), float(r.low), float(r.close))
            for r in window.itertuples()
        ]
        res = resolve_path(float(call.stop), float(call.target), bars, hold)
        if res is None:
            waiting += 1
            continue
        call.status = res.status
        call.exit_date = window.index[res.exit_index].date()
        call.exit_price = Decimal(str(round(res.exit_price, 4)))
        call.return_pct = Decimal(str(round(return_pct(float(call.call_price), res.exit_price), 4)))
        resolved += 1
    await db.flush()
    return {"resolved": resolved, "waiting": waiting}


def _summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    closed = [r for r in rows if r["state"] == "CLOSED" and r["return_pct"] is not None]
    rets = [float(r["return_pct"]) for r in closed]
    wins = [x for x in rets if x > 0]
    return {
        "calls": len(rows),
        "open": sum(1 for r in rows if r["state"] == "OPEN"),
        "closed": sum(1 for r in rows if r["state"] == "CLOSED"),
        "target": sum(1 for r in rows if r["result"] == "TARGET"),
        "stop": sum(1 for r in rows if r["result"] == "STOP"),
        "time": sum(1 for r in rows if r["result"] == "TIME"),
        "win_rate_pct": round(len(wins) / len(rets) * 100, 1) if rets else None,
        "avg_return_pct": round(sum(rets) / len(rets), 2) if rets else None,
    }


def _call_row(r: BtstCallORM) -> dict[str, Any]:
    closed = r.status != "OPEN"
    return {
        "horizon": r.horizon,
        "symbol": r.symbol,
        "call_date": r.call_date.isoformat(),
        "target_date": r.target_date.isoformat() if r.target_date else None,
        "call_price": float(r.call_price),
        "stop": float(r.stop),
        "target": float(r.target),
        "target_pct": float(r.target_pct),
        "score": r.score,
        "state": "CLOSED" if closed else "OPEN",
        "result": r.status if closed else None,
        "exit_date": r.exit_date.isoformat() if r.exit_date else None,
        "exit_price": float(r.exit_price) if r.exit_price is not None else None,
        "return_pct": float(r.return_pct) if r.return_pct is not None else None,
    }


async def history(
    db: AsyncSession, period: str, today: date, horizon: str = "btst"
) -> dict[str, Any]:
    """Call history for one horizon. The BTST page uses the default."""
    start = window_start(period, today)
    rows = (
        (
            await db.execute(
                select(BtstCallORM)
                .where(
                    BtstCallORM.horizon == horizon,
                    BtstCallORM.call_date >= start,
                    BtstCallORM.call_date <= today,
                )
                .order_by(BtstCallORM.call_date.desc(), BtstCallORM.symbol)
            )
        )
        .scalars()
        .all()
    )
    calls = [_call_row(r) for r in rows]
    return {
        "period": period,
        "from": start.isoformat(),
        "to": today.isoformat(),
        "summary": _summary(calls),
        "calls": calls,
    }


async def intraday_calls(db: AsyncSession, start: date, end: date) -> list[dict[str, Any]]:
    """The paper engine's intraday positions, shaped like the other calls. Read-only."""
    lo = datetime.combine(start, time.min)
    hi = datetime.combine(end + timedelta(days=1), time.min)
    positions = (
        (
            await db.execute(
                select(PaperPositionORM)
                .where(
                    PaperPositionORM.strategy.in_(list(S.STRATEGIES)),
                    PaperPositionORM.opened_at >= lo,
                    PaperPositionORM.opened_at < hi,
                )
                .order_by(PaperPositionORM.opened_at.desc())
                .limit(500)
            )
        )
        .scalars()
        .all()
    )
    ids = [p.id for p in positions]
    trades = (
        (
            await db.execute(
                select(PaperTradeORM)
                .where(PaperTradeORM.position_id.in_(ids))
                .order_by(PaperTradeORM.closed_at)
            )
        )
        .scalars()
        .all()
        if ids
        else []
    )
    by_pos: dict[uuid.UUID, list[PaperTradeORM]] = defaultdict(list)
    for t in trades:
        by_pos[t.position_id].append(t)

    out: list[dict[str, Any]] = []
    for p in positions:
        entry, stop, target = float(p.avg_entry), float(p.stop_loss), float(p.target1)
        sign = 1 if p.side == "BUY" else -1
        ts = by_pos.get(p.id, [])
        state = "OPEN" if p.is_open else "CLOSED"
        result = exit_price = exit_date = ret = None
        if not p.is_open and ts:
            last = ts[-1]
            kind = str(last.exit_reason)
            result = "STOP" if kind == "STOP" else "TARGET" if kind.startswith("TARGET") else "TIME"
            exit_price = float(last.exit_price)
            exit_date = last.closed_at.date().isoformat()
            invested = float(p.invested) if p.invested else 0.0
            if invested > 0:
                ret = round(sum(float(t.net_pnl) for t in ts) / invested * 100, 4)
        out.append(
            {
                "horizon": "intraday",
                "symbol": p.symbol,
                "call_date": p.opened_at.date().isoformat(),
                "target_date": p.opened_at.date().isoformat(),
                "call_price": entry,
                "stop": stop,
                "target": target,
                "target_pct": round((target - entry) / entry * 100 * sign, 4) if entry else None,
                "score": None,
                "state": state,
                "result": result,
                "exit_date": exit_date,
                "exit_price": exit_price,
                "return_pct": ret,
            }
        )
    return out


ENGINE_STRATEGY = {"btst": "BTST", "swing": "SWING"}


async def _mark_traded(db: AsyncSession, rows: list[dict[str, Any]]) -> None:
    """Mark each BTST or swing call the paper engine entered: a position in the same symbol, opened
    between the call date and the target date. Intraday rows are positions, so they count as traded."""
    for r in rows:
        r["traded"] = r["horizon"] == "intraday"
        r["traded_date"] = r["call_date"] if r["traded"] else None
    engine = [r for r in rows if r["horizon"] in ENGINE_STRATEGY]
    if not engine:
        return
    lo = min(date.fromisoformat(r["call_date"]) for r in engine)
    hi = max(date.fromisoformat(r["target_date"] or r["call_date"]) for r in engine)
    positions = (
        (
            await db.execute(
                select(PaperPositionORM).where(
                    PaperPositionORM.strategy.in_(list(ENGINE_STRATEGY.values())),
                    PaperPositionORM.opened_at >= datetime.combine(lo, time.min),
                    PaperPositionORM.opened_at < datetime.combine(hi + timedelta(days=1), time.min),
                )
            )
        )
        .scalars()
        .all()
    )
    for r in engine:
        want = ENGINE_STRATEGY[r["horizon"]]
        end = date.fromisoformat(r["target_date"] or r["call_date"])
        hits = [
            p
            for p in positions
            if p.symbol == r["symbol"]
            and p.strategy == want
            and date.fromisoformat(r["call_date"]) <= p.opened_at.date() <= end
        ]
        if hits:
            first = min(hits, key=lambda p: p.opened_at)
            r["traded"] = True
            r["traded_date"] = first.opened_at.date().isoformat()


async def tracker(
    db: AsyncSession, period: str, today: date, horizon: str = "all"
) -> dict[str, Any]:
    """Calls across horizons for a period, with a summary per horizon."""
    start = window_start(period, today)
    rows: list[dict[str, Any]] = []
    if horizon in ("all", "btst", "swing"):
        wanted = ["btst", "swing"] if horizon == "all" else [horizon]
        db_rows = (
            (
                await db.execute(
                    select(BtstCallORM)
                    .where(
                        BtstCallORM.horizon.in_(wanted),
                        BtstCallORM.call_date >= start,
                        BtstCallORM.call_date <= today,
                    )
                    .order_by(BtstCallORM.call_date.desc(), BtstCallORM.symbol)
                )
            )
            .scalars()
            .all()
        )
        rows += [_call_row(r) for r in db_rows]
    if horizon in ("all", "intraday"):
        rows += await intraday_calls(db, start, today)
    rows.sort(key=lambda r: (r["call_date"], r["symbol"]), reverse=True)
    await _mark_traded(db, rows)
    horizons = sorted({r["horizon"] for r in rows})
    return {
        "period": period,
        "from": start.isoformat(),
        "to": today.isoformat(),
        "summary": {h: _summary([r for r in rows if r["horizon"] == h]) for h in horizons},
        "calls": rows,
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
    return datetime.now(IST).date()
