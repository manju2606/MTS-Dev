"""Scanner integration against real PostgreSQL. Snapshots are injected; no network calls."""

import os

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.domain.services.nse_mcp.horizons import StockSnapshot
from app.infra.db.agentic_paper_models import AIPredictionORM, ScannerRunORM
from app.services import agentic_paper_scanner as scanner
from app.services import agentic_paper_service as svc

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


def _snap(sym: str) -> StockSnapshot:
    return StockSnapshot(
        symbol=sym,
        ltp=110.0,
        open=105.0,
        high=111.0,
        low=104.0,
        prev_close=104.5,
        pct_change=3.0,
        volume=2e6,
        avg_volume=2e6,
        volume_vs_avg_pct=40.0,
        ma20=102.0,
        ma50=98.0,
        ma200=85.0,
        high52=112.0,
        low52=60.0,
        pos52=85.0,
        perf_1w=4.0,
        perf_1m=8.0,
        perf_6m=20.0,
        perf_1y=35.0,
        ann_vol_pct=30.0,
    )


async def _clean():
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE ai_predictions, scanner_runs, agent_activity_logs, paper_trades, "
                "paper_positions, paper_orders, paper_transactions, paper_pnl_history, "
                "risk_events, paper_portfolios RESTART IDENTITY CASCADE"
            )
        )


async def test_scan_records_run_and_append_only_predictions():
    await _clean()
    async with Session() as db:
        res = await scanner.run_scan(
            db, ["AAA", "BBB"], snapshots=[_snap("AAA"), _snap("BBB")], breadth_up_pct=60.0
        )
        await db.commit()
    async with Session() as db:
        run = (await db.execute(select(ScannerRunORM))).scalars().one()
        assert run.status == "OK" and run.universe_size == 2
        preds = (
            (await db.execute(select(AIPredictionORM).where(AIPredictionORM.horizon == "scan")))
            .scalars()
            .all()
        )
        assert len(preds) == 2
        assert all(p.prob_up is None for p in preds)  # no model yet: never invent probabilities
        assert res["scored"] == 2


async def test_no_zerodha_session_places_no_orders(monkeypatch):
    await _clean()

    async def no_session(symbol):
        return None

    monkeypatch.setattr(scanner, "zerodha_quote", no_session)
    async with Session() as db:
        p = await svc.get_or_create_portfolio(db)
        scan = await scanner.run_scan(db, ["AAA"], snapshots=[_snap("AAA")], breadth_up_pct=60.0)
        results = await scanner.place_scan_entries(db, p, scan)
        await db.commit()
    assert results == []
    async with Session() as db:
        from app.infra.db.agentic_paper_models import PaperOrderORM

        assert (await db.execute(select(PaperOrderORM))).scalars().all() == []
