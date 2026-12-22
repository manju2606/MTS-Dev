import numpy as np
import pandas as pd

from app.domain.services.agentic_paper import research as rs


def _hist(n: int, drift: float = 0.001, seed: int = 5) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.012, n)))
    idx = pd.bdate_range("2025-01-01", periods=n)
    return pd.DataFrame(
        {
            "open": close * 0.998,
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "volume": rng.integers(800_000, 1_200_000, n).astype(float),
        },
        index=idx,
    )


def test_buy_levels_sit_on_the_right_side_of_entry():
    lv = rs.trade_levels("BUY", 100.0, 2.0)
    assert lv.stop < 100 < lv.target1 < lv.target2
    assert lv.risk_reward == 2.0


def test_sell_levels_mirror_buy():
    lv = rs.trade_levels("SELL", 100.0, 2.0)
    assert lv.target2 < lv.target1 < 100 < lv.stop


def test_no_levels_without_atr_or_price():
    assert rs.trade_levels("BUY", 100.0, None) is None
    assert rs.trade_levels("BUY", 0.0, 2.0) is None
    assert rs.trade_levels("HOLD", 100.0, 2.0) is None


def test_snapshot_from_history_is_consistent():
    h = _hist(300)
    s = rs.snapshot_from_history("ABC", h)
    assert s is not None and s.symbol == "ABC"
    assert s.ltp == float(h["close"].iloc[-1])
    assert s.ma20 is not None and s.ma50 is not None and s.ma200 is not None
    assert s.high52 >= s.ltp >= s.low52
    assert 0 <= s.pos52 <= 100


def test_snapshot_refuses_short_history():
    assert rs.snapshot_from_history("ABC", _hist(10)) is None


def test_expected_rr_is_capped_and_safe():
    assert rs.expected_rr(10.0, 1.0) == 3.0
    assert rs.expected_rr(1.0, None) == 0.0
    assert 0 < rs.expected_rr(1.5, 1.0) < 3.0


def test_rsi_bounds():
    v = rs.rsi14(_hist(100)["close"])
    assert 0 <= v <= 100
