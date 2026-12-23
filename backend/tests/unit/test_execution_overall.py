from decimal import Decimal as D

from app.domain.services.execution_quality import OrderRecord, overall, reject_reasons


def _o(**kw):
    base = dict(
        strategy="S",
        side="BUY",
        status="FILLED",
        requested_qty=10,
        filled_qty=10,
        expected_price=D("100"),
        executed_price=D("100.10"),
        fees=D("5"),
        reason=None,
    )
    base.update(kw)
    return OrderRecord(**base)


def test_overall_covers_all_strategies():
    rows = [
        _o(strategy="A"),
        _o(strategy="B", status="REJECTED", filled_qty=0, executed_price=None),
    ]
    o = overall(rows)
    assert (o["orders"], o["fill_rate_pct"], o["reject_rate_pct"]) == (2, 50.0, 50.0)


def test_overall_empty_has_no_figures():
    o = overall([])
    assert o["orders"] == 0 and o["fill_rate_pct"] is None


def test_reject_reasons_are_ranked_most_frequent_first():
    rows = [
        _o(status="REJECTED", filled_qty=0, executed_price=None, reason="cap"),
        _o(status="REJECTED", filled_qty=0, executed_price=None, reason="cap"),
        _o(status="REJECTED", filled_qty=0, executed_price=None, reason="loss"),
        _o(),
    ]
    assert reject_reasons(rows)[0] == {"reason": "cap", "count": 2}


def test_reject_reasons_ignore_filled_orders_and_blank_reasons():
    rows = [_o(reason="cap"), _o(status="REJECTED", filled_qty=0, executed_price=None, reason=None)]
    assert reject_reasons(rows) == []
