from app.domain.services.intraday import signals as S
from app.services import agentic_intraday_service as intraday


def _bars(n, drift=0.0005, vol=1000.0, last_vol=None):
    # Pullbacks in the pattern keep RSI realistic; a pure ramp reads RSI 100 (overbought).
    bars, p = [], 100.0
    for i in range(n):
        p *= (1 + drift) * (1 + 0.001 * (-1) ** i)
        bars.append(S.Bar(p * 0.999, p * 1.001, p * 0.998, p, vol))
    if last_vol is not None:
        b = bars[-1]
        bars[-1] = S.Bar(b.open, b.high, b.low, b.close, last_vol)
    return bars


def _sig(strategy, side="BUY"):
    return S.Signal(strategy, side, 100.0, 99.0, 102.5, {})


def test_strong_uptrend_with_volume_confirms():
    ok, why = intraday.confirm_setup(_bars(40, last_vol=3000.0), [_sig("vwap_breakout")])
    assert ok, why


def test_weak_volume_is_refused():
    ok, why = intraday.confirm_setup(_bars(40, last_vol=1100.0), [_sig("vwap_breakout")])
    assert not ok and "volume" in why


def test_single_signal_needs_strong_volume():
    ok, why = intraday.confirm_setup(_bars(40, last_vol=2000.0), [_sig("vwap_breakout")])
    assert not ok and "single signal" in why


def test_two_strategies_agreeing_is_enough_at_moderate_volume():
    ok, why = intraday.confirm_setup(
        _bars(40, last_vol=2000.0), [_sig("vwap_breakout"), _sig("ema_crossover")]
    )
    assert ok, why


def test_buy_against_a_downtrend_is_refused():
    ok, why = intraday.confirm_setup(
        _bars(40, drift=-0.0008, last_vol=3000.0), [_sig("vwap_breakout")]
    )
    assert not ok and "trend" in why


def test_too_few_bars_is_refused():
    ok, _ = intraday.confirm_setup(_bars(10), [_sig("vwap_breakout")])
    assert not ok
