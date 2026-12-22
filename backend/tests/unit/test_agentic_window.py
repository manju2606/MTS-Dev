from datetime import datetime
from zoneinfo import ZoneInfo

from app.domain.services.agentic_paper.calendar import next_market_open

IST = ZoneInfo("Asia/Kolkata")


def test_before_open_on_trading_day_opens_today():
    assert next_market_open(datetime(2026, 12, 22, 8, 0, tzinfo=IST)) == datetime(
        2026, 12, 22, 9, 15, tzinfo=IST
    )


def test_after_close_opens_next_trading_day():
    assert next_market_open(datetime(2026, 12, 22, 16, 0, tzinfo=IST)) == datetime(
        2026, 12, 23, 9, 15, tzinfo=IST
    )


def test_friday_evening_opens_monday():
    assert (
        next_market_open(datetime(2026, 12, 25, 16, 0, tzinfo=IST)).date().isoformat()
        == "2026-12-28"
    )


def test_holiday_is_skipped():
    # 25 Dec 2026 is a holiday and 26 Dec is a Saturday, so the next open is Monday the 28th.
    assert (
        next_market_open(datetime(2026, 12, 24, 16, 0, tzinfo=IST)).date().isoformat()
        == "2026-12-28"
    )
