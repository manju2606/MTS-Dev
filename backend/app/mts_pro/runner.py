"""One MTS PRO cycle: manage exits for every agent, then look for entries, each against that agent's
own portfolio. Runs only in market hours and only on fresh bars."""

from __future__ import annotations

from datetime import datetime

import structlog

from app.domain.services.mts_pro.portfolio import AgentLimits
from app.infra.db.session import AsyncSessionLocal
from app.mts_pro import cycle as C
from app.mts_pro import market, store
from app.mts_pro.store import AGENT_KEYS

log = structlog.get_logger()
COST_PCT = AgentLimits().cost_pct


def _in_session(now: datetime) -> bool:
    t = now.time()
    return now.weekday() < 5 and (9, 15) <= (t.hour, t.minute) < (15, 30)


async def run_once(now: datetime | None = None) -> dict[str, int]:
    from zoneinfo import ZoneInfo

    now = now or datetime.now(ZoneInfo("Asia/Kolkata"))
    if not _in_session(now):
        return {"skipped": 1}
    today = now.date()
    t = now.time().replace(tzinfo=None)
    bars = await market.fresh_bars(market.UNIVERSE, now)
    counts = {"symbols": len(bars), "opened": 0, "closed": 0}
    async with AsyncSessionLocal() as db:
        await store.ensure_agents(db, now.replace(tzinfo=None))
        for key in AGENT_KEYS:
            state, positions = await store.load_state(db, key, today)
            closes = C.decide_exits(positions, bars, t)
            await store.record_closes(db, closes, {}, now.replace(tzinfo=None), COST_PCT)
            counts["closed"] += len(closes)
            opens = C.decide_entries(key, AgentLimits(), state, bars, t)
            await store.record_opens(db, key, opens, now.replace(tzinfo=None), today)
            counts["opened"] += len(opens)
        await db.commit()
    from app.mts_pro import snapshot as snap

    snap.build(bars, now)
    log.info("mts_pro_cycle", **counts)
    return counts
