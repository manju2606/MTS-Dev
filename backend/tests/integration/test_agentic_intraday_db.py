"""Intraday signals placed as paper entries, against real PostgreSQL. Bars and quotes stubbed."""

import os
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.domain.services.agentic_paper.execution import Quote
from app.domain.services.intraday import signals as S
from app.infra.db.agentic_paper_models import AgentActivityLogORM, PaperOrderORM
from app.services import agentic_intraday_service as intraday
from app.services import agentic_paper_scanner as scanner
from app.services import agentic_paper_service as svc

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)


@pytest.fixture(autouse=True)
def _no_bulk_download(monkeypatch):
    """Tests stub the per-stock fetch; the bulk download must not reach the network."""
    monkeypatch.setattr(intraday, "_fetch_many_sync", lambda symbols: {})


Session = async_sessionmaker(engine, expire_on_commit=False)


def _breakout_bars() -> list[S.Bar]:
    """Choppy base with pullbacks (so RSI is realistic), then a 1% breakout on heavy volume."""
    bars = []
    for i in range(30):
        p = 100.0 + (0.1 if i % 2 else -0.1)
        bars.append(S.Bar(p, p + 0.4, p - 0.4, p, 1000))
    bars.append(S.Bar(100.2, 101.2, 100.1, 101.0, 3000))
    return bars


async def _reset() -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE paper_trades, paper_positions, paper_orders, paper_transactions, "
                "paper_pnl_history, agent_activity_logs, risk_events RESTART IDENTITY CASCADE"
            )
        )
        await conn.execute(
            text(
                "UPDATE paper_portfolios SET cash = starting_capital, "
                "peak_equity = starting_capital, paused = false, emergency_stop = false"
            )
        )


def _quote(ltp: str) -> Quote:
    return Quote(
        bid=Decimal(ltp) - Decimal("0.05"),
        ask=Decimal(ltp) + Decimal("0.05"),
        ltp=Decimal(ltp),
        volume_available=10**6,
        age_seconds=5.0,
    )


async def test_breakout_becomes_a_paper_intraday_entry_once_per_day(monkeypatch):
    await _reset()

    async def bars(_sym):
        return _breakout_bars()

    async def quote(_sym):
        return _quote("101")

    monkeypatch.setattr(intraday, "fetch_bars", bars)
    monkeypatch.setattr(scanner, "nse_quote", quote)

    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        first = await intraday.intraday_entries(db, p, ["AAA"])
        await db.commit()
    assert any(r["strategy"] == "opening_range_breakout" for r in first)
    async with Session() as db:
        after_first = await _order_count(db, "AAA")

    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        await intraday.intraday_entries(db, p, ["AAA"])
        await db.commit()
    async with Session() as db:
        after_second = await _order_count(db, "AAA")
        logs = (
            (
                await db.execute(
                    select(AgentActivityLogORM).where(AgentActivityLogORM.agent == "intraday")
                )
            )
            .scalars()
            .all()
        )
    assert after_first == 1
    assert after_second == after_first  # a second run on the same day places nothing new
    assert any(entry.action == "SIGNAL_EVALUATED" for entry in logs)


async def _order_count(db, symbol: str) -> int:
    rows = (await db.execute(select(PaperOrderORM).where(PaperOrderORM.symbol == symbol))).scalars()
    return len(rows.all())


async def test_stale_signal_is_refused_and_logged(monkeypatch):
    await _reset()

    async def bars(_sym):
        return _breakout_bars()

    async def quote(_sym):
        return _quote("112")  # 6.7% away from the 105 signal price

    monkeypatch.setattr(intraday, "fetch_bars", bars)
    monkeypatch.setattr(scanner, "nse_quote", quote)

    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        out = await intraday.intraday_entries(db, p, ["BBB"])
        await db.commit()
    assert out == []
    async with Session() as db:
        orders = (
            (await db.execute(select(PaperOrderORM).where(PaperOrderORM.symbol == "BBB")))
            .scalars()
            .all()
        )
        logs = (
            (
                await db.execute(
                    select(AgentActivityLogORM).where(AgentActivityLogORM.action == "SIGNAL_STALE")
                )
            )
            .scalars()
            .all()
        )
    assert orders == []
    assert logs


async def test_missing_quote_places_nothing(monkeypatch):
    await _reset()

    async def bars(_sym):
        return _breakout_bars()

    async def quote(_sym):
        return None

    monkeypatch.setattr(intraday, "fetch_bars", bars)
    monkeypatch.setattr(scanner, "nse_quote", quote)
    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        out = await intraday.intraday_entries(db, p, ["CCC"])
        await db.commit()
    assert out == []


async def test_an_exhausted_fetch_budget_skips_symbols_and_places_nothing(monkeypatch):
    await _reset()

    async def bars(_sym):
        return _breakout_bars()

    monkeypatch.setattr(intraday, "fetch_bars", bars)
    monkeypatch.setattr(intraday, "FETCH_BUDGET_SECONDS", -1.0)
    timings: dict[str, float] = {}
    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        out = await intraday.intraday_entries(db, p, ["DDD", "EEE"], timings=timings)
        await db.commit()
    assert out == []
    assert "fetch" in timings and "evaluate" in timings
    async with Session() as db:
        orders = (await db.execute(select(PaperOrderORM))).scalars().all()
        skipped = (
            (
                await db.execute(
                    select(AgentActivityLogORM).where(
                        AgentActivityLogORM.action == "BARS_UNAVAILABLE"
                    )
                )
            )
            .scalars()
            .all()
        )
    assert orders == []
    assert len(skipped) == 2
