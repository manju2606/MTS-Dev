from decimal import Decimal as D
from typing import Any, cast

from app.domain.services.agentic_paper.config import AgentConfig, FeeSchedule, RiskLimits
from app.domain.services.agentic_paper.execution import (
    FillStatus,
    Quote,
    simulate_btst_open_fill,
    simulate_limit_fill,
    simulate_market_fill,
)
from app.domain.services.agentic_paper.exits import Bar, ExitKind, PositionLevels, next_exit_action
from app.domain.services.agentic_paper.fees import compute_charges
from app.domain.services.agentic_paper.ledger import Ledger, LedgerEntry, reconcile
from app.domain.services.agentic_paper.risk import (
    EntryRequest,
    OpenPosition,
    PortfolioState,
    evaluate_entry,
)
from app.domain.services.agentic_paper.scoring import ai_score, decide
from app.domain.services.agentic_paper.sizing import size_position

CFG = AgentConfig()
LIM = RiskLimits()


def _state(**over) -> PortfolioState:
    base = dict(
        cash=D("100000"),
        current_equity=D("100000"),
        peak_equity=D("100000"),
        data_ok=True,
        quote_age_seconds=5.0,
    )
    base.update(over)
    return PortfolioState(**cast(Any, base))


def _entry(**over) -> EntryRequest:
    base = dict(
        symbol="TCS",
        sector="IT",
        side="BUY",
        quantity=100,
        entry=D("100"),
        stop_loss=D("95"),
        target1=D("110"),
        planned_risk=D("500"),
        investment=D("10000"),
        idempotency_key="k1",
    )
    base.update(over)
    return EntryRequest(**cast(Any, base))


# ── configuration ─────────────────────────────────────────────────────────────


def test_default_planned_risk_is_half_percent_of_capital():
    assert LIM.max_planned_risk == D("500.00")


# ── fees ──────────────────────────────────────────────────────────────────────


def test_intraday_brokerage_capped_at_20_rupees():
    c = compute_charges(
        side="BUY", product="MIS", quantity=10_000, price=D("1000"), schedule=FeeSchedule()
    )
    assert c.brokerage == D("20.00")


def test_delivery_has_no_brokerage_but_pays_stt_both_sides():
    buy = compute_charges(
        side="BUY", product="CNC", quantity=10, price=D("1000"), schedule=FeeSchedule()
    )
    sell = compute_charges(
        side="SELL", product="CNC", quantity=10, price=D("1000"), schedule=FeeSchedule()
    )
    assert buy.brokerage == D("0") and sell.brokerage == D("0")
    assert buy.stt == D("10.00") and sell.stt == D("10.00")
    assert buy.stamp > 0 and sell.stamp == D("0")


def test_intraday_stt_only_on_sell():
    buy = compute_charges(
        side="BUY", product="MIS", quantity=100, price=D("1000"), schedule=FeeSchedule()
    )
    sell = compute_charges(
        side="SELL", product="MIS", quantity=100, price=D("1000"), schedule=FeeSchedule()
    )
    assert buy.stt == D("0")
    assert sell.stt == D("25.00")


def test_gst_applies_to_brokerage_exchange_and_sebi_only():
    c = compute_charges(
        side="SELL", product="MIS", quantity=100, price=D("1000"), schedule=FeeSchedule()
    )
    assert c.gst == ((c.brokerage + c.exchange + c.sebi) * D("0.18")).quantize(D("0.01"))


# ── sizing ────────────────────────────────────────────────────────────────────


def test_sizing_risks_500_rupees_on_a_5_rupee_stop():
    p = size_position(
        entry=D("100"), stop_loss=D("95"), max_planned_risk=D("500"), available_exposure=D("90000")
    )
    assert p.quantity == 100
    assert p.risk_amount == D("500.00")


def test_sizing_respects_lot_size():
    p = size_position(
        entry=D("100"),
        stop_loss=D("97"),
        max_planned_risk=D("500"),
        available_exposure=D("90000"),
        lot_size=25,
    )
    assert p.quantity % 25 == 0 and p.quantity > 0


