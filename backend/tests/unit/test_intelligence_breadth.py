from app.domain.services.intelligence.breadth import StockSeries, breadth, sector_strength


def _s(sym, sector, closes):
    return StockSeries(sym, sector, closes, [c * 1.01 for c in closes], [c * 0.99 for c in closes])


def _trend(start, step, n):
    return [start * (1 + step) ** i for i in range(n)]


def test_advance_decline_counts_use_the_last_two_closes():
    out = breadth([_s("A", "IT", [10, 11]), _s("B", "IT", [11, 10]), _s("C", "BANK", [5, 5])])
    assert (out["advancing"], out["declining"], out["unchanged"]) == (1, 1, 1)
    assert out["advance_decline_ratio"] == 1.0


def test_ema_breadth_only_counts_stocks_with_enough_history():
    out = breadth([_s("A", None, _trend(100, 0.01, 60)), _s("B", None, _trend(100, 0.01, 10))])
    assert out["pct_above_ema20"] == 100.0
    assert out["pct_above_ema50"] == 100.0
    assert out["pct_above_ema200"] is None


def test_sector_breadth_reports_advancers_per_sector():
    out = breadth([_s("A", "IT", [10, 11]), _s("B", "IT", [10, 9]), _s("C", "BANK", [5, 6])])
    assert out["sector_breadth_pct_advancing"] == {"BANK": 100.0, "IT": 50.0}


def test_sector_strength_ranks_against_the_index():
    idx = _trend(100, 0.0, 30)
    strong = _s("A", "IT", _trend(100, 0.02, 30))
    weak = _s("B", "AUTO", _trend(100, -0.01, 30))
    rows = sector_strength([strong, weak], idx, lookback=20)
    assert rows[0]["sector"] == "IT" and rows[0]["state"] == "leading"
    assert rows[-1]["sector"] == "AUTO" and rows[-1]["state"] == "lagging"


def test_sector_strength_needs_enough_index_history():
    assert sector_strength([_s("A", "IT", [1, 2, 3])], [1.0, 2.0], lookback=20) == []
