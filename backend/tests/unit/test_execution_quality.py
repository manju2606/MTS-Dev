from app.domain.services.analytics.execution_quality import OrderRow, slippage_bps, summarise


def _row(**kw):
    base = dict(
        side="BUY",
        strategy="S",
        status="FILLED",
        requested_price=100.0,
        executed_price=100.05,
        filled_quantity=10,
        fees=5.0,
        reason=None,
    )
    base.update(kw)
    return OrderRow(**base)


def test_buy_above_requested_is_positive_cost():
    assert slippage_bps(_row(executed_price=100.05)) == 5.0


def test_sell_below_requested_is_positive_cost():
    assert slippage_bps(_row(side="SELL", executed_price=99.95)) == 5.0


def test_buy_below_requested_is_negative():
    assert slippage_bps(_row(executed_price=99.95)) == -5.0


def test_missing_prices_have_no_slippage():
    assert slippage_bps(_row(requested_price=None)) is None


def test_fill_rate_and_rejects_are_counted():
    rows = [_row(), _row(status="REJECTED", filled_quantity=0, executed_price=None, reason="cap")]
    o = summarise(rows)["overall"]
    assert (o["orders"], o["filled"], o["rejected"], o["fill_rate_pct"]) == (2, 1, 1, 50.0)


def test_fees_relative_to_notional():
    o = summarise([_row(fees=10.0, executed_price=100.0, filled_quantity=100)])["overall"]
    assert o["fees_bps_of_notional"] == 10.0


def test_reject_reasons_are_ranked():
    rows = [_row(status="REJECTED", reason="cap", filled_quantity=0)] * 2 + [
        _row(status="REJECTED", reason="loss", filled_quantity=0)
    ]
    out = summarise(rows)["reject_reasons"]
    assert out[0] == {"reason": "cap", "count": 2}


def test_empty_is_safe():
    o = summarise([])["overall"]
    assert o["orders"] == 0 and o["fill_rate_pct"] is None and o["avg_slippage_bps"] is None
