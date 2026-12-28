from app.services import agentic_global_service as G


def test_pct_change_from_last_two_closes():
    assert G.pct_change(100.0, 101.5) == 1.5


def test_pct_change_missing_or_zero_base_is_none():
    assert G.pct_change(None, 10.0) is None
    assert G.pct_change(0.0, 10.0) is None


def test_unavailable_items_each_state_a_reason():
    assert G.NOT_AVAILABLE
    assert all(item["reason"] for item in G.NOT_AVAILABLE)


def test_commodity_keys_are_unique():
    assert len(G.COMMODITIES) == len(set(G.COMMODITIES))
