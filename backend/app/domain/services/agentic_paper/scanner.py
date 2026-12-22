"""Scanner scoring: turns one stock's market snapshot into bullish and bearish component scores.

Pure functions. Missing inputs score 0, so absent data never inflates a score. News and event
risk has no data source in this build, so that component is always 0 and is documented as such.
"""

from __future__ import annotations

import math

from app.domain.services.agentic_paper.scoring import clamp01
from app.domain.services.nse_mcp.horizons import StockSnapshot


def _avg(*vals: float | None) -> float | None:
    present = [v for v in vals if v is not None]
    return sum(present) / len(present) if present else None


def bullish_components(
    s: StockSnapshot, *, breadth_up_pct: float | None, rr: float | None
) -> dict[str, float]:
    momentum = _avg(s.perf_1w, s.perf_1m)
    vol = s.volume_vs_avg_pct
    liq = s.avg_volume
    ma_checks = [
        (s.ltp, s.ma20, lambda a, b: a > b),
        (s.ma20, s.ma50, lambda a, b: a > b),
        (s.ma50, s.ma200, lambda a, b: a > b),
        (s.ltp, s.ma200, lambda a, b: a > b),
    ]
    tech_pts = [fn(a, b) for a, b, fn in ma_checks if a is not None and b is not None]
    return {
        "price_momentum": clamp01((momentum + 5) / 15) if momentum is not None else 0.0,
        "volume_confirmation": clamp01((vol + 50) / 150) if vol is not None else 0.0,
        "liquidity": clamp01(math.log10(liq) - 5) if liq and liq > 0 else 0.0,
        "technicals": (sum(tech_pts) / len(tech_pts)) if tech_pts else 0.0,
        "market_sentiment": clamp01(breadth_up_pct / 100) if breadth_up_pct is not None else 0.0,
        "risk_reward": clamp01(rr / 3) if rr is not None else 0.0,
        "news_events": 0.0,
    }


def bearish_components(
    s: StockSnapshot, *, breadth_up_pct: float | None, rr: float | None
) -> dict[str, float]:
    bull = bullish_components(s, breadth_up_pct=breadth_up_pct, rr=rr)
    return {
        **bull,
        "price_momentum": 1 - bull["price_momentum"] if s.perf_1m is not None else 0.0,
        "volume_confirmation": bull["volume_confirmation"],
        "technicals": 1 - bull["technicals"] if s.ltp is not None and s.ma50 is not None else 0.0,
        "market_sentiment": 1 - bull["market_sentiment"] if breadth_up_pct is not None else 0.0,
    }
