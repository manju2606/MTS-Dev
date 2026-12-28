import pytest

from app.domain.services.mts_pro import indicators as I


def test_ema_of_a_constant_is_the_constant():
    assert I.ema([5.0] * 30, 9)[-1] == pytest.approx(5.0)


def test_atr_of_constant_range_bars_is_the_range():
    highs = [10.5] * 30
    lows = [9.5] * 30
    closes = [10.0] * 30
    assert I.atr_series(highs, lows, closes)[-1] == pytest.approx(1.0)


def test_rsi_rises_on_a_rising_series():
    closes = [100 + i for i in range(30)]
    assert I.rsi(closes) == pytest.approx(100.0)


def test_vwap_restarts_each_session():
    a = [I.Bar(10, 10, 10, 10, 100, session="d1")]
    b = [I.Bar(20, 20, 20, 20, 100, session="d2")]
    assert I.vwap_series(a + b)[-1] == pytest.approx(20.0)


def test_latest_session_takes_only_today():
    bars = [
        I.Bar(1, 1, 1, 1, 1, session="d1"),
        I.Bar(2, 2, 2, 2, 1, session="d2"),
        I.Bar(3, 3, 3, 3, 1, session="d2"),
    ]
    assert len(I.latest_session(bars)) == 2


def test_adx_needs_enough_history():
    assert I.adx([1.0] * 5, [0.5] * 5, [0.8] * 5) is None
