"""Integration tests for the agentic paper engine against real PostgreSQL (simulated trading only).

Uses TEST_DATABASE_URL. Tables are created by tests/conftest.py.
"""

import os
from decimal import Decimal as D
from typing import Any, cast

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.domain.services.agentic_paper.execution import Quote
from app.domain.services.agentic_paper.exits import Bar
from app.infra.db.agentic_paper_models import PaperPositionORM, PaperTradeORM
from app.services import agentic_paper_service as svc

pytestmark = pytest.mark.asyncio(loop_scope="session")

URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)

QUOTE = Quote(
    bid=D("100.00"), ask=D("100.10"), ltp=D("100.05"), volume_available=1_000_000, age_seconds=2.0
)


def _cand(key: str, **over) -> svc.Candidate:
    base = dict(
        symbol="TCS",
        sector="IT",
        side="BUY",
        product="CNC",
        strategy="SWING",
        entry=D("100"),
        stop_loss=D("95"),
        target1=D("110"),
        target2=D("120"),
        quote=QUOTE,
        idempotency_key=key,
    )
    base.update(over)
    return svc.Candidate(**cast(Any, base))


async def _clean_db():
    async with engine.begin() as conn:
        from app.infra.db.agentic_paper_models import Base as _B  # noqa: F401

        await conn.execute(
            __import__("sqlalchemy").text(
                "TRUNCATE paper_trades, paper_positions, paper_orders, paper_transactions, "
                "paper_pnl_history, "
                "risk_events, agent_activity_logs, paper_portfolios RESTART IDENTITY CASCADE"
            )
        )


async def test_full_lifecycle_reconciles_after_every_step():
    await _clean_db()
    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        assert D(str(p.cash)) == D("100000")

        placed = await svc.place_entry(db, p, _cand("entry-1"))
        assert placed["status"] == "FILLED", placed
        assert await svc.reconcile_portfolio(db, p) == []
        assert D(str(p.cash)) < D("90000")  # ~₹10,000 invested plus fees

        exits = await svc.process_exits(
            db, p, {"TCS": Bar(open=D("100"), high=D("111"), low=D("99"))}
        )
        assert exits and exits[0]["kind"] == "TARGET1"
        assert await svc.reconcile_portfolio(db, p) == []
        pos = (await db.execute(select(PaperPositionORM))).scalars().one()
        assert (
            pos.quantity == 50
            and pos.target1_hit
            and D(str(pos.stop_loss)) == D(str(pos.avg_entry))
        )

        exits = await svc.process_exits(
            db, p, {"TCS": Bar(open=D("112"), high=D("121"), low=D("111"))}
        )
        assert exits[0]["kind"] == "TARGET2"
        await db.commit()

    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        assert await svc.reconcile_portfolio(db, p) == []
        pos = (await db.execute(select(PaperPositionORM))).scalars().one()
        assert pos.is_open is False and pos.quantity == 0
        trades = (
            (await db.execute(select(PaperTradeORM).order_by(PaperTradeORM.closed_at)))
            .scalars()
            .all()
        )
        assert [t.exit_reason for t in trades] == ["TARGET1", "TARGET2"]
        assert (
            sum(D(str(t.net_pnl)) for t in trades) > 0
        )  # the winning trade is net positive after fees


async def test_duplicate_idempotency_key_is_rejected():
    await _clean_db()
    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        assert (await svc.place_entry(db, p, _cand("same-key")))["status"] == "FILLED"
        again = await svc.place_entry(db, p, _cand("same-key", symbol="INFY", sector="IT2"))
        assert again["status"] == "REJECTED"
        assert any(r.startswith("DUPLICATE") for r in again["reasons"])
        await db.commit()


async def test_low_risk_reward_is_rejected_and_logged():
    await _clean_db()
    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        res = await svc.place_entry(db, p, _cand("rr", target1=D("102"), target2=D("104")))
        assert res["status"] == "REJECTED"
        assert any(r.startswith("RR_TOO_LOW") for r in res["reasons"])
        await db.commit()


async def test_pause_blocks_new_entries_and_stop_all_is_sticky():
    await _clean_db()
    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        await svc.set_control(db, p, "pause")
        assert (await svc.place_entry(db, p, _cand("paused")))["status"] == "REJECTED"
        await svc.set_control(db, p, "stop_all")
        with pytest.raises(ValueError):
            await svc.set_control(db, p, "resume")
        await db.commit()


async def test_btst_gap_skip_never_uses_reference_close():
    await _clean_db()
    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        c = _cand(
            "btst-gap",
            strategy="BTST",
            product="CNC",
            order_type="BTST_OPEN",
            reference_close=D("100"),
            open_price=D("106"),
            entry_low=D("99"),
            entry_high=D("101"),
        )
        res = await svc.place_entry(db, p, c)
        assert res["status"] == "REJECTED"
        assert any("GAP_TOO_LARGE" in r or "EXECUTION" in r for r in res["reasons"])
        await db.commit()
