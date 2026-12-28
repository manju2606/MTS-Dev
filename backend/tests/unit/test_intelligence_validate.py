from app.domain.services.intelligence import btst as BT
from app.domain.services.intelligence import swing as SW
from app.domain.services.intelligence import validate as V


def _series(n, price=100.0):
    return V.DailySeries(
        [price] * n, [price * 1.01] * n, [price * 0.99] * n, [price] * n, [1000.0] * n
    )


def test_a_flat_market_gives_no_btst_trades():
    assert V.btst_trade(_series(120), 100) is None


def test_btst_stop_hit_is_minus_one_r(monkeypatch):
    s = _series(120)
    monkeypatch.setattr(BT, "btst_score", lambda b: {"eligible": True})
    s.lows[101] = 0.0  # next day's low pierces the stop
    trade = V.btst_trade(s, 100)
    assert trade is not None and trade.outcome == "stop" and trade.r_multiple == -1.0


def test_btst_target_hit_is_plus_two_r(monkeypatch):
    s = _series(120)
    monkeypatch.setattr(BT, "btst_score", lambda b: {"eligible": True})
    s.highs[101] = 1000.0  # next day trades through the target
    trade = V.btst_trade(s, 100)
    assert trade is not None and trade.outcome == "target" and trade.r_multiple == 2.0


def test_swing_needs_a_full_hold_window():
    assert V.swing_trade(_series(120), 110, [100.0] * 120) is None


def test_swing_stop_hit_is_minus_one_r(monkeypatch):
    s = _series(260)
    monkeypatch.setattr(
        SW, "swing_score", lambda w, i: {"eligible": True, "levels": {"stop": 99.0}}
    )
    s.lows[101] = 50.0
    trade = V.swing_trade(s, 100, [100.0] * 260)
    assert trade is not None and trade.outcome == "stop" and trade.r_multiple == -1.0
