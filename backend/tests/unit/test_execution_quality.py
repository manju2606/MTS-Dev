from decimal import Decimal

from app.domain.services.execution_quality import OrderRecord, slippage_bps, summarise

D = Decimal


def _o(**kw):
    base = dict(
        strategy="INTRADAY",
        side="BUY",
        status="FILLED",
        requested_qty=10,
        filled_qty=10,
        expected_price=D("100"),
        executed_price=D("100"),
        fees=D("5"),
    )
    base.update(kw)
    return OrderRecord(**base)


def test_slippage_is_positive_when_the_fill_is_worse():
    assert slippage_bps("BUY", D("100"), D("100.10")) == D("10")
    assert slippage_bps("SELL", D("100"), D("99.90")) == D("10")
    assert slippage_bps("BUY", D("100"), D("99.90")) == D("-10")


def test_fill_and_reject_rates():
    out = summarise(
        [
            _o(),
            _o(status="REJECTED", filled_qty=0, executed_price=None),
            _o(status="PARTIAL", filled_qty=4),
        ]
    )
    s = out["INTRADAY"]
    assert s["orders"] == 3
    assert s["fill_rate_pct"] == 66.67
    assert s["reject_rate_pct"] == 33.33
    assert s["partial_fill_pct"] == 33.33


def test_slippage_and_fees_per_strategy():
    out = summarise(
        [
            _o(executed_price=D("100.10")),
            _o(strategy="SWING", executed_price=D("99.95"), side="SELL", fees=D("20")),
        ]
    )
    assert out["INTRADAY"]["mean_slippage_bps"] == 10.0
    assert out["SWING"]["mean_slippage_bps"] == 5.0
    assert out["INTRADAY"]["fees_pct_of_gross"] == round(5 / (10 * 100.10) * 100, 3)


def test_no_fills_gives_no_slippage_figure():
    out = summarise([_o(status="REJECTED", filled_qty=0, executed_price=None)])
    assert out["INTRADAY"]["mean_slippage_bps"] is None
    assert out["INTRADAY"]["fees_pct_of_gross"] is None
