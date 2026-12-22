import pytest

from app.core import execution_mode
from app.core.execution_mode import assert_real_orders_allowed


def test_real_orders_are_disabled_by_constant():
    assert execution_mode.REAL_BROKER_ORDERS_ENABLED is False


def test_guard_raises_with_paper_only_message():
    with pytest.raises(PermissionError, match="paper trading only"):
        assert_real_orders_allowed()


@pytest.mark.parametrize(
    "module,cls",
    [
        ("app.infra.brokers.zerodha", "ZerodhaBroker"),
        ("app.infra.brokers.aliceblue", "AliceBlueBroker"),
        ("app.infra.brokers.dhan", "DhanBroker"),
        ("app.infra.brokers.upstox", "UpstoxBroker"),
    ],
)
async def test_real_broker_place_order_refuses_before_any_network_call(module, cls):
    import importlib

    mod = importlib.import_module(module)
    klass = getattr(mod, cls)
    broker = klass.__new__(klass)  # no session, no network: the guard must fire first
    with pytest.raises(PermissionError):
        await broker.place_order(
            user_id="u",
            symbol="TCS",
            exchange="NSE",
            signal="BUY",
            quantity=1,
            order_type="MARKET",
            price=None,
        )
