"""Model pipeline against real PostgreSQL: CSV import, training, forecasts, outcomes.

All prices are deterministic synthetic CSV data. Nothing is fetched from a market provider.
"""

import os
import uuid
from datetime import date
from decimal import Decimal as D

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infra.db.agentic_paper_models import AIPredictionORM, PredictionOutcomeORM
from app.services import agentic_model_service as ms

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


def _csv(n: int, drift: float, seed: int, duplicate: bool = False) -> str:
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.01, n)))
    dates = pd.bdate_range("2023-01-02", periods=n)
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
    if duplicate:
        df = pd.concat([df, df.iloc[[5]]])
    return df.to_csv(index=False)


async def _clean():
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE prediction_outcomes, ai_predictions, model_versions, market_daily_ohlcv "
                "RESTART IDENTITY CASCADE"
            )
        )
    ms._ACTIVE.clear()


async def test_csv_import_removes_duplicates_and_reports_them():
    await _clean()
    async with Session() as db:
        report = await ms.import_csv_history(db, "AAA", _csv(300, 0.001, 1, duplicate=True))
        await db.commit()
    assert report["rows"] == 300
    assert report["duplicates_removed"] == 1


async def test_csv_missing_columns_rejected():
    await _clean()
    async with Session() as db:
        with pytest.raises(ValueError):
            await ms.import_csv_history(db, "AAA", "date,close\n2024-01-01,100\n")


async def test_train_forecast_and_score_outcome():
    await _clean()
    async with Session() as db:
        await ms.import_csv_history(db, "AAA", _csv(520, 0.002, 2))
        await ms.import_csv_history(db, "BBB", _csv(520, -0.001, 3))
        trained = await ms.train_horizon(db, "daily", ["AAA", "BBB"], min_train=250, test_size=60)
        assert trained["metrics"]["splits"] >= 1
        forecasts = await ms.record_forecasts(db, "daily", ["AAA", "BBB"])
        assert all(f["status"] == "OK" for f in forecasts), forecasts
        await db.commit()

    async with Session() as db:
        preds = (await db.execute(select(AIPredictionORM))).scalars().all()
        assert len(preds) == 2
        assert all(p.model_version == trained["version"] for p in preds)
        assert all(0 <= float(p.prob_up) <= 1 for p in preds)

    # Outcome scoring uses real prices after the target date, so insert a prediction whose
    # target falls inside the imported history.
    async with Session() as db:
        target = date(2024, 6, 3)
        db.add(
            AIPredictionORM(
                id=uuid.uuid4(),
                symbol="AAA",
                horizon="daily",
                predicted_at=ms._now(),
                target_date=target,
                reference_price=D("100"),
                predicted_price=D("100.5"),
                expected_return_pct=D("0.5"),
                prob_up=D("0.7"),
                prob_down=D("0.1"),
                prob_neutral=D("0.2"),
                ai_score=0,
                decision="BUY",
                model_version="manual",
                explanation="test",
            )
        )
        await db.flush()
        res = await ms.evaluate_outcomes(db, as_of=date(2025, 1, 1))
        await db.commit()
    assert res["evaluated"] >= 1
    async with Session() as db:
        outs = (await db.execute(select(PredictionOutcomeORM))).scalars().all()
        assert outs and all(o.abs_error_pct is not None for o in outs)
        summary = await ms.accuracy_summary(db)
        assert summary["evaluated"] == len(outs)


async def test_no_forecast_without_trained_model():
    await _clean()
    async with Session() as db:
        await ms.import_csv_history(db, "AAA", _csv(300, 0.0, 4))
        with pytest.raises(RuntimeError):
            await ms.record_forecasts(db, "weekly", ["AAA"])
