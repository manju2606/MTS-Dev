from datetime import date

import pytest

from app.services import agentic_btst_calls_service as C


def test_levels_are_one_atr_stop_and_two_atr_target():
    lv = C.levels(100.0, 2.0)
    assert lv["stop"] == pytest.approx(98.0)
    assert lv["target"] == pytest.approx(104.0)
    assert lv["target_pct"] == pytest.approx(4.0)


def test_stop_touch_exits_at_the_stop():
    r = C.resolve_next_session(100.0, 98.0, 104.0, (101.0, 103.0, 97.5, 100.0))
    assert (r.status, r.exit_price) == ("STOP", 98.0)


def test_gap_below_the_stop_fills_at_the_open():
    r = C.resolve_next_session(100.0, 98.0, 104.0, (96.0, 97.0, 95.0, 96.5))
    assert (r.status, r.exit_price) == ("STOP", 96.0)


def test_target_touch_exits_at_the_target():
    r = C.resolve_next_session(100.0, 98.0, 104.0, (101.0, 105.0, 100.5, 104.5))
    assert (r.status, r.exit_price) == ("TARGET", 104.0)


def test_same_bar_stop_and_target_counts_as_stop():
    r = C.resolve_next_session(100.0, 98.0, 104.0, (101.0, 105.0, 97.0, 101.0))
    assert r.status == "STOP"


def test_no_touch_exits_at_the_close():
    r = C.resolve_next_session(100.0, 98.0, 104.0, (101.0, 102.0, 100.0, 101.5))
    assert (r.status, r.exit_price) == ("TIME", 101.5)


def test_return_is_measured_from_the_call_price():
    assert C.return_pct(100.0, 104.0) == pytest.approx(4.0)


def test_period_windows():
    today = date(2026, 12, 23)
    assert C.window_start("day", today) == today
    assert C.window_start("week", today) == date(2026, 12, 16)
    assert C.window_start("month", today) == date(2026, 11, 23)
    assert C.window_start("year", today) == date(2025, 12, 23)
    with pytest.raises(ValueError):
        C.window_start("decade", today)
