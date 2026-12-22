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
