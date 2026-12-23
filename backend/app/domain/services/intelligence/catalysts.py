"""Corporate events and catalysts (Module 5). Pure Python.

No event feed is connected in this repository. When no events are supplied, the result says
"no_feed" and claims nothing. Events are never invented. A catalyst is context for a trade, not
an authorization: the output always carries authorizes_trade=False.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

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


SCHEDULED_BACK_DAYS = 7
SCHEDULED_AHEAD_DAYS = 30


def classify_action(action_type: str, purpose: str) -> str:
    """Map an NSE corporate action to a catalyst kind. Demergers are reported as their own kind."""
    t = (action_type or "").upper()
    if t in ("DIVIDEND", "BONUS", "SPLIT", "RIGHTS"):
        return t
    if "demerger" in (purpose or "").lower():
        return "DEMERGER"
    return "OTHER"


def scheduled_events(
    actions: dict[str, list[dict]],
    today: date,
    back: int = SCHEDULED_BACK_DAYS,
    ahead: int = SCHEDULED_AHEAD_DAYS,
) -> list[dict]:
    """Corporate actions whose ex-date falls in the window, sorted by date. Each is labelled
    UPCOMING or RECENT. The ex-date is when the action takes effect, not a trade signal."""
    lo, hi = today - timedelta(days=back), today + timedelta(days=ahead)
    out: list[dict] = []
    for symbol, rows in actions.items():
        for r in rows:
            try:
                d = date.fromisoformat(str(r.get("exDate")))
            except ValueError:
                continue
            if not lo <= d <= hi:
                continue
            out.append(
                {
                    "symbol": symbol,
                    "ex_date": d.isoformat(),
                    "kind": classify_action(
                        str(r.get("actionType", "")), str(r.get("purpose", ""))
                    ),
                    "purpose": r.get("purpose"),
                    "timing": "UPCOMING" if d >= today else "RECENT",
                    "authorizes_trade": False,
                }
            )
    return sorted(out, key=lambda e: (e["ex_date"], e["symbol"]))
