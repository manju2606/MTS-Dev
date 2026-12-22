import random

from app.domain.services.agentic_paper import early as E


def _bars(n, drift, seed, noise, vol_last=1000.0):
    rnd = random.Random(seed)
    c = [100.0]
    for _ in range(n - 1):
        c.append(c[-1] * (1 + drift + rnd.uniform(-noise, noise)))
    vols = [1000.0] * (n - 3) + [vol_last] * 3
    return E.Bars([x * 1.003 for x in c], [x * 0.997 for x in c], c, vols)


def test_never_authorizes_a_trade():
    for drift in (0.01, -0.01, 0.0):
        out = E.analyse(_bars(120, drift, 1, 0.003))
        assert out["authorizes_trade"] is False
        assert "watch item" in out["note"]


def test_insufficient_history_gives_no_score():
    out = E.analyse(_bars(30, 0.01, 1, 0.003))
    assert out["status"] == "insufficient_data"
    assert out["score"] is None


def test_volume_surge_and_compression_score_high_in_an_uptrend():
    stock = _bars(120, 0.004, 2, 0.001, vol_last=3000.0)
    nifty = _bars(120, 0.0, 3, 0.003).closes
    out = E.analyse(stock, nifty)
    assert out["direction"] == "bullish"
    assert out["signals"]["volume_expansion"] is True
    assert out["score"] >= 20
    assert "close above" in out["entry_confirmation"]
    assert "EMA20" in out["invalidation"]


def test_flat_quiet_stock_scores_low():
    out = E.analyse(_bars(120, 0.0, 4, 0.004), None)
    assert out["score"] is not None
    assert out["signals"]["volume_expansion"] is False


def test_score_is_sum_of_met_signal_weights():
    out = E.analyse(_bars(120, 0.004, 2, 0.001, vol_last=3000.0), None)
    expected = sum(E.WEIGHTS[k] for k, v in out["signals"].items() if v)
    assert out["score"] == expected
