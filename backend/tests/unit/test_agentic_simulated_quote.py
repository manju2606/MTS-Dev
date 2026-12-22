from datetime import datetime, timedelta
from decimal import Decimal as D

from app.domain.services.agentic_paper.execution import simulated_quote
from app.services.agentic_paper_scanner import IST, _nse_age_seconds


def test_simulated_quote_brackets_last_price_by_half_spread():
    q = simulated_quote(ltp=D("1000"), volume=5000, age_seconds=3.0, half_spread_pct=D("0.05"))
    assert q.bid < D("1000") < q.ask
    assert q.ask - D("1000") == D("1000") - q.bid  # symmetric around the last price


def test_simulated_quote_without_price_has_no_touch():
    q = simulated_quote(ltp=D("0"), volume=None, age_seconds=None, half_spread_pct=D("0.05"))
    assert q.bid is None and q.ask is None


def test_nse_timestamp_age_is_positive_for_past_time():
    past = (
        (datetime.now(IST) - timedelta(minutes=5))
        .replace(tzinfo=None)
        .strftime("%Y-%m-%d %H:%M:%S")
    )
    age = _nse_age_seconds(past)
    assert age is not None and 250 < age < 400


def test_unreadable_nse_timestamp_is_unknown_not_fresh():
    assert _nse_age_seconds("not a time") is None
    assert _nse_age_seconds(None) is None
