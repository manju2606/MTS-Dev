"""Corporate events and catalysts (Module 5). Pure Python.

No event feed is connected in this repository. When no events are supplied, the result says
"no_feed" and claims nothing. Events are never invented. A catalyst is context for a trade, not
an authorization: the output always carries authorizes_trade=False.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

KIND_WEIGHT = {
    "RESULTS": 0.8,
    "BOARD_MEETING": 0.4,
    "DIVIDEND": 0.5,
    "BONUS": 0.6,
    "SPLIT": 0.5,
    "BULK_DEAL": 0.6,
    "ANNOUNCEMENT": 0.3,
}
MAX_AGE = timedelta(hours=24)


@dataclass(frozen=True)
class CorporateEvent:
    symbol: str
    kind: str
    published_at: datetime  # timezone-aware
    source: str
    direction: str = "NEUTRAL"  # POSITIVE | NEGATIVE | NEUTRAL, only if the source states it


def freshness(event: CorporateEvent, now: datetime) -> str:
    if event.published_at > now:
        return "FUTURE"
    return "FRESH" if now - event.published_at <= MAX_AGE else "STALE"


def catalyst_view(events: list[CorporateEvent] | None, symbol: str, now: datetime) -> dict:
    if events is None:
        return {
            "status": "no_feed",
            "symbol": symbol,
            "catalysts": [],
            "authorizes_trade": False,
            "note": "No corporate-event feed is connected.",
        }
    mine = [e for e in events if e.symbol == symbol.upper()]
    rows = [
        {
            "kind": e.kind,
            "published_at": e.published_at.isoformat(timespec="minutes"),
            "source": e.source,
            "direction": e.direction,
            "freshness": freshness(e, now),
            "weight": KIND_WEIGHT.get(e.kind, 0.2),
        }
        for e in sorted(mine, key=lambda e: e.published_at, reverse=True)
    ]
    fresh_weights = [KIND_WEIGHT.get(e.kind, 0.2) for e in mine if freshness(e, now) == "FRESH"]
    return {
        "status": "ok",
        "symbol": symbol.upper(),
        "catalyst_weight": round(min(1.0, sum(fresh_weights)), 2),
        "catalysts": rows,
        "authorizes_trade": False,
        "note": "Context only. A catalyst does not place or approve a trade.",
    }
