from app.domain.services.mts_pro import portfolio as P


def test_size_from_rupee_risk_over_stop_distance():
    qty, reason = P.size_position(P.AgentLimits(risk_per_trade=400), 100.0, 98.0, P.AgentState())
    assert (qty, reason) == (200, None)  # 400 / 2 rupees of stop


def test_exposure_caps_the_quantity():
    limits = P.AgentLimits(risk_per_trade=400, max_exposure=10_000)
    qty, _ = P.size_position(limits, 100.0, 99.9, P.AgentState())  # huge quantity by risk alone
    assert qty * 100.0 <= 10_000


def test_reserve_is_never_spent():
    limits = P.AgentLimits(capital=100_000, reserve=20_000, max_exposure=1_000_000)
    qty, _ = P.size_position(limits, 100.0, 99.0, P.AgentState(invested=79_000))
    assert qty == 10  # only 1,000 of cash above the 20,000 reserve is left


def test_daily_loss_blocks_entries():
    st = P.AgentState(realised_today=-1_000)
    assert "DAILY_LOSS_LIMIT" in P.entry_block_reasons(P.AgentLimits(), st, "TCS")


def test_no_averaging_down_and_max_positions():
    st = P.AgentState(open_symbols={"TCS"}, open_positions=4)
    reasons = P.entry_block_reasons(P.AgentLimits(), st, "TCS")
    assert "NO_AVERAGING_DOWN" in reasons and "MAX_POSITIONS" in reasons


def test_agents_do_not_share_state():
    a = P.AgentState(realised_today=-1_000)
    b = P.AgentState()
    assert P.entry_block_reasons(P.AgentLimits(), a, "X") and not P.entry_block_reasons(
        P.AgentLimits(), b, "X"
    )


def test_leaderboard_drawdown_and_streak():
    m = P.leaderboard_metrics([500, -300, -400, 200, -100], capital=100_000)
    assert m["net_pnl"] == -100 and m["max_drawdown"] == 700 and m["max_consecutive_losses"] == 2
    assert m["profit_factor"] == round(700 / 800, 2) and m["enough_sample"] is False


def test_leaderboard_empty_is_safe():
    m = P.leaderboard_metrics([], 100_000)
    assert m["trades"] == 0 and m["win_rate_pct"] is None and m["profit_factor"] is None
