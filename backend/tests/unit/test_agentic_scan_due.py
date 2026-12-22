import asyncio
from datetime import timedelta

from app.services import agentic_paper_service as svc
from app.services import agentic_scheduler as sch


class _Db:
    def __init__(self, last):
        self._last = last

    async def scalar(self, _query):
        return self._last


def _run(last):
    return asyncio.run(sch._scan_due(_Db(last)))


def test_first_scan_is_always_due():
    assert _run(None) is True


def test_recent_scan_is_not_due_and_old_scan_is_due():
    now = svc._now()
    assert _run(now - timedelta(minutes=3)) is False
    assert _run(now - timedelta(minutes=12)) is True
