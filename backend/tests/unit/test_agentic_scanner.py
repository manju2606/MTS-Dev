import pytest

from app.domain.services.agentic_paper.scanner import bearish_components, bullish_components
from app.domain.services.agentic_paper.scoring import ai_score
from app.domain.services.nse_mcp.horizons import StockSnapshot
from app.services.agentic_paper_scanner import validate_universe


def _uptrend() -> StockSnapshot:
    return StockSnapshot(
        symbol="UP",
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


def test_uptrend_scores_high_bullish_and_low_bearish():
    s = _uptrend()
    bull = ai_score(bullish_components(s, breadth_up_pct=60.0, rr=2.5)).total
    bear = ai_score(bearish_components(s, breadth_up_pct=60.0, rr=2.5)).total
    assert bull > bear
    assert bull >= 75


def test_missing_data_scores_zero_not_inflated():
    empty = StockSnapshot(symbol="X")
    assert ai_score(bullish_components(empty, breadth_up_pct=None, rr=None)).total == 0


def test_news_component_is_always_zero():
    assert bullish_components(_uptrend(), breadth_up_pct=80.0, rr=3.0)["news_events"] == 0.0


def test_universe_limits_enforced():
    assert validate_universe([" tcs ", "TCS", "infy"]) == ["TCS", "INFY"]
    with pytest.raises(ValueError):
        validate_universe([])
    with pytest.raises(ValueError):
        validate_universe([f"S{i}" for i in range(101)])
    assert len(validate_universe([f"S{i}" for i in range(100)])) == 100
