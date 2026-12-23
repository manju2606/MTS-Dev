import asyncio

from app.services import nse_mcp_service as svc


async def test_a_slow_stock_is_skipped_and_the_rest_are_returned(monkeypatch):
    async def fake_enrich(symbol, warnings, sem):
        if symbol == "SLOW":
            await asyncio.sleep(10)
        return {"symbol": symbol}

    monkeypatch.setattr(svc, "_enrich", fake_enrich)
    monkeypatch.setattr(svc, "SYMBOL_TIMEOUT_SECONDS", 0.05)
    out = await svc.snapshot_for_symbols(["FAST1", "slow", "FAST2"], concurrency=2)
    assert [s["symbol"] for s in out] == ["FAST1", "FAST2"]


async def test_no_timeout_returns_every_stock(monkeypatch):
    async def fake_enrich(symbol, warnings, sem):
        return {"symbol": symbol}

    monkeypatch.setattr(svc, "_enrich", fake_enrich)
    out = await svc.snapshot_for_symbols(["A", "B", "C"], concurrency=2)
    assert len(out) == 3


async def test_queued_stocks_are_not_timed_out_while_waiting_for_a_slot(monkeypatch):
    async def fake_enrich(symbol, warnings, sem):
        await asyncio.sleep(0.03)
        return {"symbol": symbol}

    monkeypatch.setattr(svc, "_enrich", fake_enrich)
    monkeypatch.setattr(svc, "SYMBOL_TIMEOUT_SECONDS", 0.05)
    # One slot: each stock waits behind the others. Each fetch alone is inside its limit,
    # so all five must be returned.
    out = await svc.snapshot_for_symbols(["A", "B", "C", "D", "E"], concurrency=1)
    assert len(out) == 5


async def test_budget_keeps_the_stocks_fetched_in_time_and_skips_the_rest(monkeypatch):
    async def fake_enrich(symbol, warnings, sem):
        await asyncio.sleep(0.03)
        return {"symbol": symbol}

    monkeypatch.setattr(svc, "_enrich", fake_enrich)
    out = await svc.snapshot_for_symbols(
        ["A", "B", "C", "D", "E", "F"], concurrency=1, budget_seconds=0.05
    )
    assert 0 < len(out) < 6
