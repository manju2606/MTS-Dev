import math

from app.domain.services.agentic_paper import regime as R


def _series(n, drift, noise=0.004, seed=1, start=100.0):
    import random

    rnd = random.Random(seed)
    closes = [start]
    for _ in range(n - 1):
        closes.append(closes[-1] * (1 + drift + rnd.uniform(-noise, noise)))
    highs = [c * (1 + noise) for c in closes]
    lows = [c * (1 - noise) for c in closes]
    return R.IndexBars(highs=highs, lows=lows, closes=closes)


def test_ema_of_constant_series_is_constant():
    assert all(math.isclose(v, 5.0) for v in R.ema([5.0] * 30, 10))


def test_adx_is_none_without_enough_history_and_high_in_a_clear_trend():
    short = _series(20, 0.01)
    assert R.adx(short.highs, short.lows, short.closes) is None
    trend = _series(200, 0.01, noise=0.001)
    assert R.adx(trend.highs, trend.lows, trend.closes) > 25


def test_strong_uptrend_is_strong_bullish():
    nifty = _series(200, 0.01, noise=0.001)
    bank = _series(200, 0.01, noise=0.001, seed=2)
    out = R.classify(nifty, bank, vix=[12.0] * 200)
    assert out.trend == "strong_bullish"
    assert out.confidence == "high"
    assert "swing_momentum" in out.strategy_hints


def test_downtrend_is_bearish():
    nifty = _series(200, -0.01, noise=0.001)
    bank = _series(200, -0.01, noise=0.001, seed=2)
    out = R.classify(nifty, bank, vix=[12.0] * 200)
    assert out.trend in ("strong_bearish", "weak_bearish")


def test_disagreeing_indices_are_uncertain_and_claim_no_strategy():
    nifty = _series(200, 0.01, noise=0.001)
    bank = _series(200, -0.01, noise=0.001, seed=2)
    out = R.classify(nifty, bank)
    assert out.trend == "uncertain"
    assert out.strategy_hints == []
    assert out.confidence == "low"


def test_too_little_history_is_uncertain():
    out = R.classify(_series(30, 0.01))
    assert out.trend == "uncertain"


def test_high_india_vix_gives_high_volatility():
    nifty = _series(200, 0.0, noise=0.004, seed=3)
    out = R.classify(nifty, None, vix=[22.0] * 200)
    assert out.volatility == "high_volatility"


def test_volatility_expansion_when_recent_atr_jumps():
    calm = _series(190, 0.0, noise=0.001, seed=4)
    wild = _series(10, 0.0, noise=0.02, seed=5, start=calm.closes[-1])
    nifty = R.IndexBars(
        highs=calm.highs + wild.highs, lows=calm.lows + wild.lows, closes=calm.closes + wild.closes
    )
    out = R.classify(nifty, None, vix=[12.0] * 200)
    assert out.volatility in ("volatility_expansion", "high_volatility")


def test_evidence_is_json_safe_even_with_nan_inputs():
    from app.services.agentic_regime_service import _finite

    out = _finite({"a": float("nan"), "b": [1.0, float("inf")], "c": {"d": 2.5}})
    assert out == {"a": None, "b": [1.0, None], "c": {"d": 2.5}}
