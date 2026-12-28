from datetime import datetime, timedelta
from uuid import uuid4

from app.domain.models.order import LiveOrder
from app.domain.services.live_positions import build_positions, normalise_symbol, position_view

T0 = datetime(2026, 12, 28, 9, 35)


def _order(signal, qty, price, minute=0, symbol="DRREDDY", status="filled"):
    return LiveOrder(
        user_id=uuid4(),
        symbol=symbol,
        exchange="NSE",
        signal=signal,
        quantity=qty,
        order_type="MARKET",
        broker="simulated",
        status=status,
        fill_price=price,
        fill_time=T0 + timedelta(minutes=minute),
    )


def test_normalise_symbol_strips_exchange_suffix():
    assert normalise_symbol("DRREDDY.NS") == "DRREDDY"
    assert normalise_symbol("drreddy.bo") == "DRREDDY"
    assert normalise_symbol("DRREDDY") == "DRREDDY"


def test_single_buy_is_open_with_avg_cost():
    pos = build_positions([_order("BUY", 66, 1359.3)])["DRREDDY"]
    assert pos.quantity == 66
    assert pos.avg_price == 1359.3
    assert pos.is_open


def test_adding_to_long_averages_cost():
    pos = build_positions([_order("BUY", 10, 100), _order("BUY", 10, 120, minute=1)])["DRREDDY"]
    assert pos.quantity == 20
    assert round(pos.avg_price, 2) == 110.0


def test_partial_sell_realises_pnl_and_keeps_cost():
    pos = build_positions(
        [_order("BUY", 10, 100), _order("SELL", 4, 130, minute=1)]
    )["DRREDDY"]
    assert pos.quantity == 6
    assert pos.avg_price == 100
    assert pos.realized_pnl == 120  # 4 * (130 - 100)


def test_full_sell_closes_position():
    pos = build_positions(
        [_order("BUY", 10, 100), _order("SELL", 10, 90, minute=1)]
    )["DRREDDY"]
    assert pos.quantity == 0
    assert not pos.is_open
    assert pos.realized_pnl == -100


def test_unfilled_and_cancelled_orders_are_ignored():
    positions = build_positions(
        [_order("BUY", 10, 100, status="open"), _order("BUY", 5, 100, status="cancelled")]
    )
    assert positions == {}


def test_position_view_open_shows_ltp_and_pnl():
    pos = build_positions([_order("BUY", 66, 1359.3)])["DRREDDY"]
    view = position_view(pos, 1400.0)
    assert view["status"] == "OPEN"
    assert view["quantity"] == 66
    assert view["avg_price"] == 1359.3
    assert view["ltp"] == 1400.0
    assert view["unrealized_pnl"] == round((1400.0 - 1359.3) * 66, 2)
    assert view["total_pnl"] == view["unrealized_pnl"]
    assert view["total_pnl_pct"] is not None


def test_position_view_without_ltp_has_no_unrealized():
    pos = build_positions([_order("BUY", 66, 1359.3)])["DRREDDY"]
    view = position_view(pos, None)
    assert view["unrealized_pnl"] is None
    assert view["total_pnl_pct"] is None


def test_position_view_closed_reports_realized_only():
    pos = build_positions(
        [_order("BUY", 10, 100), _order("SELL", 10, 110, minute=1)]
    )["DRREDDY"]
    view = position_view(pos, 500.0)
    assert view["status"] == "CLOSED"
    assert view["unrealized_pnl"] is None
    assert view["total_pnl"] == 100


def test_open_position_rows_match_live_page_shape():
    from app.domain.services.live_positions import open_position_rows

    positions = build_positions(
        [_order("BUY", 66, 1359.3, symbol="DRREDDY.NS"), _order("BUY", 5, 200, symbol="TCS"),
         _order("SELL", 5, 210, minute=1, symbol="TCS")]
    )
    rows = open_position_rows(positions)
    assert rows == [
        {
            "symbol": "DRREDDY",
            "exchange": "NSE",
            "signal": "BUY",
            "quantity": 66,
            "avg_price": 1359.3,
        }
    ]


def test_open_position_rows_short_side_and_exchange():
    from app.domain.services.live_positions import open_position_rows

    order = _order("SELL", 10, 50)
    order.exchange = "BSE"
    rows = open_position_rows(build_positions([order]))
    assert rows[0]["signal"] == "SELL"
    assert rows[0]["quantity"] == 10
    assert rows[0]["exchange"] == "BSE"
