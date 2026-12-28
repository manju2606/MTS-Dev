from datetime import date

import pytest

from app.services import agentic_btst_calls_service as C


def test_levels_one_atr_stop_two_atr_target():
    lv = C.levels(100.0, 2.0)
    assert (lv["stop"], lv["target"], round(lv["target_pct"], 2)) == (98.0, 104.0, 4.0)


def test_one_session_stop_fills_at_the_open_on_a_gap():
    r = C.resolve_path(98.0, 104.0, [(96.0, 97.0, 95.0, 96.5)], 1)
    assert (r.status, r.exit_price, r.exit_index) == ("STOP", 96.0, 0)


def test_target_touch_ends_the_call_at_the_target():
    r = C.resolve_path(98.0, 104.0, [(101.0, 105.0, 100.5, 104.5)], 1)
    assert (r.status, r.exit_price) == ("TARGET", 104.0)


def test_same_session_stop_and_target_counts_as_stop():
    r = C.resolve_path(98.0, 104.0, [(101.0, 105.0, 97.0, 101.0)], 1)
    assert r.status == "STOP"


def test_no_touch_within_hold_exits_at_last_close():
    bars = [(100.0, 101.0, 99.5, 100.5)] * 3
    r = C.resolve_path(98.0, 104.0, bars, 3)
    assert (r.status, r.exit_price, r.exit_index) == ("TIME", 100.5, 2)


def test_swing_stays_open_until_the_hold_completes():
    bars = [(100.0, 101.0, 99.5, 100.5)] * 5
    assert C.resolve_path(98.0, 104.0, bars, 15) is None


def test_swing_stop_inside_the_hold_is_found_on_its_session():
    bars = [(100.0, 101.0, 99.5, 100.5), (100.0, 100.5, 97.0, 98.0)]
    r = C.resolve_path(98.0, 104.0, bars, 15)
    assert (r.status, r.exit_index) == ("STOP", 1)


def test_return_is_from_the_call_price():
    assert C.return_pct(100.0, 104.0) == pytest.approx(4.0)


def test_period_windows():
    today = date(2026, 12, 23)
    assert C.window_start("day", today) == today
    assert C.window_start("week", today) == date(2026, 12, 16)
    with pytest.raises(ValueError):
        C.window_start("decade", today)


def test_session_after_skips_weekends():
    # 2026-12-25 is a Friday; the next session after a Thursday skips the weekend
    assert C.session_after(date(2026, 12, 24), 1) >= date(2026, 12, 25)
