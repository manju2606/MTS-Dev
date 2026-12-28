import pytest

from app.infra.nse_mcp import client as nse_client
from app.services import agentic_intraday_service as intraday


@pytest.fixture(autouse=True)
def _reset_movers_cache():
    intraday._MOVERS_CACHE.update(at=0.0, data={})
    yield


class _FakeNse:
    def __init__(self, gainers, losers):
        self.responses = {"cm_get_live_gainers": gainers, "cm_get_live_losers": losers}

    async def call_tool(self, name, args):
        return self.responses[name]


def _payload(rows):
    return {"index": "x", "data": {"NIFTY": {"data": rows}}}


async def test_shortlist_ranks_by_size_of_move_across_gainers_and_losers(monkeypatch):
    gainers = _payload([{"symbol": "AAA", "net_price": 1.2}, {"symbol": "BBB", "net_price": 3.0}])
    losers = _payload([{"symbol": "CCC", "net_price": -4.5}, {"symbol": "AAA", "net_price": -0.1}])
    monkeypatch.setattr(nse_client, "cmmkt_client", _FakeNse(gainers, losers), raising=False)
    out = await intraday.live_shortlist(limit=3)
    assert out == ["CCC", "BBB", "AAA"]


async def test_no_movers_gives_an_empty_shortlist_for_the_fallback(monkeypatch):
    monkeypatch.setattr(nse_client, "cmmkt_client", _FakeNse({}, {}), raising=False)

    async def _no_fallback():
        return {}

    monkeypatch.setattr(intraday, "_bhavcopy_movers", _no_fallback)
    assert await intraday.live_shortlist() == []


async def test_shortlist_respects_the_limit(monkeypatch):
    rows = [{"symbol": f"S{i}", "net_price": float(i)} for i in range(20)]
    monkeypatch.setattr(
        nse_client, "cmmkt_client", _FakeNse(_payload(rows), _payload([])), raising=False
    )
    assert len(await intraday.live_shortlist(limit=5)) == 5


async def test_shortlist_prices_carry_nse_last_price(monkeypatch):
    from decimal import Decimal

    gainers = _payload([{"symbol": "AAA", "net_price": 2.0, "ltp": 101.5}])
    losers = _payload([{"symbol": "BBB", "net_price": -3.0, "ltp": 50.25}])
    monkeypatch.setattr(nse_client, "cmmkt_client", _FakeNse(gainers, losers), raising=False)
    prices = await intraday.live_shortlist_prices(limit=5)
    assert prices == {"BBB": (Decimal("50.25"), None), "AAA": (Decimal("101.5"), None)}


def test_traded_quantity_reads_nse_units():
    from app.services.agentic_intraday_service import _traded_quantity

    assert _traded_quantity("7.71 L") == 771000
    assert _traded_quantity("1.2 Cr") == 12000000
    assert _traded_quantity("350,000") == 350000
    assert _traded_quantity(None) is None


async def test_only_f_and_o_listed_stocks_are_short_eligible(monkeypatch):
    from app.services import agentic_intraday_service as svc_mod

    fo = {"symbol": "FOSTOCK", "net_price": 1.0, "ltp": 10.0}
    gainers = {"index": "x", "data": {"NIFTY": {"data": []}, "FOSec": {"data": [fo]}}}
    losers = {
        "index": "y",
        "data": {"NIFTY": {"data": [{"symbol": "CASHONLY", "net_price": -2.0, "ltp": 5.0}]}},
    }
    svc_mod._FO_SYMBOLS.clear()
    monkeypatch.setattr(nse_client, "cmmkt_client", _FakeNse(gainers, losers), raising=False)
    await intraday.live_shortlist()
    assert intraday.short_eligible("FOSTOCK")
    assert not intraday.short_eligible("CASHONLY")
    assert not intraday.short_eligible("NEVERSEEN")
