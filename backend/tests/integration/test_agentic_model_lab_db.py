"""Champion/challenger flow, stored artifacts and drift checks, against real PostgreSQL."""

import os
import uuid

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infra.db.agentic_paper_models import ModelVersionORM
from app.services import agentic_model_service as ms

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


def _csv(n: int, drift: float, seed: int) -> str:
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.01, n)))
    dates = pd.bdate_range("2023-01-02", periods=n)
    return pd.DataFrame(
        {
            "date": dates.strftime("%Y-%m-%d"),
            "open": close,
            "high": close * 1.004,
            "low": close * 0.996,
            "close": close,
            "volume": rng.integers(900_000, 1_100_000, n),
        }
    ).to_csv(index=False)


async def _reset() -> None:
    ms._ACTIVE.clear()
    ms._CHALLENGERS.clear()
    async with engine.begin() as conn:
        await conn.execute(
            text("TRUNCATE model_drift_events, model_artifacts, model_versions CASCADE")
        )
        await conn.execute(text("TRUNCATE ai_predictions, prediction_outcomes CASCADE"))


async def _seed_history() -> None:
    async with Session() as db:
        await ms.import_csv_history(db, "AAA", _csv(520, 0.002, 2))
        await ms.import_csv_history(db, "BBB", _csv(520, -0.001, 3))
        await db.commit()


async def test_first_model_is_champion_and_later_models_are_challengers():
    await _reset()
    await _seed_history()
    async with Session() as db:
        first = await ms.train_horizon(db, "daily", ["AAA", "BBB"], min_train=250, test_size=60)
        await db.commit()
    assert first["status"] == "champion"
    async with Session() as db:
        second = await ms.train_horizon(
            db, "daily", ["AAA", "BBB"], algorithm="random_forest", min_train=250, test_size=60
        )
        await db.commit()
    assert second["status"] == "challenger"
    assert "vs_champion" in second["metrics"]
    assert second["version"] in ms._CHALLENGERS

    ms._ACTIVE.clear()
    async with Session() as db:
        got = await ms.champion(db, "daily")
    assert got is not None
    assert got[0] == first["version"]  # the champion did not change when a challenger was trained


async def test_promotion_is_refused_when_a_gate_fails(monkeypatch):
    await _reset()
    await _seed_history()
    async with Session() as db:
        await ms.train_horizon(db, "daily", ["AAA", "BBB"], min_train=250, test_size=60)
        ch = await ms.train_horizon(
            db, "daily", ["AAA", "BBB"], algorithm="extra_trees", min_train=250, test_size=60
        )
        await db.commit()
    monkeypatch.setattr(ms, "_gates", lambda c, p: {"enough_test_rows": False})
    async with Session() as db:
        with pytest.raises(ValueError, match="promotion gates not met"):
            await ms.promote(db, await _id(ch["version"]), "admin@x.io", "test")


async def test_promotion_records_approver_and_retires_the_old_champion(monkeypatch):
    await _reset()
    await _seed_history()
    async with Session() as db:
        champ = await ms.train_horizon(db, "daily", ["AAA", "BBB"], min_train=250, test_size=60)
        ch = await ms.train_horizon(
            db,
            "daily",
            ["AAA", "BBB"],
            algorithm="logistic_regression",
            min_train=250,
            test_size=60,
        )
        await db.commit()
    monkeypatch.setattr(ms, "_gates", lambda c, p: {"ok": True})
    async with Session() as db:
        out = await ms.promote(db, await _id(ch["version"]), "admin@x.io", "beat champion on test")
        await db.commit()
    assert out["replaced"] == champ["version"]
    async with Session() as db:
        rows = {r.version: r for r in (await db.execute(select(ModelVersionORM))).scalars()}
    assert rows[ch["version"]].status == "champion"
    assert rows[ch["version"]].promoted_by == "admin@x.io"
    assert rows[champ["version"]].status == "retired"
    assert rows[champ["version"]].is_active is False


async def test_champion_survives_a_restart_and_drift_reports_checks():
    await _reset()
    await _seed_history()
    async with Session() as db:
        champ = await ms.train_horizon(db, "daily", ["AAA", "BBB"], min_train=250, test_size=60)
        await db.commit()
    ms._ACTIVE.clear()  # simulate a restart
    async with Session() as db:
        report = await ms.drift(db, "daily")
        await db.commit()
    assert report["version"] == champ["version"]
    kinds = {c["kind"] for c in report["checks"]}
    assert "data" in kinds
    assert report["overall"] in ("OK", "WATCH", "ALERT")


async def test_drift_needs_a_champion():
    await _reset()
    async with Session() as db:
        with pytest.raises(ValueError, match="no champion"):
            await ms.drift(db, "weekly")


async def _id(version: str) -> uuid.UUID:
    async with Session() as db:
        row = await db.scalar(
            __import__("sqlalchemy")
            .select(ModelVersionORM)
            .where(ModelVersionORM.version == version)
        )
        return row.id


async def test_champion_without_artifact_is_replaced_so_forecasts_continue():
    """Models trained before artifacts were stored must not leave a horizon without a model."""
    await _reset()
    await _seed_history()
    async with Session() as db:
        db.add(
            ModelVersionORM(
                id=uuid.uuid4(),
                horizon="daily",
                version="daily-legacy",
                algorithm="xgboost",
                train_rows=1,
                metrics={},
                feature_names=[],
                is_active=True,
                status="champion",
            )
        )
        await db.commit()
    async with Session() as db:
        out = await ms.train_horizon(db, "daily", ["AAA", "BBB"], min_train=250, test_size=60)
        await db.commit()
    assert out["status"] == "champion"
    async with Session() as db:
        legacy = await db.scalar(
            select(ModelVersionORM).where(ModelVersionORM.version == "daily-legacy")
        )
    assert legacy.status == "retired"
