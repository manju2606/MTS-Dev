"""MTS PRO backtest runs, saved with their summary and every trade.

Two horizons:
- intraday: the six intraday agents on five-minute bars (last 60 days, the data source limit).
- daily: the BTST and swing agents on daily bars (five years).
P&L in rupees is the net result in R multiplied by the risk per trade, as the live portfolios are
sized. Nothing here places an order.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select

from app.domain.services.mts_pro import backtest as BT
from app.domain.services.mts_pro.portfolio import AgentLimits
from app.domain.services.mts_pro.strategies import AGENTS
from app.infra.db.session import AsyncSessionLocal
from app.mts_pro import market
from app.mts_pro.backtest_data import load_days
from app.mts_pro.daily_data import fetch_daily
from app.mts_pro.daily_replay import replay
from app.mts_pro.models import MtsProBacktest

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
RISK_INR = AgentLimits().risk_per_trade
INTRADAY_DAYS = 60
HORIZONS = ("intraday", "daily")
_tasks: set[asyncio.Task[None]] = set()


def _max_dd(pnls: list[float]) -> float:
    eq = peak = dd = 0.0
    for p in pnls:
        eq += p
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return round(dd, 2)


def _intraday(symbols: list[str]) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Synchronous intraday replay, run in a thread."""
    sessions = {}
    for sym in symbols:
        try:
            data = load_days(sym)
        except Exception:
            continue
        if data:
            sessions[sym] = data
    days = sorted({d for data in sessions.values() for d in data})
    trades: list[dict[str, Any]] = []
    per_agent: dict[str, list[BT.AgentTrade]] = {a: [] for a in AGENTS}
    for agent in AGENTS:
        for sym, data in sessions.items():
            for day, (bars, last_entry, first) in data.items():
                if last_entry < 0:
                    continue
                t = BT.replay_day(agent, sym, day, bars, first, last_entry)
                if t is not None:
                    per_agent[agent].append(t)
                    trades.append(
                        {
                            "agent": agent,
                            "symbol": sym,
                            "day": day,
                            "side": t.side,
                            "fill": round(t.fill, 2),
                            "exit": round(t.exit_price, 2),
                            "outcome": t.outcome,
                            "r_net": t.r_net,
                            "pnl_inr": round(t.r_net * RISK_INR, 2),
                        }
                    )
    summary = {}
    for agent, ts in per_agent.items():
        s = BT.summarise(ts)
        s["pnl_inr"] = round(sum(t.r_net for t in ts) * RISK_INR, 2)
        s["max_drawdown_inr"] = _max_dd(
            [t.r_net * RISK_INR for t in sorted(ts, key=lambda t: t.day)]
        )
        summary[agent] = s
    trades.sort(key=lambda t: (t["day"], t["symbol"]))
    return trades, summary, days


def _daily() -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Synchronous daily replay: fetch five years, then run the fixed BTST and swing rules."""
    series, index = fetch_daily()
    result = replay(series, index)
    days = sorted(index)
    return result["trades"], result["summary"], [days[0], days[-1]] if days else []


async def _job(run_id: uuid.UUID, horizon: str) -> None:
    try:
        if horizon == "daily":
            trades, summary, days = await asyncio.to_thread(_daily)
        else:
            trades, summary, days = await asyncio.to_thread(_intraday, market.UNIVERSE)
        status, error = "DONE", None
    except Exception as exc:  # noqa: BLE001 - record the failure on the run itself
        trades, summary, days, status, error = [], {}, [], "FAILED", str(exc)[:500]
    async with AsyncSessionLocal() as db:
        row = await db.get(MtsProBacktest, run_id)
        if row is not None:
            row.status = status
            row.error = error
            row.days = (
                len(days)
                if horizon == "intraday"
                else (len({t["day"] for t in trades}) if trades else 0)
            )
            row.first_day = days[0] if days else None
            row.last_day = days[-1] if days else None
            row.summary = summary
            row.trades = trades
            row.finished_at = datetime.now(IST).replace(tzinfo=None)
            await db.commit()
    log.info(
        "mts_pro_backtest_done",
        run_id=str(run_id),
        horizon=horizon,
        status=status,
        trades=len(trades),
    )


async def start(horizon: str = "intraday") -> uuid.UUID:
    if horizon not in HORIZONS:
        raise ValueError(f"unknown horizon: {horizon}")
    run_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            MtsProBacktest(
                id=run_id,
                created_at=datetime.now(IST).replace(tzinfo=None),
                status="RUNNING",
                horizon=horizon,
                interval="5m" if horizon == "intraday" else "1d",
                lookback_days=INTRADAY_DAYS if horizon == "intraday" else 1825,
                symbols=len(market.UNIVERSE),
                summary={},
                trades=[],
            )
        )
        await db.commit()
    task = asyncio.create_task(_job(run_id, horizon))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return run_id


async def get(run_id: uuid.UUID | None = None, horizon: str = "intraday") -> dict[str, Any] | None:
    async with AsyncSessionLocal() as db:
        if run_id is None:
            latest = (
                select(MtsProBacktest)
                .where(MtsProBacktest.horizon == horizon)
                .order_by(MtsProBacktest.created_at.desc())
                .limit(1)
            )
            row = (await db.execute(latest)).scalars().first()
        else:
            row = await db.get(MtsProBacktest, run_id)
        if row is None:
            return None
        if horizon == "daily":
            note = (
                "Daily bars, five years. Rules fixed before testing. Costs included. "
                "P&L in rupees at the live risk per trade. One position per stock."
            )
        else:
            note = (
                "Five-minute bars, last 60 days (data source limit). Costs included. "
                "P&L in rupees at the live risk per trade."
            )
        return {
            "id": str(row.id),
            "horizon": row.horizon,
            "status": row.status,
            "error": row.error,
            "created_at": row.created_at.isoformat(timespec="minutes"),
            "finished_at": row.finished_at.isoformat(timespec="minutes")
            if row.finished_at
            else None,
            "interval": row.interval,
            "lookback_days": row.lookback_days,
            "symbols": row.symbols,
            "days": row.days,
            "first_day": row.first_day,
            "last_day": row.last_day,
            "cost_pct_round_trip": BT.COST_PCT,
            "risk_per_trade_inr": RISK_INR,
            "summary": row.summary or {},
            "trades": row.trades or [],
            "note": note,
        }
