"""Market opening and closing intelligence (Module 7). Pure Python.

Session windows are constants below. They reflect the NSE schedule as this module was written
and must be checked against current NSE circulars before any real use. Nothing here places
orders.
"""

from __future__ import annotations

from datetime import time

# (start, end, name). Half-open intervals: start inclusive, end exclusive.
PHASES: list[tuple[time, time, str]] = [
    (time(0, 0), time(9, 0), "PRE_MARKET"),
    (time(9, 0), time(9, 8), "PRE_OPEN_ORDER_COLLECTION"),
    (time(9, 8), time(9, 15), "PRE_OPEN_MATCHING_BUFFER"),
    (time(9, 15), time(9, 30), "OPENING_RANGE"),
    (time(9, 30), time(14, 30), "MORNING_SESSION"),
    (time(14, 30), time(15, 15), "AFTERNOON_SESSION"),
    (time(15, 15), time(15, 30), "ENTRY_CUTOFF_TO_CLOSE"),
    (time(15, 30), time(15, 40), "CLOSING_SESSION"),
    (time(15, 40), time(23, 59, 59), "POST_CLOSE"),
]
GAP_FLAT_PCT = 0.5
GAP_LARGE_PCT = 2.0


def session_phase(t: time) -> str:
    for start, end, name in PHASES:
        if start <= t < end:
            return name
    return "POST_CLOSE"


def opening_gap(prev_close: float, open_price: float) -> dict:
    if prev_close <= 0:
        return {"status": "invalid_prev_close"}
    gap = (open_price - prev_close) / prev_close * 100
    kind = "FLAT" if abs(gap) < GAP_FLAT_PCT else ("GAP_UP" if gap > 0 else "GAP_DOWN")
    return {
        "status": "ok",
        "gap_pct": round(gap, 3),
        "type": kind,
        "large": abs(gap) >= GAP_LARGE_PCT,
        "note": "Large gaps make stops less reliable: fills can be far from the stop level.",
    }


CLOSE_NEAR_EDGE_PCT = 30.0  # closing in the bottom or top 30% of the day's range is "near" the edge


def close_location(high: float, low: float, close: float) -> dict:
    """Where the close sits in the day's range: 0 is the low, 100 the high."""
    if high <= low:
        return {"status": "no_range"}
    pos = (close - low) / (high - low) * 100
    if pos >= 100 - CLOSE_NEAR_EDGE_PCT:
        label = "CLOSE_NEAR_HIGH"
    elif pos <= CLOSE_NEAR_EDGE_PCT:
        label = "CLOSE_NEAR_LOW"
    else:
        label = "CLOSE_MID_RANGE"
    return {"status": "ok", "position_pct": round(pos, 1), "label": label}


def breadth_share(advanced: int, declined: int) -> dict:
    """Share of advancing stocks among those that moved."""
    moved = advanced + declined
    if moved <= 0:
        return {"status": "no_moves"}
    share = advanced / moved * 100
    return {
        "status": "ok",
        "advancing_pct": round(share, 1),
        "label": "BROAD_ADVANCE" if share >= 60 else "BROAD_DECLINE" if share <= 40 else "MIXED",
    }
