import random

from app.domain.services.intelligence import btst, swing


def _series(n, drift, seed, noise=0.004):
    rnd = random.Random(seed)
    c = [100.0]
    for _ in range(n - 1):
        c.append(c[-1] * (1 + drift + rnd.uniform(-noise, noise)))
    return c


def test_btst_needs_history():
    out = btst.btst_score(btst.BtstBars([1.0] * 10, [1.0] * 10, [1.0] * 10, [1.0] * 10))
    assert out["status"] == "insufficient_data" and out["eligible"] is False


def test_btst_strong_close_near_high_with_volume_scores_high():
    c = _series(90, 0.004, seed=1, noise=0.001)
    highs = [x * 1.001 for x in c]
    lows = [x * 0.999 for x in c]
    highs[-1] = c[-1] * 1.0005
    lows[-1] = c[-1] * 0.9985  # close at the top of a tight range
    vols = [1000.0] * 89 + [2000.0]
    out = btst.btst_score(btst.BtstBars(highs, lows, c, vols))
    assert out["status"] == "ok"
    assert out["factors"]["close_near_high"] is True
    assert out["factors"]["volume_expansion"] is True
    assert out["score"] >= 45


def test_btst_gap_risk_blocks_eligibility():
    c = _series(90, 0.004, seed=2, noise=0.05)  # wide daily range
    highs = [x * 1.04 for x in c]
    lows = [x * 0.96 for x in c]
    out = btst.btst_score(btst.BtstBars(highs, lows, c, [1000.0] * 90))
    assert out["evidence"]["gap_risk_heuristic_pct"] > btst.MAX_GAP_RISK_PCT
    assert out["eligible"] is False


def test_swing_needs_two_hundred_bars():
    b = swing.DailyBars([1.0] * 50, [1.0] * 50, [1.0] * 50, [1.0] * 50)
    assert swing.swing_score(b, [1.0] * 50)["status"] == "insufficient_data"


def test_swing_uptrend_pullback_scores_and_has_levels():
    c = _series(260, 0.002, seed=3, noise=0.006)
    highs = [x * 1.008 for x in c]
    lows = [x * 0.992 for x in c]
    b = swing.DailyBars(highs, lows, c, [1000.0] * 260)
    idx = _series(260, 0.001, seed=4, noise=0.002)
    out = swing.swing_score(b, idx)
    assert out["status"] == "ok"
    lv = out["levels"]
    assert lv["stop"] < lv["entry"]
    if lv["target"] is not None:
        assert lv["target"] > lv["entry"]
    assert 0 <= out["score"] <= 100


def test_swing_flat_stock_is_not_eligible():
    c = _series(260, 0.0, seed=5, noise=0.005)
    b = swing.DailyBars([x * 1.005 for x in c], [x * 0.995 for x in c], c, [1000.0] * 260)
    out = swing.swing_score(b, _series(260, 0.0, seed=6, noise=0.005))
    assert out["eligible"] is False


def test_gate_reason_lets_eligible_through_and_names_the_block():
    from app.services.agentic_scoring_gates import block_reason

    assert block_reason({"status": "ok", "eligible": True, "score": 80}, "BTST") is None
    assert "below" in block_reason({"status": "ok", "eligible": False, "score": 40}, "BTST")
    assert "unavailable" in block_reason({"status": "insufficient_data"}, "Swing")
