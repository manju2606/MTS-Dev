"""MTS PRO's own scheduler. Separate from the agentic scheduler: its own job, its own advisory lock,
and it starts and stops with the app. One instance runs it, even with several workers."""

from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import text

from app.infra.db.session import AsyncSessionLocal
from app.mts_pro import runner, sglt_runner

LOCK_KEY = 7_226_001  # arbitrary, fixed, unique to MTS PRO
_scheduler: AsyncIOScheduler | None = None


async def _acquire_lock() -> bool:
    try:
        async with AsyncSessionLocal() as db:
            return bool(await db.scalar(text("select pg_try_advisory_lock(:k)"), {"k": LOCK_KEY}))
    except Exception:
        return False


def start() -> bool:
    global _scheduler
    if _scheduler is not None:
        return True
    sched = AsyncIOScheduler(
        timezone="Asia/Kolkata", job_defaults={"coalesce": True, "max_instances": 1}
    )
    sched.add_job(
        runner.run_once,
        "cron",
        day_of_week="mon-fri",
        hour="9-15",
        minute="*/5",
        second=20,
        id="mts_pro_cycle",
        misfire_grace_time=120,
    )
    sched.add_job(
        sglt_runner.run_daily,
        "cron",
        day_of_week="mon-fri",
        hour=16,
        minute=20,
        second=0,
        id="mts_pro_sglt_daily",
        misfire_grace_time=900,
    )
    sched.start()
    _scheduler = sched
    return True


def stop() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


async def start_if_leader() -> bool:
    if not await _acquire_lock():
        return False
    return start()
