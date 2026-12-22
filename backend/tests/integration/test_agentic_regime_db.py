"""Market regime history stored and read back, against real PostgreSQL."""

import os
import random
from datetime import date, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.services import agentic_regime_service as rs

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


def _rows(n: int, drift: float, seed: int, start: float = 20000.0):
    rnd = random.Random(seed)
    day = date(2025, 1, 1)
    close = start
    out = []
    for _ in range(n):
        close *= 1 + drift + rnd.uniform(-0.001, 0.001)
        out.append((day, close * 1.001, close * 0.999, close))
        day += timedelta(days=1)
    return out


async def test_history_is_stored_once_per_day_and_read_back_newest_first():
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE market_regime_history"))
    series = {
        rs.NIFTY: _rows(150, 0.01, 1),
        rs.BANK: _rows(150, 0.01, 2, start=45000.0),
        rs.VIX: [(d, h, lo, 12.0) for d, h, lo, _ in _rows(150, 0.0, 3, start=12.0)],
    }
    async with Session() as db:
        stored = await rs.store_history(db, series)
        await db.commit()
    assert stored == 150 - rs.MIN_HISTORY
    async with Session() as db:
        again = await rs.store_history(db, series)  # rerun must not duplicate rows
        await db.commit()
        rows = await rs.recent(db, 500)
    assert again == stored
    assert len(rows) == stored
    assert rows[0]["as_of"] > rows[-1]["as_of"]
    assert rows[0]["trend"] in ("strong_bullish", "weak_bullish", "uncertain", "sideways")
    assert "observed" in rows[0]["source"]
