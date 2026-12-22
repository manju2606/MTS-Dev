from app.domain.services.nse_mcp.horizons import HORIZONS, StockSnapshot, evaluate, screen


def _spec(key):
    return next(h for h in HORIZONS if h.key == key)


def _uptrend(**over):
    base = dict(
        symbol="TEST",
        ltp=110.0,
        open=105.0,
        high=111.0,
        low=104.0,
        prev_close=104.5,
        pct_change=3.0,
        volume=2e6,
        avg_volume=2e6,
        volume_vs_avg_pct=40.0,
        ma20=102.0,
        ma50=98.0,
        ma200=85.0,
        high52=112.0,
        low52=60.0,
        pos52=85.0,
        perf_1w=4.0,
        perf_1m=8.0,
        perf_6m=20.0,
        perf_1y=35.0,
        ann_vol_pct=30.0,
    )
    base.update(over)
    return StockSnapshot(**base)


def test_swing_long_listed_with_consistent_levels():
    idea = evaluate(_uptrend(), _spec("swing"))
    assert idea is not None
    assert idea.signal == "BUY"
    assert idea.stop_loss < idea.entry_price < idea.target
    assert idea.risk_reward_ratio == 2.0
    assert idea.confidence == 0.9  # all five rules met, capped at 0.9


def test_missing_data_counts_as_failed_rule():
    snap = _uptrend(perf_1m=None, ann_vol_pct=None)
    idea = evaluate(snap, _spec("swing"))
    assert idea is not None
    failed = [r.label for r in idea.rules if not r.passed]
    assert any("1-month" in f for f in failed)
    assert any("volatility" in f for f in failed)
    assert idea.signal == "HOLD"  # 3/5 = 0.6 < 0.75


def test_short_setup_levels_are_above_entry():
    snap = _uptrend(
        ltp=90.0,
        ma20=95.0,
        ma50=100.0,
        perf_1w=-3.0,
        perf_1m=-7.0,
        pos52=20.0,
        ann_vol_pct=28.0,
    )
    idea = evaluate(snap, _spec("short"))
    assert idea is not None
    assert idea.signal == "SELL"
    assert idea.stop_loss > idea.entry_price > idea.target


def test_intraday_long_requires_day_range_position():
    snap = _uptrend(ltp=105.0, pct_change=1.5, open=104.0)  # mid-range: (105-104)/(111-104) ~ 0.14
    idea = evaluate(snap, _spec("intraday_long"))
    assert idea is not None
    assert idea.signal == "HOLD"


def test_screen_returns_only_listed_sorted_by_confidence():
    strong = _uptrend(symbol="STRONG")
    weak = _uptrend(symbol="WEAK", perf_1m=-1.0, perf_1w=-1.0, pos52=10.0, ann_vol_pct=None)
    out = screen([weak, strong], "swing")
    assert [i.symbol for i in out] == ["STRONG"]
    assert all(i.signal != "HOLD" for i in out)
