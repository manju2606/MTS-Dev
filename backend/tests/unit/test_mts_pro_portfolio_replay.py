from app.domain.services.mts_pro import portfolio_replay as PR
from app.domain.services.mts_pro.indicators import Bar
from app.domain.services.mts_pro.portfolio import AgentLimits
from app.domain.services.mts_pro.strategies import AgentSignal


def _flat_sessions(days=3, bars_per_day=60):
    out = {}
    for sym in ("AAA", "BBB"):
        out[sym] = {}
        for d in range(days):
            day = f"2026-12-{21 + d:02d}"
            bars = [
                Bar(100, 100.2, 99.8, 100, 1000.0, session=day) for _ in range(bars_per_day + 30)
            ]
            out[sym][day] = (bars, bars_per_day - 1 + 30, 30)
    return out


def test_flat_market_has_no_trades_and_no_capital_used():
    for agent in ("EMA_TREND", "ORB"):
        res = PR.simulate_agent(agent, _flat_sessions())
        s = PR.summary(res)
        assert s["trades"] == 0
        assert s["capital_used"]["peak_invested_inr"] == 0


def test_levels_keep_the_signal_distances_from_the_fill():
    sig = AgentSignal("X", "BUY", 100.0, 99.0, 102.0, 1.0)
    stop, target, risk = PR._levels(sig, 100.5)
    assert (round(stop, 2), round(target, 2), round(risk, 2)) == (99.5, 102.5, 1.0)


def test_exit_checks_stop_before_target_in_the_same_bar():
    p = PR._Pos("X", "BUY", 100.0, 99.0, 102.0, 10)
    assert PR._check_exit(p, Bar(100, 102.5, 98.5, 100, 1))[0] == "STOP"


def test_summary_reports_capital_used_and_drawdown():
    res = PR.Result(
        trades=[{"pnl_inr": 300.0}, {"pnl_inr": -500.0}, {"pnl_inr": 100.0}],
        invested_samples=[0.0, 40_000.0, 80_000.0, 20_000.0],
    )
    s = PR.summary(res, AgentLimits())
    assert s["pnl_inr"] == -100.0
    assert s["max_drawdown_inr"] == 500.0
    assert s["capital_used"]["peak_invested_inr"] == 80_000.0
    assert s["capital_used"]["peak_used_pct"] == 80.0


def test_rules_state_the_live_limits():
    text = " ".join(PR.rules())
    assert "₹1,00,000" in text.replace(",000", ",000") or "100,000" in text or "1,00,000" in text
    assert "15:10" in text
