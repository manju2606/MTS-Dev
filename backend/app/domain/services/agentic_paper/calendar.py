"""NSE trading calendar for the paper agent. Pure, no I/O.

The holiday list is copied from the 2026 approximation in api/v1/calendar.py and must be
verified against the official NSE holiday circular before relying on it for a new year.
Weekends are always non-trading days.
"""

from __future__ import annotations

from datetime import date

NSE_HOLIDAYS = {
    date(2026, 1, 26),  # Republic Day
    date(2026, 3, 13),  # Holi
    date(2026, 4, 3),  # Good Friday
    date(2026, 4, 14),  # Dr. Ambedkar Jayanti
    date(2026, 5, 1),  # Maharashtra Day
    date(2026, 8, 15),  # Independence Day
    date(2026, 10, 2),  # Gandhi Jayanti
    date(2026, 10, 20),  # Diwali Laxmi Pujan
    date(2026, 11, 4),  # Gurunanak Jayanti
    date(2026, 12, 25),  # Christmas
}


def is_trading_day(day: date) -> bool:
    return day.weekday() < 5 and day not in NSE_HOLIDAYS


MARKET_OPEN = (9, 15)
MARKET_CLOSE = (15, 30)


def is_market_hours(moment) -> bool:
    """True only during the NSE cash session (09:15 to 15:30 IST) on a trading day.

    `moment` must be an aware datetime in Asia/Kolkata. Outside this window NSE prices are the
    last session's, so the paper engine does not place or exit trades.
    """
    if not is_trading_day(moment.date()):
        return False
    minutes = moment.hour * 60 + moment.minute
    return MARKET_OPEN[0] * 60 + MARKET_OPEN[1] <= minutes < MARKET_CLOSE[0] * 60 + MARKET_CLOSE[1]
