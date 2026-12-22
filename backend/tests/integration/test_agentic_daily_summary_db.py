"""Daily summary built from stored records, against real PostgreSQL."""

import os
import uuid
from datetime import date, datetime
from decimal import Decimal as D

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infra.db.agentic_paper_models import AIPredictionORM, ScannerRunORM
from app.services import agentic_daily_summary as ds

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


async def test_summary_lists_calls_eligibility_and_reasons():
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "TRUNCATE ai_predictions, scanner_runs, paper_orders, risk_events, "
                "agent_activity_logs "
                "RESTART IDENTITY CASCADE"
            )
        )
    day = date(2026, 12, 22)
    t = datetime(2026, 12, 22, 12, 40)
    async with Session() as db:
        db.add(
            ScannerRunORM(
                id=uuid.uuid4(),
                started_at=t,
                finished_at=t,
                universe_size=3,
                status="OK",
                summary={"horizon_screens": {"swing": ["HAL"], "intraday_long": []}},
            )
        )
        for sym, side, score in [
            ("HAL", "BUY", 77),
            ("BELRISE", "BUY", 77),
            ("ADANIENT", "SELL", 77),
        ]:
            db.add(
                AIPredictionORM(
                    id=uuid.uuid4(),
                    symbol=sym,
                    horizon="scan",
                    predicted_at=t,
                    reference_price=D("100"),
                    ai_score=score,
                    decision=side,
                    explanation="test",
                )
            )
        await db.commit()
    async with Session() as db:
        out = await ds.build_summary(db, day)
    assert out["scans_completed"] == 1
    buys = {b["symbol"]: b for b in out["buy_calls"]}
    assert set(buys) == {"HAL", "BELRISE"}
    assert "swing" in buys["HAL"]["reason"]
    assert "not in the swing" in buys["BELRISE"]["reason"]
    assert out["eligible_for_trade"] == ["HAL"]
    assert [s["symbol"] for s in out["sell_calls"]] == ["ADANIENT"]
    assert "not in the intraday short screen" in " ".join(out["reasons"])
    assert "Summary for 22 Dec 2026" in out["text"]