def test_sizing_capped_by_exposure():
    p = size_position(
        entry=D("100"), stop_loss=D("99.5"), max_planned_risk=D("500"), available_exposure=D("5000")
    )
    assert p.quantity == 50  # exposure allows 50 shares even though risk allows 1000


def test_sizing_zero_when_stop_equals_entry():
    p = size_position(
        entry=D("100"), stop_loss=D("100"), max_planned_risk=D("500"), available_exposure=D("90000")
    )
    assert p.quantity == 0 and p.reason


# ── risk veto ─────────────────────────────────────────────────────────────────


def test_clean_entry_is_allowed():
    v = evaluate_entry(_entry(), _state(), LIM, min_risk_reward=D("2"))
    assert v.allowed, v.reasons


def test_risk_agent_rejects_oversized_risk():
    v = evaluate_entry(_entry(planned_risk=D("800")), _state(), LIM)
    assert not v.allowed and any(r.startswith("RISK_EXCEEDED") for r in v.reasons)


def test_rejects_without_fresh_data():
    v = evaluate_entry(_entry(), _state(data_ok=False), LIM)
    assert any(r.startswith("STALE_DATA") for r in v.reasons)


def test_rejects_when_quote_too_old():
    v = evaluate_entry(_entry(), _state(quote_age_seconds=600), LIM)
    assert any(r.startswith("STALE_DATA") for r in v.reasons)


def test_duplicate_idempotency_key_rejected():
    v = evaluate_entry(_entry(), _state(seen_idempotency_keys=frozenset({"k1"})), LIM)
    assert any(r.startswith("DUPLICATE") for r in v.reasons)


def test_no_averaging_down():
    st = _state(open_positions=(OpenPosition("TCS", "IT", D("5000")),))
    v = evaluate_entry(_entry(), st, LIM)
    assert any(r.startswith("NO_AVERAGING_DOWN") for r in v.reasons)


def test_max_open_positions():
    opens = tuple(OpenPosition(f"S{i}", f"SEC{i}", D("100")) for i in range(5))
    v = evaluate_entry(_entry(), _state(open_positions=opens), LIM)
    assert any(r.startswith("MAX_POSITIONS") for r in v.reasons)


def test_sector_concentration():
    opens = (OpenPosition("INFY", "IT", D("100")), OpenPosition("WIPRO", "IT", D("100")))
    v = evaluate_entry(_entry(), _state(open_positions=opens), LIM)
    assert any(r.startswith("SECTOR_CONCENTRATION") for r in v.reasons)


def test_exposure_limit():
    v = evaluate_entry(
        _entry(investment=D("10000")),
        _state(open_positions=(OpenPosition("X", "Y", D("85000")),), cash=D("100000")),
        LIM,
    )
    assert any(r.startswith("EXPOSURE_LIMIT") for r in v.reasons)


def test_insufficient_cash():
    v = evaluate_entry(_entry(investment=D("10000")), _state(cash=D("5000")), LIM)
    assert any(r.startswith("INSUFFICIENT_CASH") for r in v.reasons)


def test_daily_and_weekly_lockouts():
    v = evaluate_entry(_entry(), _state(daily_realized_pnl=D("-2000")), LIM)
    assert any(r.startswith("DAILY_LOSS_LOCKOUT") for r in v.reasons)
    v = evaluate_entry(_entry(), _state(weekly_realized_pnl=D("-4000")), LIM)
    assert any(r.startswith("WEEKLY_LOSS_LOCKOUT") for r in v.reasons)


def test_consecutive_losses_and_drawdown_lockouts():
    v = evaluate_entry(_entry(), _state(consecutive_losses=3), LIM)
    assert any(r.startswith("CONSECUTIVE_LOSSES") for r in v.reasons)
    v = evaluate_entry(_entry(), _state(peak_equity=D("100000"), current_equity=D("89000")), LIM)
    assert any(r.startswith("DRAWDOWN_LOCKOUT") for r in v.reasons)


