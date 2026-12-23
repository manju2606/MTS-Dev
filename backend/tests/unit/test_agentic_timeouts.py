import asyncio

import pytest

from app.services import agentic_intraday_service as intraday
from app.services import agentic_scheduler as sched


async def test_a_hung_job_is_recorded_failed_and_frees_its_slot(monkeypatch):
    recorded = []

    async def capture(job_id, started, status, detail):
        recorded.append((job_id, status, detail))

    async def hangs():
        await asyncio.sleep(10)

    monkeypatch.setattr(sched, "_record_run", capture)
    monkeypatch.setattr(sched, "JOB_TIMEOUT_SECONDS", 0.05)
    spec = {"id": "test_job", "gate": lambda: (True, ""), "func": hangs}
    await sched._recorded(spec)()
    assert recorded and recorded[0][1] == "FAILED"
    assert "TimeoutError" in recorded[0][2]


async def test_a_quick_job_is_recorded_ok(monkeypatch):
    recorded = []

    async def capture(job_id, started, status, detail):
        recorded.append(status)

    async def quick():
        return None

    monkeypatch.setattr(sched, "_record_run", capture)
    await sched._recorded({"id": "q", "gate": lambda: (True, ""), "func": quick})()
    assert recorded == ["OK"]


async def test_a_slow_symbol_fetch_times_out(monkeypatch):
    def slow(_symbol):
        import time

        time.sleep(1)
        return []

    monkeypatch.setattr(intraday, "_fetch_sync", slow)
    monkeypatch.setattr(intraday, "FETCH_TIMEOUT_SECONDS", 0.05)
    with pytest.raises(asyncio.TimeoutError):
        await intraday.fetch_bars("SLOW")
