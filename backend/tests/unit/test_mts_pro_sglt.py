import pytest

from app.mts_pro import sglt


def _row(i, o, h, lo, c):
    return [f"2026-01-{i:02d}", o, h, lo, c, 1000.0]


@pytest.fixture
def always_pass(monkeypatch):
    monkeypatch.setattr(
        sglt,
        "gates_on",
        lambda closes, idx: {
            "score": 100,
            "g1_above_200d": True,
            "g2_rsi_low": True,
            "g3_index_above_50d": True,
            "rsi14": 30.0,
        },
    )


def test_levels_are_five_and_ten_percent_below_reference():
    assert sglt.levels(100.0) == (95.0, 90.0)


def test_rsi_is_100_for_only_rises_and_low_for_only_falls():
    rising = [100 + i for i in range(30)]
    falling = [100 - i for i in range(30)]
    assert sglt.rsi(rising) == 100.0
    assert sglt.rsi(falling) < 5


def test_target_exit_takes_half_at_reference_and_rest_at_final_target(always_pass):
    rows = [
        _row(1, 100, 101, 99, 100),  # reference day
        _row(2, 96, 96, 94, 95),  # Level 1 touched: entry at 95
        _row(3, 96, 101, 96, 99),  # reference 100 reached: half sold
        _row(4, 100, 106, 100, 105),  # final target 105 reached
    ]
    trades = sglt.simulate(rows, {})
    assert len(trades) == 1
    t = trades[0]
    assert t["reason"] == "TARGET"
    assert t["partial_taken"] is True
    assert t["entry"] == 95.0 and t["exit"] == 105.0
    expected = 0.5 * (100 / 95 - 1) + 0.5 * (105 / 95 - 1)
    assert t["return_pct"] == pytest.approx(expected * 100 - sglt.COST_PCT, abs=0.01)


def test_stop_at_level_two_loses_the_full_position(always_pass):
    rows = [
        _row(1, 100, 101, 99, 100),
        _row(2, 96, 96, 94, 95),  # entry 95
        _row(3, 94, 95, 89, 90),  # low 89 breaches Level 2 (90): stopped at 90
    ]
    trades = sglt.simulate(rows, {})
    assert len(trades) == 1
    assert trades[0]["reason"] == "STOP"
    assert trades[0]["exit"] == 90.0
    assert trades[0]["return_pct"] == pytest.approx((90 / 95 - 1) * 100 - sglt.COST_PCT, abs=0.01)


def test_no_entry_when_the_rule_score_is_below_the_minimum(monkeypatch):
    monkeypatch.setattr(sglt, "MIN_SCORE", 67)
    monkeypatch.setattr(
        sglt,
        "gates_on",
        lambda closes, idx: {
            "score": 33,
            "g1_above_200d": False,
            "g2_rsi_low": True,
            "g3_index_above_50d": False,
            "rsi14": 30.0,
        },
    )
    rows = [_row(1, 100, 101, 99, 100), _row(2, 96, 96, 94, 95)]
    assert sglt.simulate(rows, {}) == []


def test_index_filter_uses_only_closes_up_to_that_day():
    closes = {f"2026-01-{i:02d}": 100.0 + i for i in range(1, 61)}
    ok = sglt.index_trend_ok(closes)
    # A steadily rising index is above its 50-day average once there are 50 closes.
    assert ok["2026-01-60"] is True
    assert ok["2026-01-10"] is False  # not enough history yet


def test_scan_reports_touched_today_when_low_reaches_level_one_from_yesterdays_close(always_pass):
    rows = [_row(i, 100, 101, 99, 100) for i in range(1, 5)] + [_row(5, 97, 97, 94, 96)]
    scan = sglt.scan_one("TEST", rows, index_ok_today=True)
    assert scan["trigger"] == "TOUCHED_TODAY"
    assert scan["level1"] == pytest.approx(96 * 0.95, abs=0.01)
    assert scan["entry_gate"] == "PASS"
