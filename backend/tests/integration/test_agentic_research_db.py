"""Research pipeline against real PostgreSQL. Network calls are replaced by fakes."""

import os

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infra.db.agentic_paper_models import AIPredictionORM, ResearchJobORM
from app.services import agentic_model_service as ms
from app.services import agentic_research_service as rsvc

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


def _csv(n: int, drift: float, seed: int) -> str:
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.01, n)))
    dates = pd.bdate_range("2024-01-02", periods=n)
    df = pd.DataFrame(
        {
            "date": dates.strftime("%Y-%m-%d"),
            "open": close,
            "high": close * 1.004,
            "low": close * 0.996,
            "close": close,
            "volume": rng.integers(900_000, 1_100_000, n),
        }
    )
    return df.to_csv(index=False)


async def _clean():
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE ai_predictions, prediction_outcomes, model_versions, market_daily_ohlcv, "
                "research_jobs RESTART IDENTITY CASCADE"
            )
        )
    ms._ACTIVE.clear()


async def test_train_and_analyze_store_forecasts_for_each_horizon(monkeypatch):
    await _clean()

    async def no_mood():
        return {"stock_breadth": {"up_pct": 55.0}}

    monkeypatch.setattr(rsvc, "mood_context", no_mood)
    syms = ["AAA", "BBB", "CCC", "DDD"]
    async with Session() as db:
        for i, s in enumerate(syms):
            await ms.import_csv_history(db, s, _csv(340, 0.002 * (i % 2 * 2 - 1), 20 + i))
        trained = await rsvc.train_all(db, syms)
        assert all("version" in trained[h] for h in ("daily", "weekly", "monthly")), trained
        result = await rsvc.analyze(db, syms)
        await db.commit()
    assert result["analyzed"] == 4
    assert len(result["predictions"]) == 4
    assert set(result["models_active"]) == {"daily", "weekly", "monthly"}
    async with Session() as db:
        rows = (await db.execute(select(AIPredictionORM))).scalars().all()
        # 4 symbols x 3 horizons, append-only
        assert len(rows) == 12
        assert {r.horizon for r in rows} == {"daily", "weekly", "monthly"}
        assert all(
            r.target_date is not None and r.target_date > r.predicted_at.date() for r in rows
        )


async def test_background_job_reaches_done_and_records_summary(monkeypatch):
    await _clean()

    async def no_mood():
        return {"stock_breadth": {"up_pct": 50.0}}

    async def fake_sync(db, symbols, months=13):
        return {"synced_count": 0, "failed": {}, "synced": []}

    monkeypatch.setattr(rsvc, "mood_context", no_mood)
    monkeypatch.setattr(rsvc, "sync_history", fake_sync)
    syms = ["AAA", "BBB"]
    async with Session() as db:
        for i, s in enumerate(syms):
            await ms.import_csv_history(db, s, _csv(340, 0.001, 40 + i))
        await db.commit()
        job_id = await rsvc.start_job(db, "research", syms)
        await db.commit()
    import asyncio

    for _ in range(600):
        await asyncio.sleep(0.5)
        async with Session() as db:
            job = await db.get(ResearchJobORM, job_id)
            if job.status != "RUNNING":
                break
    assert job.status == "DONE", job.error
    assert job.summary["universe_size"] == 2
    assert "predictions" in job.summary and "candidates_next_session" in job.summary


async def test_target_tracker_flags_days_in_band_without_claiming_profit():
    await _clean()
    async with Session() as db:
        from app.services import agentic_paper_service as svc

        p = await svc.get_or_create_portfolio(db)
        await db.commit()
        out = await rsvc.target_tracker(db, p.id, float(p.starting_capital), 30)
    assert out["target_band_pct"] == [1.0, 3.0]
    assert out["days_traded"] == 0
    assert "not a guarantee" in out["note"]
