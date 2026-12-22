"""Position sizing: quantity = max permitted risk / |entry - stop|.

Lot-aware and capped by available exposure.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

D = Decimal


@dataclass(frozen=True)
class SizedPosition:
    quantity: int
    risk_amount: Decimal  # rupee risk at the stop
    investment: Decimal  # quantity * entry
    reason: str | None  # why quantity is 0, if it is


def size_position(
    *,
    entry: Decimal,
    stop_loss: Decimal,
    max_planned_risk: Decimal,
    available_exposure: Decimal,
    lot_size: int = 1,
) -> SizedPosition:
    """Return the largest lot-multiple quantity that keeps risk and exposure within limits."""
    if entry <= 0 or stop_loss <= 0:
        return SizedPosition(0, D("0"), D("0"), "entry and stop must be positive")
    per_share_risk = abs(entry - stop_loss)
    if per_share_risk == 0:
        return SizedPosition(0, D("0"), D("0"), "stop equals entry")
    if lot_size < 1:
        raise ValueError("lot_size must be >= 1")

    by_risk = int(max_planned_risk // per_share_risk)
    by_exposure = int(max(available_exposure, D("0")) // entry)
    raw = min(by_risk, by_exposure)
    quantity = (raw // lot_size) * lot_size
    if quantity <= 0:
        reason = (
            "risk budget too small for one lot" if by_risk < lot_size else "exposure limit reached"
        )
        return SizedPosition(0, D("0"), D("0"), reason)

    return SizedPosition(
        quantity=quantity,
        risk_amount=(per_share_risk * quantity).quantize(D("0.01")),
        investment=(entry * quantity).quantize(D("0.01")),
        reason=None,
    )
