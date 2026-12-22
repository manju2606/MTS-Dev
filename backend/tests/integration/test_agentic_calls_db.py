"""Saved BUY and SELL calls against real PostgreSQL. NSE price lookup is replaced by a fake."""

import os

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infra.db.agentic_paper_models import AIPredictionORM
from app.services import agentic_research_service as rsvc

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


def _call(symbol: str, side: str) -> dict:
    return {
        "symbol": symbol,
        "side": side,
        "score": 82,
        "band": "GOOD_OPPORTUNITY",
        "probability": 0.7,
        "prob_up": 0.7,
        "prob_down": 0.2,
        "expected_return_pct": 1.5 if side == "BUY" else -1.5,
        "predicted_price": 103.0 if side == "BUY" else 97.0,
        "entry": 100.0,
        "stop_loss": 95.0 if side == "BUY" else 105.0,
        "target1": 110.0 if side == "BUY" else 90.0,
        "target2": 115.0 if side == "BUY" else 85.0,
        "risk_reward": 2.0,
        "atr_pct": 1.7,
        "rsi14": 55.0,
        "trend": "up",
        "target_date": "2026-12-23",
        "reason": "test call",
        "components": {},
    }


async def test_buy_and_sell_calls_are_saved_with_ltp_and_expected_price(monkeypatch):
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE ai_predictions RESTART IDENTITY CASCADE"))

    async def fake_ltp(symbols):
        return {s: {"ltp": 101.25, "as_of": "2026-12-22 12:00:00"} for s in symbols}

    monkeypatch.setattr(rsvc, "live_ltp", fake_ltp)
    async with Session() as db:
        await rsvc._save_calls(db, [_call("AAA", "BUY"), _call("BBB", "SELL")])
        await db.commit()
    async with Session() as db:
        rows = (
            (await db.execute(select(AIPredictionORM).where(AIPredictionORM.horizon == "call")))
            .scalars()
            .all()
        )
    assert {r.decision for r in rows} == {"BUY", "SELL"}
    buy = next(r for r in rows if r.decision == "BUY")
    assert float(buy.predicted_price) == 103.0
    assert buy.ai_score == 82
    assert buy.feature_snapshot["ltp_at_call"] == 101.25
    assert buy.predicted_at is not None
