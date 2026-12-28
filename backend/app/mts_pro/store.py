"""MTS PRO database access. Touches only the mts_pro_* tables."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.mts_pro.portfolio import AgentLimits, AgentState, leaderboard_metrics
from app.mts_pro.cycle import Close, Open, OpenPos
from app.mts_pro.models import MtsProAgent, MtsProTrade

AGENT_KEYS = {
    "ORB": "ORB Breakout",
    "VWAP_PULLBACK": "VWAP Pullback",
    "MOMENTUM_BREAKOUT": "Momentum Breakout",
    "EMA_TREND": "EMA Trend",
    "RSI_REVERSION": "RSI Mean Reversion",
    "SUPERTREND_ADX": "Supertrend + ADX",
}


def _d(v: float | None) -> Decimal | None:
    return None if v is None else Decimal(str(round(v, 4)))


async def ensure_agents(db: AsyncSession, now: datetime) -> None:
    limits = AgentLimits()
    existing = set((await db.execute(select(MtsProAgent.key))).scalars().all())
    for key, name in AGENT_KEYS.items():
        if key not in existing:
            db.add(
                MtsProAgent(
                    id=uuid.uuid4(),
                    key=key,
                    name=name,
                    capital=Decimal(str(limits.capital)),
                    created_at=now,
                )
            )
    await db.flush()


async def load_state(
    db: AsyncSession, agent_key: str, today: date
) -> tuple[AgentState, list[OpenPos]]:
    week_start = today - timedelta(days=today.weekday())
    rows = (
        (await db.execute(select(MtsProTrade).where(MtsProTrade.agent_key == agent_key)))
        .scalars()
        .all()
    )
    st = AgentState()
    positions: list[OpenPos] = []
    for r in rows:
        if r.status == "OPEN":
            st.open_positions += 1
            st.open_symbols.add(r.symbol)
            st.invested += float(r.entry_price) * r.quantity
            positions.append(
                OpenPos(
                    str(r.id),
                    r.symbol,
                    r.side,
                    float(r.entry_price),
                    float(r.stop),
                    float(r.target),
                    float(r.atr),
                    r.quantity,
                    r.entry_index,
                )
            )
        else:
            net = float(r.net_pnl or 0)
            st.realised_total += net
            if r.exit_time and r.exit_time.date() == today:
                st.realised_today += net
            if r.exit_time and r.exit_time.date() >= week_start:
                st.realised_week += net
        if r.trade_date == today:
            st.trades_today += 1
    return st, positions


async def record_opens(
    db: AsyncSession, agent_key: str, opens: list[Open], now: datetime, today: date
) -> None:
    for o in opens:
        db.add(
            MtsProTrade(
                id=uuid.uuid4(),
                agent_key=agent_key,
                symbol=o.symbol,
                side=o.side,
                trade_date=today,
                entry_time=now,
                entry_price=_d(o.entry),
                stop=_d(o.stop),
                target=_d(o.target),
                atr=_d(o.atr),
                quantity=o.quantity,
                entry_index=o.entry_index,
                status="OPEN",
            )
        )
    await db.flush()


async def record_closes(
    db: AsyncSession, closes: list[Close], prices: dict[str, Any], now: datetime, cost_pct: float
) -> None:
    for c in closes:
        row = await db.get(MtsProTrade, uuid.UUID(c.trade_id))
        if row is None or row.status != "OPEN":
            continue
        entry, qty = float(row.entry_price), row.quantity
        sign = 1 if row.side == "BUY" else -1
        gross = sign * (c.price - entry) * qty
        cost = cost_pct / 100 * (entry + c.price) * qty / 2
        row.status = "CLOSED"
        row.exit_time = now
        row.exit_price = _d(c.price)
        row.exit_reason = c.reason
        row.gross_pnl = Decimal(str(round(gross, 2)))
        row.cost = Decimal(str(round(cost, 2)))
        row.net_pnl = Decimal(str(round(gross - cost, 2)))
    await db.flush()


async def leaderboard(db: AsyncSession) -> dict[str, Any]:
    agents = (await db.execute(select(MtsProAgent).order_by(MtsProAgent.key))).scalars().all()
    out = []
    for a in agents:
        trades = (
            (await db.execute(select(MtsProTrade).where(MtsProTrade.agent_key == a.key)))
            .scalars()
            .all()
        )
        closed = sorted(
            (t for t in trades if t.status == "CLOSED"), key=lambda t: t.exit_time or datetime.min
        )
        m = leaderboard_metrics([float(t.net_pnl or 0) for t in closed], float(a.capital))
        out.append(
            {
                "key": a.key,
                "name": a.name,
                "capital": float(a.capital),
                "open_positions": sum(1 for t in trades if t.status == "OPEN"),
                **m,
            }
        )
    out.sort(key=lambda r: (r["net_pnl"], r["profit_factor"] or 0), reverse=True)
    return {
        "agents": out,
        "ranking_note": "Ranked by net P&L. Win rate is shown but is not the ranking key.",
    }


async def recent_trades(db: AsyncSession, limit: int = 100) -> list[dict[str, Any]]:
    """Trade log, newest first. Each row carries the call price, the entry date and time, P&L in
    rupees and as a percentage of the amount invested, and the agent's balance after the trade.
    Balance = the agent's own starting capital + its closed net P&L up to that trade."""
    from app.domain.services.mts_pro.portfolio import AgentLimits

    rows = (
        (await db.execute(select(MtsProTrade).order_by(MtsProTrade.entry_time.asc())))
        .scalars()
        .all()
    )
    capital = AgentLimits().capital
    balance: dict[str, float] = {}
    out: list[dict[str, Any]] = []
    for r in rows:
        net = float(r.net_pnl) if r.net_pnl is not None else None
        entry = float(r.entry_price)
        invested = entry * r.quantity
        if net is not None:
            balance[r.agent_key] = balance.get(r.agent_key, capital) + net
        out.append(
            {
                "agent": r.agent_key,
                "symbol": r.symbol,
                "side": r.side,
                "entry_date": r.entry_time.date().isoformat(),
                "entry_time": r.entry_time.isoformat(),
                "call_price": entry,
                "entry": entry,
                "stop": float(r.stop),
                "target": float(r.target),
                "quantity": r.quantity,
                "invested": round(invested, 2),
                "status": r.status,
                "exit_time": r.exit_time.isoformat() if r.exit_time else None,
                "exit_price": float(r.exit_price) if r.exit_price is not None else None,
                "exit_reason": r.exit_reason,
                "net_pnl": net,
                "pnl_pct": round(net / invested * 100, 2) if net is not None and invested else None,
                "balance_after": round(balance.get(r.agent_key, capital), 2),
            }
        )
    out.reverse()
    return out[:limit]


def market_time(now: datetime) -> time:
    return now.timetz().replace(tzinfo=None)


async def open_positions(db: AsyncSession) -> list[dict[str, Any]]:
    rows = (
        (await db.execute(select(MtsProTrade).where(MtsProTrade.status == "OPEN"))).scalars().all()
    )
    return [
        {
            "agent": r.agent_key,
            "symbol": r.symbol,
            "side": r.side,
            "entry": float(r.entry_price),
            "stop": float(r.stop),
            "target": float(r.target),
            "quantity": r.quantity,
            "entry_time": r.entry_time.isoformat(),
        }
        for r in rows
    ]
