from app.domain.services.intraday.signals import Bar
from app.domain.services.mts_pro import backtest as BT
from app.domain.services.mts_pro.strategies import AGENTS, AgentSignal


def _flat(n=60, price=100.0):
    return [
        Bar(price, price + 0.2, price - 0.2, price, 1000.0, session="2026-12-22") for _ in range(n)
    ]


def test_all_six_agents_are_registered():
    assert set(AGENTS) == {
        "ORB",
        "VWAP_PULLBACK",
        "MOMENTUM_BREAKOUT",
        "EMA_TREND",
        "RSI_REVERSION",
        "SUPERTREND_ADX",
    }


def test_flat_market_produces_no_signal():
    for name, fn in AGENTS.items():
        assert fn(_flat()) is None, name


def test_agents_do_not_see_future_bars():
    bars = _flat()
    bars[-1] = Bar(100.0, 150.0, 60.0, 149.0, 9_000_000.0, session="2026-12-22")  # huge future move
    prefix = bars[:-1]
    for name, fn in AGENTS.items():
        assert fn(prefix) is None, name


def test_stop_and_target_for_a_buy_fill():
    sig = AgentSignal("X", "BUY", 100.0, 99.0, 102.0, 1.0)
    bars = [
        Bar(100, 100.5, 99.5, 100, 1, session="d"),
        Bar(100, 102.5, 99.8, 102.2, 1, session="d"),
    ]
    outcome, price = BT._simulate(sig, 100.0, bars, 0)
    assert (outcome, price) == ("TARGET", 102.0)


def test_stop_wins_when_both_levels_touch_in_one_bar():
    sig = AgentSignal("X", "BUY", 100.0, 99.0, 102.0, 1.0)
    bars = [Bar(100, 102.5, 98.5, 100, 1, session="d")]
    outcome, price = BT._simulate(sig, 100.0, bars, 0)
    assert outcome == "STOP" and price == 99.0


def test_summary_expectancy_and_profit_factor():
    trades = [
        BT.AgentTrade("A", "S", "d", "BUY", 1, 1, "TARGET", 2, 1.5),
        BT.AgentTrade("A", "S", "d", "BUY", 1, 1, "STOP", -1, -1.2),
    ]
    s = BT.summarise(trades)
    assert (
        s["trades"] == 2 and s["win_rate_pct"] == 50.0 and s["profit_factor"] == round(1.5 / 1.2, 2)
    )
    assert s["enough_sample"] is False
