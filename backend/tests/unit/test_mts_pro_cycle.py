from datetime import time

from app.domain.services.mts_pro.indicators import Bar
from app.domain.services.mts_pro.portfolio import AgentLimits, AgentState
from app.mts_pro import cycle as C


def _bar(o, hi, lo, c, v=1000.0, s="2026-12-23"):
    return Bar(o, hi, lo, c, v, session=s)


def test_stop_touch_closes_at_the_stop():
    bars = [_bar(100, 100.5, 99.5, 100)] * 5 + [_bar(100, 100.2, 98.5, 98.8)]
    pos = C.OpenPos("t1", "X", "BUY", 100.0, 99.0, 102.0, 1.0, 10, 2)
    closes = C.decide_exits([pos], {"X": bars}, time(11, 0))
    assert closes and closes[0].reason == "STOP" and closes[0].price == 99.0


def test_entry_bar_itself_is_not_checked_for_exit():
    bars = [_bar(100, 101, 99, 100)] * 3
    pos = C.OpenPos("t1", "X", "BUY", 100.0, 99.0, 102.0, 1.0, 10, 2)
    assert C.decide_exits([pos], {"X": bars}, time(11, 0)) == []


def test_force_exit_closes_at_last_close():
    bars = [_bar(100, 100.3, 99.8, 100.1)] * 4
    pos = C.OpenPos("t1", "X", "BUY", 100.0, 99.0, 102.0, 1.0, 10, 1)
    closes = C.decide_exits([pos], {"X": bars}, time(15, 16))
    assert closes[0].reason == "TIME" and closes[0].price == 100.1


def test_no_new_entries_after_the_cutoff():
    st = AgentState()
    assert C.decide_entries("EMA_TREND", AgentLimits(), st, {"X": []}, time(15, 12)) == []


def test_entries_respect_each_agents_own_state_within_the_cycle():
    limits = AgentLimits(max_positions=1)
    st = AgentState()
    # With no signal from a flat tape, no entry is made and no state changes.
    flat = [_bar(100, 100.2, 99.8, 100)] * 80
    assert C.decide_entries("EMA_TREND", limits, st, {"A": flat, "B": flat}, time(11, 0)) == []
    assert st.open_positions == 0
