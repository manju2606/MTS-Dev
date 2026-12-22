from datetime import datetime
from zoneinfo import ZoneInfo

from app.domain.services.agentic_paper.calendar import is_market_hours

IST = ZoneInfo("Asia/Kolkata")


def _at(y, mo, d, h, mi):
    return datetime(y, mo, d, h, mi, tzinfo=IST)


def test_before_open_is_closed():
    assert not is_market_hours(_at(2026, 12, 22, 9, 0))
    assert not is_market_hours(_at(2026, 12, 22, 9, 14))


def test_session_is_open_from_0915_to_1530():
    assert is_market_hours(_at(2026, 12, 22, 9, 15))
    assert is_market_hours(_at(2026, 12, 22, 12, 0))
    assert is_market_hours(_at(2026, 12, 22, 15, 29))


def test_after_close_is_closed():
    assert not is_market_hours(_at(2026, 12, 22, 15, 30))
    assert not is_market_hours(_at(2026, 12, 22, 15, 55))


def test_weekends_and_holidays_are_closed():
    assert not is_market_hours(_at(2026, 12, 26, 11, 0))  # Saturday
    assert not is_market_hours(_at(2026, 12, 25, 11, 0))  # Christmas
