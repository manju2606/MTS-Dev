"""Execution quality metrics for paper orders. Pure Python, no I/O.

Slippage is measured against the expected price in basis points, where positive means the fill
was worse for us (a buy above expected, or a sell below it). Money is Decimal. Nothing here
places or changes an order.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from statistics import mean

D = Decimal
BPS = D("10000")


@dataclass(frozen=True)
class OrderRecord:
    strategy: str
    side: str  # BUY | SELL
    status: str  # FILLED | PARTIAL | REJECTED | CANCELLED
    requested_qty: int
    filled_qty: int
    expected_price: Decimal | None
    executed_price: Decimal | None
    fees: Decimal
    reason: str | None = None  # the risk reason a rejected order gives


def slippage_bps(side: str, expected: Decimal, executed: Decimal) -> Decimal:
    raw = (executed - expected) / expected * BPS
    return raw if side == "BUY" else -raw


def _p90(values: list[float]) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(round(0.9 * (len(s) - 1))))]


def _block(rows: list[OrderRecord]) -> dict:
    """One set of quality figures: fill rate, rejects, partials, slippage and fees."""
    n = len(rows)
    filled = [r for r in rows if r.status in ("FILLED", "PARTIAL") and r.filled_qty > 0]
    slips = [
        float(slippage_bps(r.side, r.expected_price, r.executed_price))
        for r in filled
        if r.expected_price and r.executed_price
    ]
    gross = sum((D(r.filled_qty) * (r.executed_price or D(0)) for r in filled), D(0))
    fees = sum((r.fees for r in filled), D(0))
    if n == 0:
        return {
            "orders": 0,
            "fill_rate_pct": None,
            "reject_rate_pct": None,
            "partial_fill_pct": None,
            "mean_slippage_bps": None,
            "p90_abs_slippage_bps": None,
            "fees_pct_of_gross": None,
            "worst_slippage_bps": None,
        }
    return {
        "orders": n,
        "fill_rate_pct": round(len(filled) / n * 100, 2),
        "reject_rate_pct": round(sum(1 for r in rows if r.status == "REJECTED") / n * 100, 2),
        "partial_fill_pct": round(
            sum(1 for r in filled if r.filled_qty < r.requested_qty) / n * 100, 2
        ),
        "mean_slippage_bps": round(mean(slips), 2) if slips else None,
        "p90_abs_slippage_bps": round(_p90([abs(x) for x in slips]) or 0, 2) if slips else None,
        "fees_pct_of_gross": round(float(fees / gross * 100), 3) if gross > 0 else None,
        "worst_slippage_bps": round(max(slips), 2) if slips else None,
    }


def summarise(orders: Iterable[OrderRecord]) -> dict:
    """Per-strategy quality: fill rate, reject rate, slippage and fees."""
    groups: dict[str, list[OrderRecord]] = {}
    for o in orders:
        groups.setdefault(o.strategy, []).append(o)
    return {strategy: _block(rows) for strategy, rows in sorted(groups.items())}


def overall(orders: Iterable[OrderRecord]) -> dict:
    """The same figures across every order, regardless of strategy."""
    return _block(list(orders))


def reject_reasons(orders: Iterable[OrderRecord], top: int = 8) -> list[dict]:
    """Most common rejection reasons, most frequent first."""
    from collections import Counter

    counts = Counter(o.reason for o in orders if o.status == "REJECTED" and o.reason)
    return [{"reason": k, "count": n} for k, n in counts.most_common(top)]
