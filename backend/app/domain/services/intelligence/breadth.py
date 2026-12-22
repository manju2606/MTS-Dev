"""Market breadth and sector strength (Module 1). Pure Python.

Breadth counts stocks, not index points. A stock is advancing when its last close is above its
previous close. Sector strength compares each sector's average N-day return with the index.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from app.domain.services.agentic_paper.regime import ema

LOOKBACK_HIGH_LOW = 252
MIN_BARS_EMA200 = 200


@dataclass(frozen=True)
class StockSeries:
    symbol: str
    sector: str | None
    closes: list[float]
    highs: list[float]
    lows: list[float]


def _pct(n: int, d: int) -> float | None:
    return round(n / d * 100, 2) if d else None


def breadth(series: list[StockSeries]) -> dict:
    adv = dec = unch = 0
    above20 = above50 = above200 = n20 = n50 = n200 = 0
    new_hi = new_lo = n_hl = 0
    by_sector: dict[str, dict[str, int]] = defaultdict(lambda: {"adv": 0, "dec": 0, "n": 0})
    for s in series:
        c = s.closes
        if len(c) < 2:
            continue
        if c[-1] > c[-2]:
            adv += 1
            status = "adv"
        elif c[-1] < c[-2]:
            dec += 1
            status = "dec"
        else:
            unch += 1
            status = "unch"
        if s.sector:
            by_sector[s.sector]["n"] += 1
            if status in ("adv", "dec"):
                by_sector[s.sector][status] += 1
        if len(c) >= 20:
            n20 += 1
            above20 += c[-1] > ema(c, 20)[-1]
        if len(c) >= 50:
            n50 += 1
            above50 += c[-1] > ema(c, 50)[-1]
        if len(c) >= MIN_BARS_EMA200:
            n200 += 1
            above200 += c[-1] > ema(c, 200)[-1]
        if len(c) >= LOOKBACK_HIGH_LOW:
            n_hl += 1
            new_hi += s.highs[-1] >= max(s.highs[-LOOKBACK_HIGH_LOW:])
            new_lo += s.lows[-1] <= min(s.lows[-LOOKBACK_HIGH_LOW:])
    total = adv + dec + unch
    return {
        "stocks": total,
        "advancing": adv,
        "declining": dec,
        "unchanged": unch,
        "advance_decline_ratio": round(adv / dec, 3) if dec else None,
        "pct_above_ema20": _pct(above20, n20),
        "pct_above_ema50": _pct(above50, n50),
        "pct_above_ema200": _pct(above200, n200),
        "new_highs": new_hi,
        "new_lows": new_lo,
        "pct_new_highs_lows_sample": _pct(n_hl, total),
        "sector_breadth_pct_advancing": {
            k: _pct(v["adv"], v["adv"] + v["dec"]) for k, v in sorted(by_sector.items())
        },
    }


def sector_strength(
    series: list[StockSeries], index_closes: list[float], lookback: int = 20
) -> list[dict]:
    """Average N-day return per sector, relative to the index, ranked strongest first."""
    if len(index_closes) <= lookback:
        return []
    idx_ret = (index_closes[-1] - index_closes[-1 - lookback]) / index_closes[-1 - lookback] * 100
    rets: dict[str, list[float]] = defaultdict(list)
    for s in series:
        if s.sector and len(s.closes) > lookback:
            r = (s.closes[-1] - s.closes[-1 - lookback]) / s.closes[-1 - lookback] * 100
            rets[s.sector].append(r)
    rows = []
    for sector, vals in rets.items():
        avg = sum(vals) / len(vals)
        rel = avg - idx_ret
        rows.append(
            {
                "sector": sector,
                "stocks": len(vals),
                "return_pct": round(avg, 2),
                "relative_to_index_pct": round(rel, 2),
                "state": "leading" if rel > 0 else "lagging",
            }
        )
    return sorted(rows, key=lambda r: r["relative_to_index_pct"], reverse=True)
