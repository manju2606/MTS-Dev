"""Execution quality of paper orders. Pure Python.

Slippage is the executed price against the requested (signal) price, in basis points. Positive means
the fill was worse for us: a buy filled above, or a sell below, the requested price. The fills are
simulated, so this measures the simulated execution cost, not live exchange fills.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

BPS = 10_000.0
TOP_REASONS = 8


@dataclass(frozen=True)
class OrderRow:
    side: str
    strategy: str
    status: str
    requested_price: float | None
    executed_price: float | None
    filled_quantity: int
    fees: float
    reason: str | None


def slippage_bps(row: OrderRow) -> float | None:
    if row.requested_price is None or row.executed_price is None or row.requested_price <= 0:
        return None
    move = (row.executed_price - row.requested_price) / row.requested_price * BPS
    return round(move if row.side == "BUY" else -move, 2)


def _avg(xs: list[float]) -> float | None:
    return round(sum(xs) / len(xs), 2) if xs else None


def _block(rows: list[OrderRow]) -> dict[str, Any]:
    total = len(rows)
    filled = [r for r in rows if r.status in ("FILLED", "PARTIAL") and r.filled_quantity > 0]
    rejected = [r for r in rows if r.status == "REJECTED"]
    slips = [s for s in (slippage_bps(r) for r in filled) if s is not None]
    notional = sum((r.executed_price or 0.0) * r.filled_quantity for r in filled)
    fees = sum(r.fees for r in filled)
    return {
        "orders": total,
        "filled": sum(1 for r in filled if r.status == "FILLED"),
        "partial": sum(1 for r in filled if r.status == "PARTIAL"),
        "rejected": len(rejected),
        "fill_rate_pct": round(len(filled) / total * 100, 1) if total else None,
        "avg_slippage_bps": _avg(slips),
        "worst_slippage_bps": max(slips) if slips else None,
        "fees_total": round(fees, 2),
        "fees_bps_of_notional": round(fees / notional * BPS, 2) if notional > 0 else None,
    }


def summarise(rows: list[OrderRow]) -> dict[str, Any]:
    by_strategy: dict[str, list[OrderRow]] = defaultdict(list)
    for r in rows:
        by_strategy[r.strategy].append(r)
    reasons = Counter(r.reason for r in rows if r.status == "REJECTED" and r.reason)
    return {
        "overall": _block(rows),
        "by_strategy": {k: _block(v) for k, v in sorted(by_strategy.items())},
        "reject_reasons": [{"reason": k, "count": n} for k, n in reasons.most_common(TOP_REASONS)],
    }
