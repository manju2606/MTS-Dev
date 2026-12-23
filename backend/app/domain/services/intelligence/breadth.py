"""Market breadth and sector strength (Module 1). Pure Python.

Breadth counts stocks, not index points. A stock is advancing when its last close is above its
previous close. Sector strength compares each sector's average N-day return with the index.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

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
    volumes: list[float] = field(default_factory=list)


DIVERGENCE_MOVE_PCT = 0.3  # an index move smaller than this is flat, not a signal
VOLUME_AVG_BARS = 20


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


def volume_breadth(series: list[StockSeries]) -> dict:
    """Share of stocks above their 20-day average volume, and how many of those advanced."""
    n = above = above_and_up = 0
    for s in series:
        v, c = s.volumes, s.closes
        if len(v) < VOLUME_AVG_BARS + 1 or len(c) < 2:
            continue
        n += 1
        avg = sum(v[-VOLUME_AVG_BARS - 1 : -1]) / VOLUME_AVG_BARS
        if avg > 0 and v[-1] > avg:
            above += 1
            above_and_up += c[-1] > c[-2]
    return {
        "stocks": n,
        "pct_volume_above_20d_avg": _pct(above, n),
        "pct_heavy_volume_advancing": _pct(above_and_up, above),
    }


def divergence(index_pct: float | None, advancing: int, declining: int) -> dict:
    """Flags an index move that most stocks do not share. Market-wide advances and declines."""
    if index_pct is None or advancing + declining == 0:
        return {"state": "unavailable", "message": "Index or market-wide breadth is not available."}
    adv_share = advancing / (advancing + declining) * 100
    if index_pct >= DIVERGENCE_MOVE_PCT and declining > advancing:
        return {
            "state": "narrow_rally",
            "message": f"Index up {index_pct:.2f}% while {100 - adv_share:.0f}% of stocks fell. "
            "A rally this narrow is fragile.",
        }
    if index_pct <= -DIVERGENCE_MOVE_PCT and advancing > declining:
        return {
            "state": "narrow_decline",
            "message": f"Index down {abs(index_pct):.2f}% while {adv_share:.0f}% of stocks rose. "
            "The fall is concentrated in a few stocks.",
        }
    return {"state": "aligned", "message": "Index move and market breadth agree."}


def _ret(c: list[float], lag: int) -> float | None:
    if len(c) <= lag or c[-1 - lag] == 0:
        return None
    return (c[-1] - c[-1 - lag]) / c[-1 - lag] * 100


def sector_rotation(series: list[StockSeries], index_closes: list[float]) -> list[dict]:
    """Per sector: day, week and month returns against the index, a state from day and week,
    and the sector's breadth and volume today. States: leading, recovering, weakening,
    deteriorating."""
    idx = {lag: _ret(index_closes, lag) for lag in (1, 5, 20)}
    by_sector: dict[str, list[StockSeries]] = defaultdict(list)
    for s in series:
        if s.sector:
            by_sector[s.sector].append(s)
    rows = []
    for sector, members in sorted(by_sector.items()):
        rel: dict[str, float | None] = {}
        for label, lag in (("day", 1), ("week", 5), ("month", 20)):
            rets = [r for r in (_ret(m.closes, lag) for m in members) if r is not None]
            avg = sum(rets) / len(rets) if rets else None
            index_ret = idx[lag]
            rel[label] = None if avg is None or index_ret is None else round(avg - index_ret, 2)
        day, week = rel["day"], rel["week"]
        if day is None or week is None:
            state = "insufficient_history"
        elif day >= 0 and week >= 0:
            state = "leading"
        elif day >= 0 and week < 0:
            state = "recovering"
        elif day < 0 and week >= 0:
            state = "weakening"
        else:
            state = "deteriorating"
        adv = sum(1 for m in members if len(m.closes) >= 2 and m.closes[-1] > m.closes[-2])
        dec = sum(1 for m in members if len(m.closes) >= 2 and m.closes[-1] < m.closes[-2])
        vol_ratio = []
        for m in members:
            v = m.volumes
            if len(v) >= VOLUME_AVG_BARS + 1:
                avg = sum(v[-VOLUME_AVG_BARS - 1 : -1]) / VOLUME_AVG_BARS
                if avg > 0:
                    vol_ratio.append(v[-1] / avg)
        rows.append(
            {
                "sector": sector,
                "stocks": len(members),
                "rel_day_pct": rel["day"],
                "rel_week_pct": rel["week"],
                "rel_month_pct": rel["month"],
                "breadth_advancing_pct": _pct(adv, adv + dec),
                "volume_ratio": round(sum(vol_ratio) / len(vol_ratio), 2) if vol_ratio else None,
                "state": state,
            }
        )
    return rows
