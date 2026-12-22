"""BTST calls from NSE screens and stored NSE history, against real PostgreSQL."""

import os
import uuid
from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infra.db.agentic_paper_models import AIPredictionORM, ScannerRunORM
from app.services import agentic_model_service as ms
from app.services import agentic_paper_scanner as scanner

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


def _csv(n: int) -> str:
    rng = np.random.default_rng(9)
    close = 100 * np.exp(np.cumsum(0.001 + rng.normal(0, 0.01, n)))
    dates = pd.bdate_range("2025-06-02", periods=n)
    return pd.DataFrame(
        {
            "date": dates.strftime("%Y-%m-%d"),
            "open": close,
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "volume": rng.integers(900_000, 1_100_000, n),
        }
    ).to_csv(index=False)


async def test_btst_call_recorded_with_atr_levels_and_next_session(monkeypatch):
    # The BTST score gate has its own test below; this one checks how a passing call is recorded.
    from app.services import agentic_scoring_gates as gates

    async def eligible(_db, _sym):
        return {"status": "ok", "eligible": True, "score": 85.0, "factors": {"uptrend": True}}

    monkeypatch.setattr(gates, "btst_gate", eligible)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE ai_predictions, scanner_runs, market_daily_ohlcv RESTART IDENTITY CASCADE"
            )
        )
    t = datetime(2026, 12, 22, 14, 0)
    async with Session() as db:
        await ms.import_csv_history(db, "AAA", _csv(300))
        db.add(
            ScannerRunORM(
                id=uuid.uuid4(),
                started_at=t,
                finished_at=t,
                universe_size=1,
                status="OK",
                summary={"horizon_screens": {"btst": ["AAA"]}},
            )
        )
        db.add(
            AIPredictionORM(
                id=uuid.uuid4(),
                symbol="AAA",
                horizon="daily",
                predicted_at=t,
                reference_price=100,
                prob_up=0.7,
                prob_down=0.2,
                prob_neutral=0.1,
                ai_score=0,
                decision="WAIT",
                explanation="test",
            )
        )
        db.add(
            AIPredictionORM(
                id=uuid.uuid4(),
                symbol="AAA",
                horizon="scan",
                predicted_at=t,
                reference_price=100,
                ai_score=82,
                decision="BUY",
                explanation="test",
            )
        )
        await db.commit()
    async with Session() as db:
        calls = await scanner.build_btst_candidates(db, as_of=date(2026, 12, 22))
        await db.commit()
    assert [c["symbol"] for c in calls] == ["AAA"]
    async with Session() as db:
        row = (
            (await db.execute(select(AIPredictionORM).where(AIPredictionORM.horizon == "btst")))
            .scalars()
            .one()
        )
    snap = row.feature_snapshot
    assert snap["trade_type"] == "BTST"
    assert snap["stop_loss"] < float(row.reference_price) < snap["target1"] < snap["target2"]
    assert row.target_date > date(2026, 12, 22)  # the trading day the call was built for
    assert row.ai_score == 82


async def test_no_btst_call_without_a_probability_forecast():
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE ai_predictions, scanner_runs, market_daily_ohlcv RESTART IDENTITY CASCADE"
            )
        )
    t = datetime(2026, 12, 22, 14, 0)
    async with Session() as db:
        await ms.import_csv_history(db, "AAA", _csv(300))
        db.add(
            ScannerRunORM(
                id=uuid.uuid4(),
                started_at=t,
                finished_at=t,
                universe_size=1,
                status="OK",
                summary={"horizon_screens": {"btst": ["AAA"]}},
            )
        )
        db.add(
            AIPredictionORM(
                id=uuid.uuid4(),
                symbol="AAA",
                horizon="scan",
                predicted_at=t,
                reference_price=100,
                ai_score=82,
                decision="BUY",
                explanation="test",
            )
        )
        await db.commit()
    async with Session() as db:
        calls = await scanner.build_btst_candidates(db, as_of=date(2026, 12, 22))
        await db.commit()
    assert calls == []


async def test_forecast_from_an_earlier_day_does_not_pass_the_gate():
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE ai_predictions, scanner_runs, market_daily_ohlcv RESTART IDENTITY CASCADE"
            )
        )
    t = datetime(2026, 12, 22, 14, 0)
    yesterday = datetime(2026, 12, 21, 14, 0)
    async with Session() as db:
        await ms.import_csv_history(db, "AAA", _csv(300))
        db.add(
            ScannerRunORM(
                id=uuid.uuid4(),
                started_at=t,
                finished_at=t,
                universe_size=1,
                status="OK",
                summary={"horizon_screens": {"btst": ["AAA"]}},
            )
        )
        db.add(
            AIPredictionORM(
                id=uuid.uuid4(),
                symbol="AAA",
                horizon="daily",
                predicted_at=yesterday,
                reference_price=100,
                prob_up=0.9,
                prob_down=0.05,
                prob_neutral=0.05,
                ai_score=0,
                decision="WAIT",
                explanation="test",
            )
        )
        db.add(
            AIPredictionORM(
                id=uuid.uuid4(),
                symbol="AAA",
                horizon="scan",
                predicted_at=t,
                reference_price=100,
                ai_score=82,
                decision="BUY",
                explanation="test",
            )
        )
        await db.commit()
    async with Session() as db:
        calls = await scanner.build_btst_candidates(db, as_of=date(2026, 12, 22))
        await db.commit()
    assert calls == []


async def test_btst_score_gate_blocks_a_call_and_logs_why(monkeypatch):
    from sqlalchemy import select as sa_select

    from app.infra.db.agentic_paper_models import AgentActivityLogORM
    from app.services import agentic_scoring_gates as gates

    async def ineligible(_db, _sym):
        return {"status": "ok", "eligible": False, "score": 40.0, "factors": {"uptrend": False}}

    monkeypatch.setattr(gates, "btst_gate", ineligible)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE ai_predictions, scanner_runs, market_daily_ohlcv, agent_activity_logs "
                "RESTART IDENTITY CASCADE"
            )
        )
    t = datetime(2026, 12, 22, 14, 0)
    async with Session() as db:
        await ms.import_csv_history(db, "AAA", _csv(300))
        db.add(
            ScannerRunORM(
                id=uuid.uuid4(),
                started_at=t,
                finished_at=t,
                universe_size=1,
                status="OK",
                summary={"horizon_screens": {"btst": ["AAA"]}},
            )
        )
        db.add(
            AIPredictionORM(
                id=uuid.uuid4(),
                symbol="AAA",
                horizon="daily",
                predicted_at=t,
                reference_price=100,
                prob_up=0.7,
                prob_down=0.2,
                prob_neutral=0.1,
                ai_score=0,
                decision="WAIT",
                explanation="test",
            )
        )
        db.add(
            AIPredictionORM(
                id=uuid.uuid4(),
                symbol="AAA",
                horizon="scan",
                predicted_at=t,
                reference_price=100,
                ai_score=82,
                decision="BUY",
                explanation="test",
            )
        )
        await db.commit()
    async with Session() as db:
        calls = await scanner.build_btst_candidates(db, as_of=date(2026, 12, 22))
        await db.commit()
    async with Session() as db:
        logs = (
            (
                await db.execute(
                    sa_select(AgentActivityLogORM).where(
                        AgentActivityLogORM.action == "BTST_GATE_BLOCKED"
                    )
                )
            )
            .scalars()
            .all()
        )
    assert calls == []
    assert len(logs) == 1
