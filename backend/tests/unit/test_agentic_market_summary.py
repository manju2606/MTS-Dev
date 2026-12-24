from app.services import agentic_market_summary_service as summary


def test_points_state_each_fact_from_the_snapshot():
    snap = {
        "indices": [
            {"name": "NIFTY 50", "pct_change": 0.8},
            {"name": "NIFTY BANK", "pct_change": -1.2},
        ],
        "breadth": {"advances": 30, "declines": 20, "ad_ratio": 1.5},
        "vix": {"last": 13.4, "pct_change": -2.0},
    }
    regime = {"trend": "uptrend", "volatility": "low"}

    points = summary._points(snap, regime)

    assert points[0] == "Best index NIFTY 50 +0.80%; weakest NIFTY BANK -1.20%."
    assert points[1] == "Breadth: 30 advancing vs 20 declining (advance/decline ratio 1.5)."
    assert points[2] == "India VIX 13.4 (-2.00%)."
    assert points[3] == "Regime: uptrend trend, low volatility."


def test_points_are_empty_when_there_is_no_data():
    assert summary._points({}, None) == []
