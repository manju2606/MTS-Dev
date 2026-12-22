"""Optimizer switches and applied settings, against real PostgreSQL."""

import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.infra.db.agentic_paper_models import AgentSettingORM
from app.services import agentic_insights_service as insights

pytestmark = pytest.mark.asyncio(loop_scope="session")
URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://mts:mts_password@127.0.0.1:5435/mts_test"
)
engine = create_async_engine(URL)
Session = async_sessionmaker(engine, expire_on_commit=False)


async def _reset() -> None:
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE agent_settings"))


async def test_defaults_when_nothing_applied():
    await _reset()
    async with Session() as db:
        cfg = await insights.effective_config(db)
    assert cfg.scan_min_ai_score == 75
    assert str(cfg.limits.max_risk_per_trade_pct) == "0.5"


async def test_applied_setting_changes_effective_config():
    await _reset()
    async with Session() as db:
        db.add(
            AgentSettingORM(
                key="scan_min_ai_score",
                value={"v": "80"},
                applied=True,
                updated_at=insights._ist_now(),
            )
        )
        await db.commit()
    async with Session() as db:
        cfg = await insights.effective_config(db)
    assert cfg.scan_min_ai_score == 80


async def test_reverted_setting_goes_back_to_default():
    await _reset()
    async with Session() as db:
        await insights.set_setting(db, "scan_min_ai_score", False)
        await db.commit()
    async with Session() as db:
        cfg = await insights.effective_config(db)
    assert cfg.scan_min_ai_score == 75


async def test_cannot_apply_without_a_current_suggestion():
    await _reset()
    async with Session() as db:
        with pytest.raises(ValueError, match="no current suggestion"):
            await insights.set_setting(db, "scan_min_ai_score", True)


async def test_unknown_setting_is_refused():
    await _reset()
    async with Session() as db:
        with pytest.raises(ValueError, match="unknown setting"):
            await insights.set_setting(db, "fees", True)


async def test_optimizer_lists_every_tunable_with_default_and_switch():
    await _reset()
    async with Session() as db:
        out = await insights.optimizer(db)
    keys = {s["key"]: s for s in out["settings"]}
    assert set(keys) == {
        "scan_min_ai_score",
        "btst_min_ai_score",
        "btst_min_probability_up",
        "max_risk_per_trade_pct",
    }
    assert all(s["applied"] is False for s in keys.values())
    assert keys["scan_min_ai_score"]["current"] == keys["scan_min_ai_score"]["default"]
