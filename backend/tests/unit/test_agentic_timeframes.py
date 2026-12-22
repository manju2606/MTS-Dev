import random

import pytest

from app.domain.services.agentic_paper import timeframes as T


def _bars(n, drift, seed=1, noise=0.001, start=100.0):
    rnd = random.Random(seed)
    closes = [start]
    for _ in range(n - 1):
        closes.append(closes[-1] * (1 + drift + rnd.uniform(-noise, noise)))
    return T.TimeframeBars(
        highs=[c * 1.002 for c in closes],
        lows=[c * 0.998 for c in closes],
        closes=closes,
        volumes=[1000.0] * n,
    )


def test_default_weights_match_the_spec_and_sum_to_one():
    assert T.DEFAULT_WEIGHTS == {"1W": 0.20, "1D": 0.25, "1H": 0.20, "15m": 0.20, "5m": 0.15}
    assert abs(sum(T.DEFAULT_WEIGHTS.values()) - 1.0) < 1e-9


def test_all_timeframes_up_is_bullish_and_complete():
    frames = {tf: _bars(200, 0.01, seed=i) for i, tf in enumerate(T.DEFAULT_WEIGHTS)}
    out = T.alignment(frames)
    assert out["label"] == "bullish"
    assert out["alignment_score"] > 0.8
    assert out["incomplete"] is False


def test_all_timeframes_down_is_bearish():
    frames = {tf: _bars(200, -0.01, seed=i) for i, tf in enumerate(T.DEFAULT_WEIGHTS)}
    assert T.alignment(frames)["label"] == "bearish"


def test_disagreeing_timeframes_are_mixed():
    frames = {
        "1W": _bars(200, 0.01),
        "1D": _bars(200, -0.01, seed=2),
        "1H": _bars(200, 0.01, seed=3),
        "15m": _bars(200, -0.01, seed=4),
        "5m": _bars(200, 0.0, noise=0.0005, seed=5),
    }
    out = T.alignment(frames)
    assert out["label"] == "mixed"


def test_missing_timeframe_is_excluded_and_weight_is_shared_out():
    frames = {tf: _bars(200, 0.01, seed=i) for i, tf in enumerate(["1W", "1D", "1H", "15m"])}
    out = T.alignment(frames)
    assert out["excluded_timeframes"] == ["5m"]
    assert out["incomplete"] is True
    assert out["weight_used"] == pytest.approx(0.85)
    assert out["label"] == "bullish"


def test_short_history_is_marked_incomplete_not_guessed():
    out = T.alignment({"1D": _bars(20, 0.01)})
    assert out["timeframes"]["1D"]["status"] == "incomplete"
    assert out["label"] == "insufficient_data"
    assert out["alignment_score"] is None


def test_weights_must_sum_to_one():
    with pytest.raises(ValueError):
        T.alignment({}, weights={"1D": 0.5, "1H": 0.2})


def test_evidence_is_returned_per_timeframe():
    out = T.alignment({"1D": _bars(200, 0.01)})
    ev = out["timeframes"]["1D"]
    for key in (
        "trend",
        "ema20",
        "ema50",
        "adx14",
        "rsi14",
        "macd_hist",
        "atr14_pct",
        "support_20",
        "resistance_20",
        "breakout",
        "relative_volume",
    ):
        assert key in ev
    assert ev["breakout"] in ("above_20_high", "below_20_low", "inside_range")
