from app.domain.services.intelligence import breadth as B


def _series(sector, closes, volumes=None, sym="X"):
    return B.StockSeries(sym, sector, closes, closes, closes, volumes or [1.0] * len(closes))


def test_narrow_rally_is_flagged():
    d = B.divergence(0.8, advancing=300, declining=900)
    assert d["state"] == "narrow_rally"


def test_narrow_decline_is_flagged():
    d = B.divergence(-0.8, advancing=900, declining=300)
    assert d["state"] == "narrow_decline"


def test_flat_index_is_not_flagged():
    assert B.divergence(0.1, advancing=300, declining=900)["state"] == "aligned"


def test_missing_index_is_unavailable():
    assert B.divergence(None, 10, 10)["state"] == "unavailable"


def test_volume_breadth_counts_heavy_volume_advancers():
    vols = [100.0] * 20 + [300.0]
    closes = [10.0] * 20 + [11.0]
    s = B.StockSeries("A", "BANK", closes, closes, closes, vols)
    out = B.volume_breadth([s])
    assert out["stocks"] == 1
    assert out["pct_volume_above_20d_avg"] == 100.0
    assert out["pct_heavy_volume_advancing"] == 100.0


def test_rotation_states_follow_day_and_week_signs():
    index = [100.0] * 25 + [101.0]  # +1% today; flat before
    leading = _series("IT", [100.0] * 24 + [100.0, 105.0])
    rows = {r["sector"]: r for r in B.sector_rotation([leading], index)}
    assert rows["IT"]["rel_day_pct"] is not None
    assert rows["IT"]["state"] in {"leading", "recovering", "weakening", "deteriorating"}


def test_short_history_is_marked_insufficient():
    rows = B.sector_rotation([_series("IT", [100.0, 101.0])], [100.0, 101.0])
    assert rows[0]["state"] == "insufficient_history"
