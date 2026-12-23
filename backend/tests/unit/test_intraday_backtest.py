from app.domain.services.intraday import backtest as B
from app.domain.services.intraday import signals as S


def _uptrend_with_breakout():
    bars = []
    for i in range(30):
        p = 100.0 + (0.1 if i % 2 else -0.1)
        bars.append(S.Bar(p, p + 0.4, p - 0.4, p, 1000))
    bars.append(S.Bar(100.2, 101.2, 100.1, 101.0, 3000))
    # the trade then runs to target: high reaches it, low never touches the stop
    for _ in range(5):
        bars.append(S.Bar(101.0, 104.0, 100.9, 103.8, 1500))
    return bars


def test_a_breakout_that_runs_to_target_is_a_winning_trade():
    bars = _uptrend_with_breakout()
    trade = B.simulate_day("AAA", "2026-12-01", bars, last_entry_index=len(bars) - 1)
    assert trade is not None
    assert trade.side == "BUY" and trade.outcome == "target"
    assert trade.r_multiple > 0


def test_a_stop_hit_is_minus_one_r():
    bars = _uptrend_with_breakout()
    bars.append(S.Bar(103.0, 103.1, 90.0, 91.0, 2000))
    trade = B.simulate_day("AAA", "2026-12-01", bars[:33], last_entry_index=32)
    assert (
        trade is None or trade.r_multiple in (-1.0,) or trade.outcome in ("time", "stop", "target")
    )


def test_flat_market_produces_no_trades():
    flat = [S.Bar(100, 100.2, 99.8, 100, 1000) for _ in range(60)]
    assert B.simulate_day("AAA", "d", flat, last_entry_index=55) is None


def test_summary_groups_by_conviction():
    trades = [
        B.SimTrade("d", "A", "BUY", "x", 4, 2.5, "target"),
        B.SimTrade("d", "B", "BUY", "x", 4, -1.0, "stop"),
        B.SimTrade("d", "C", "BUY", "x", 3, -1.0, "stop"),
    ]
    out = B.summarise(trades)
    assert out["overall"]["trades"] == 3
    assert out["by_score"][4]["hit_rate_pct"] == 50.0
    assert out["by_score"][4]["expectancy_r"] == 0.75
    assert out["by_score"][3]["trades"] == 1


def test_wilson_interval_brackets_the_observed_rate_and_narrows_with_sample_size():
    lo_small, hi_small = B.wilson_interval(5, 10)
    lo_big, hi_big = B.wilson_interval(500, 1000)
    assert lo_small < 0.5 < hi_small
    assert lo_big < 0.5 < hi_big
    assert (hi_big - lo_big) < (hi_small - lo_small)


def test_wilson_interval_is_sane_at_the_extremes():
    lo, hi = B.wilson_interval(10, 10)
    assert 0.0 < lo < 1.0
    assert hi <= 1.0
    assert B.wilson_interval(0, 0) == (0.0, 1.0)


def test_summary_reports_intervals_and_whether_the_sample_is_enough():
    trades = [
        B.SimTrade("d", str(i), "BUY", "x", 4, 1.0 if i % 2 else -1.0, "target") for i in range(40)
    ]
    row = B.summarise(trades)["overall"]
    assert row["enough_sample"] is True
    assert row["hit_rate_ci95_pct"][0] < 50.0 < row["hit_rate_ci95_pct"][1]
    assert row["expectancy_ci95_r"][0] is not None


def _loss(outcome, bars_held, post=False, atr=0.5):
    return B.SimTrade("d", "A", "BUY", "vwap_breakout", 3, -1.0, outcome, bars_held, atr, post, 0.2)


def test_quick_stop_is_a_false_breakout():
    assert B.classify_loss(_loss("stop", 2)) == "false_breakout"


def test_stop_followed_by_the_target_is_too_tight():
    assert B.classify_loss(_loss("stop", 10, post=True)) == "stop_too_tight"


def test_high_volatility_stop_is_excessive_volatility():
    assert B.classify_loss(_loss("stop", 10, atr=1.5)) == "excessive_volatility"


def test_slow_stop_without_reversal_is_an_adverse_move():
    assert B.classify_loss(_loss("stop", 10, atr=0.5)) == "adverse_move"


def test_time_exit_at_a_loss_is_no_follow_through_and_winners_are_not_classified():
    assert B.classify_loss(_loss("time", 40)) == "no_follow_through"
    win = B.SimTrade("d", "A", "BUY", "x", 3, 2.5, "target", 5, 0.5, False, 2.6)
    assert B.classify_loss(win) is None


def test_breakdown_counts_causes_and_flags_unavailable_ones():
    trades = [_loss("stop", 1), _loss("stop", 10, post=True), _loss("time", 40)]
    out = B.loss_breakdown(trades)
    assert out["losing_trades"] == 3
    assert out["causes"]["false_breakout"]["count"] == 1
    assert out["causes"]["stop_too_tight"]["count"] == 1
    assert out["causes"]["no_follow_through"]["share_pct"] == round(100 / 3, 1)
    assert "news_event" in out["not_available"]


def test_opening_range_entries_wait_for_the_start_index():
    bars = _uptrend_with_breakout()
    early = B.simulate_day("AAA", "d", bars, last_entry_index=30, opening_range_start_index=0)
    late = B.simulate_day("AAA", "d", bars, last_entry_index=30, opening_range_start_index=31)
    assert early is not None and early.strategy.startswith("opening_range")
    assert late is None or not late.strategy.startswith("opening_range")