def test_pause_and_emergency_stop_block_entries():
    assert not evaluate_entry(_entry(), _state(paused=True), LIM).allowed
    assert any(
        r.startswith("EMERGENCY_STOP")
        for r in evaluate_entry(_entry(), _state(emergency_stop=True), LIM).reasons
    )


def test_low_risk_reward_rejected():
    v = evaluate_entry(_entry(target1=D("102")), _state(), LIM, min_risk_reward=D("2"))
    assert any(r.startswith("RR_TOO_LOW") for r in v.reasons)


def test_invalid_levels_rejected():
    v = evaluate_entry(_entry(stop_loss=D("105")), _state(), LIM)
    assert any(r.startswith("INVALID_LEVELS") for r in v.reasons)


# ── execution ─────────────────────────────────────────────────────────────────

Q = Quote(
    bid=D("100.00"), ask=D("100.10"), ltp=D("100.05"), volume_available=1_000_000, age_seconds=1
)


def test_market_buy_fills_at_ask_plus_slippage():
    f = simulate_market_fill(side="BUY", quantity=100, quote=Q, config=CFG)
    assert f.status == FillStatus.FILLED
    assert f.price > D("100.10") and f.price < D("100.20")


def test_market_order_without_quote_is_rejected():
    f = simulate_market_fill(
        side="BUY", quantity=100, quote=Quote(None, None, None, 1000, 1), config=CFG
    )
    assert f.status == FillStatus.REJECTED


def test_partial_fill_when_volume_is_thin():
    thin = Quote(bid=D("100"), ask=D("100.1"), ltp=D("100"), volume_available=1000, age_seconds=1)
    f = simulate_market_fill(side="BUY", quantity=100, quote=thin, config=CFG)
    assert f.status == FillStatus.PARTIAL and f.quantity == 50  # 5% participation of 1000


def test_no_liquidity_leaves_order_pending():
    none = Quote(bid=D("100"), ask=D("100.1"), ltp=D("100"), volume_available=0, age_seconds=1)
    assert (
        simulate_market_fill(side="BUY", quantity=100, quote=none, config=CFG).status
        == FillStatus.PENDING
    )


def test_limit_buy_only_fills_when_crossed():
    assert (
        simulate_limit_fill(side="BUY", quantity=10, limit=D("99"), quote=Q, config=CFG).status
        == FillStatus.PENDING
    )
    f = simulate_limit_fill(side="BUY", quantity=10, limit=D("101"), quote=Q, config=CFG)
    assert f.status == FillStatus.FILLED and f.price <= D("101")


def test_btst_uses_next_open_not_reference_close():
    f = simulate_btst_open_fill(
        side="BUY",
        quantity=10,
        reference_close=D("100"),
        open_price=D("100.5"),
        entry_low=D("99"),
        entry_high=D("101"),
        config=CFG,
    )
    assert f.status == FillStatus.FILLED and f.price != D("100")


def test_btst_skips_large_gap_and_no_chasing():
    gap = simulate_btst_open_fill(
        side="BUY",
        quantity=10,
        reference_close=D("100"),
        open_price=D("104"),
        entry_low=D("99"),
        entry_high=D("101"),
        config=CFG,
    )
    assert gap.status == FillStatus.REJECTED and "GAP" in gap.reason
    above = simulate_btst_open_fill(
        side="BUY",
        quantity=10,
        reference_close=D("100"),
        open_price=D("101.8"),
        entry_low=D("99"),
        entry_high=D("101"),
        config=CFG,
    )
    assert above.status == FillStatus.REJECTED


def test_paper_only_guard_blocks_live():
    import pytest

    live = AgentConfig(paper_mode_only=False)
    with pytest.raises(RuntimeError):
        simulate_market_fill(side="BUY", quantity=1, quote=Q, config=live)


# ── exits ─────────────────────────────────────────────────────────────────────

LONG = PositionLevels(side="BUY", entry=D("100"), stop=D("95"), target1=D("110"), target2=D("120"))


