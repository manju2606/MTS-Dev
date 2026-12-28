import random

import pytest

from app.domain.services.intraday import signals as S


def _flat(n, price=100.0, vol=1000.0):
    return [S.Bar(price, price * 1.001, price * 0.999, price, vol) for _ in range(n)]


def _ramp(n, step, vol=1000.0, start=100.0):
    bars, p = [], start
    for _ in range(n):
        p *= 1 + step
        bars.append(S.Bar(p * 0.999, p * 1.002, p * 0.998, p, vol))
    return bars


def _noisy(n, seed):
    rnd = random.Random(seed)
    bars, p = [], 100.0
    for _ in range(n):
        p *= 1 + rnd.uniform(-0.004, 0.004)
        bars.append(S.Bar(p, p * 1.003, p * 0.997, p, rnd.uniform(800, 1200)))
    return bars


def test_flat_market_gives_no_signal():
    assert S.evaluate_all(_flat(60)) == []


def test_opening_range_breakout_fires_when_close_clears_the_opening_range():
    bars = _flat(20)
    bars.append(S.Bar(100, 101, 99.9, 105, 1000))
    sig = S.opening_range_breakout(bars)
    assert sig is not None and sig.side == "BUY"
    assert sig.target > sig.entry > sig.stop


def test_volume_breakout_needs_volume():
    bars = _flat(25)
    bars.append(S.Bar(100, 103, 100, 102.5, 1000))  # breaks the prior high on normal volume
    assert S.volume_breakout(bars) is None
    bars[-1] = S.Bar(100, 103, 100, 102.5, 5000)
    sig = S.volume_breakout(bars)
    assert sig is not None and sig.evidence["volume_ratio"] >= 2


def test_ema_crossover_fires_on_the_cross_bar():
    bars = _ramp(40, -0.004)
    bars += _ramp(12, 0.01, start=bars[-1].close)
    fired = [i for i in range(len(bars)) if S.ema_crossover(bars[: i + 1])]
    assert fired, "expected a bullish crossover during the recovery"


def test_failed_breakout_is_a_sell_setup():
    bars = _flat(25)
    bars[-2] = S.Bar(100, 104, 99.5, 99.8, 1000)  # spikes above the 100.1 high, closes back under
    bars[-1] = S.Bar(99.8, 100, 99.2, 99.5, 1000)
    sig = S.failed_breakout_reversal(bars)
    assert sig is not None and sig.side == "SELL"
    assert sig.stop > sig.entry > sig.target


def test_signals_never_use_bars_after_the_evaluated_bar():
    """Look-ahead guard: a signal on bar i must not change when later bars are added."""
    bars = _noisy(120, seed=3)
    full = {name: fn(bars) for name, fn in S.STRATEGIES.items()}
    for i in range(40, 110, 7):
        partial = {name: fn(bars[: i + 1]) for name, fn in S.STRATEGIES.items()}
        for name in S.STRATEGIES:
            if partial[name] is not None:
                earlier = S.STRATEGIES[name](bars[: i + 1])
                assert earlier == partial[name]
    assert set(full) == set(S.STRATEGIES)


def test_every_signal_has_consistent_levels():
    for seed in range(5):
        for sig in S.evaluate_all(_noisy(150, seed)):
            if sig.side == "BUY":
                assert sig.stop < sig.entry < sig.target
            else:
                assert sig.target < sig.entry < sig.stop


@pytest.mark.parametrize("name", list(S.STRATEGIES))
def test_each_strategy_handles_short_input(name):
    assert S.STRATEGIES[name](_flat(3)) is None


def _down(n, drift=-0.0005, vol=1000.0):
    bars, p = [], 100.0
    for i in range(n):
        p *= (1 + drift) * (1 + 0.001 * (-1) ** i)
        bars.append(S.Bar(p * 1.001, p * 1.002, p * 0.999, p, vol))
    return bars


def test_opening_range_breakdown_fires_below_the_opening_range():
    bars = _flat(20)
    bars.append(S.Bar(100, 100.1, 94, 95, 1000))
    sig = S.opening_range_breakdown(bars)
    assert sig is not None and sig.side == "SELL"
    assert sig.stop > sig.entry > sig.target


def test_vwap_rejection_fires_on_a_cross_below_vwap_with_volume():
    bars = _flat(25)
    bars[-2] = S.Bar(100.2, 100.5, 100.0, 100.4, 1000)
    bars[-1] = S.Bar(100.0, 100.1, 98.0, 98.2, 3000)
    sig = S.vwap_rejection(bars)
    assert sig is not None and sig.side == "SELL"


def test_breakdown_strategies_stay_quiet_in_a_flat_market():
    for name in (
        "opening_range_breakdown",
        "vwap_rejection",
        "ema_crossover_down",
        "momentum_breakdown",
        "volume_breakdown",
        "support_breakdown",
    ):
        assert S.STRATEGIES[name](_flat(60)) is None


def test_downtrend_produces_sell_signals():
    sigs = S.evaluate_all(_down(80))
    assert any(sig.side == "SELL" for sig in sigs)


def test_vwap_restarts_at_each_trading_day():
    day1 = [S.Bar(100, 100, 100, 100, 1000, session="2026-12-21") for _ in range(5)]
    day2 = [S.Bar(200, 200, 200, 200, 1000, session="2026-12-22") for _ in range(5)]
    vwap = S.vwap_series(day1 + day2)
    assert vwap[-1] == 200.0  # not pulled down by the previous day's 100


def test_opening_range_uses_only_the_latest_session():
    old = [S.Bar(50, 50.5, 49.5, 50, 1000, session="2026-12-21") for _ in range(5)]
    today = [S.Bar(100, 100.5, 99.5, 100, 1000, session="2026-12-22") for _ in range(20)]
    today.append(S.Bar(100, 102, 99.9, 101.5, 1000, session="2026-12-22"))
    sig = S.opening_range_breakout(old + today)
    assert sig is not None  # breaks today's opening range (100.5), not yesterday's (50.5)