def test_gap_through_stop_fills_at_open():
    a = next_exit_action(LONG, Bar(open=D("93"), high=D("94"), low=D("92")), CFG)
    assert a.kind == ExitKind.STOP and a.price == D("93")


def test_stop_assumed_first_when_both_hit_in_bar():
    a = next_exit_action(LONG, Bar(open=D("100"), high=D("115"), low=D("94")), CFG)
    assert a.kind == ExitKind.STOP and a.price == D("95")


def test_target1_closes_half_then_target2_closes_rest():
    a = next_exit_action(LONG, Bar(open=D("105"), high=D("111"), low=D("104")), CFG)
    assert a.kind == ExitKind.TARGET1 and a.fraction_of_remaining == D("0.5")
    after = PositionLevels(
        side="BUY",
        entry=D("100"),
        stop=D("100"),
        target1=D("110"),
        target2=D("120"),
        target1_hit=True,
    )
    b = next_exit_action(after, Bar(open=D("112"), high=D("121"), low=D("111")), CFG)
    assert b.kind == ExitKind.TARGET2 and b.fraction_of_remaining == D("1")


def test_short_stop_and_target():
    short = PositionLevels(
        side="SELL", entry=D("100"), stop=D("105"), target1=D("90"), target2=D("80")
    )
    assert (
        next_exit_action(short, Bar(open=D("101"), high=D("106"), low=D("100")), CFG).kind
        == ExitKind.STOP
    )
    assert (
        next_exit_action(short, Bar(open=D("99"), high=D("99.5"), low=D("89")), CFG).kind
        == ExitKind.TARGET1
    )


# ── ledger ────────────────────────────────────────────────────────────────────


def test_ledger_reconciles_when_consistent():
    led = Ledger()
    led.add(LedgerEntry("CAPITAL", None, 0, D("100000"), "init"))
    led.add(LedgerEntry("BUY", "TCS", 10, D("-10000"), "o1"))
    led.add(LedgerEntry("FEE", "TCS", 0, D("-25"), "o1"))
    assert reconcile(led, stored_cash=D("89975"), stored_positions={"TCS": 10}) == []


def test_ledger_detects_cash_and_position_drift():
    led = Ledger()
    led.add(LedgerEntry("CAPITAL", None, 0, D("100000"), "init"))
    led.add(LedgerEntry("BUY", "TCS", 10, D("-10000"), "o1"))
    issues = reconcile(led, stored_cash=D("89000"), stored_positions={"TCS": 9})
    assert any(i.startswith("CASH_MISMATCH") for i in issues)
    assert any(i.startswith("POSITION_MISMATCH TCS") for i in issues)


# ── scoring ───────────────────────────────────────────────────────────────────


def test_score_weights_and_bands():
    full = ai_score(
        {
            k: 1.0
            for k in [
                "price_momentum",
                "volume_confirmation",
                "liquidity",
                "technicals",
                "market_sentiment",
                "risk_reward",
                "news_events",
            ]
        }
    )
    assert full.total == 100 and full.band == "STRONG_OPPORTUNITY"
    assert ai_score({}).total == 0 and ai_score({}).band == "AVOID"


def test_missing_components_do_not_inflate_score():
    assert ai_score({"price_momentum": 1.0}).total == 20


def test_unknown_component_rejected():
    import pytest

    with pytest.raises(ValueError):
        ai_score({"magic": 1.0})


def test_decision_requires_all_conditions():
    buy = decide(
        score=85,
        prob_up=D("0.7"),
        prob_down=D("0.2"),
        min_score=80,
        min_probability=D("0.65"),
        trend_up=True,
    )
    assert buy.action == "BUY"
    wait = decide(
        score=85,
        prob_up=D("0.7"),
        prob_down=D("0.2"),
        min_score=80,
        min_probability=D("0.65"),
        trend_up=False,
    )
    assert wait.action == "WAIT"
    assert (
        decide(
            score=70,
            prob_up=D("0.9"),
            prob_down=D("0.05"),
            min_score=80,
            min_probability=D("0.65"),
            trend_up=True,
        ).action
        == "WAIT"
    )
