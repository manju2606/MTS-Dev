"""Simulated trading charges for Indian equities. Deterministic, Decimal-based, no I/O."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.domain.services.agentic_paper.config import FeeSchedule

D = Decimal
CENT = D("0.01")


@dataclass(frozen=True)
class ChargeBreakdown:
    brokerage: Decimal
    stt: Decimal
    exchange: Decimal
    sebi: Decimal
    stamp: Decimal
    gst: Decimal

    @property
    def total(self) -> Decimal:
        return self.brokerage + self.stt + self.exchange + self.sebi + self.stamp + self.gst


def _r(v: Decimal) -> Decimal:
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


def compute_charges(
    *, side: str, product: str, quantity: int, price: Decimal, schedule: FeeSchedule
) -> ChargeBreakdown:
    """Charges for one executed order.

    side: "BUY" or "SELL". product: "MIS" (intraday) or "CNC" (delivery).
    """
    if side not in ("BUY", "SELL"):
        raise ValueError(f"invalid side {side!r}")
    if product not in ("MIS", "CNC"):
        raise ValueError(f"invalid product {product!r}")
    if quantity <= 0 or price <= 0:
        raise ValueError("quantity and price must be positive")

    turnover = price * quantity
    if product == "MIS":
        brokerage = min(turnover * schedule.intraday_brokerage_pct, schedule.intraday_brokerage_cap)
        stt = turnover * schedule.stt_intraday_sell_pct if side == "SELL" else D("0")
        stamp = turnover * schedule.stamp_intraday_buy_pct if side == "BUY" else D("0")
    else:
        brokerage = D("0")
        stt = turnover * schedule.stt_delivery_pct
        stamp = turnover * schedule.stamp_delivery_buy_pct if side == "BUY" else D("0")

    exchange = turnover * schedule.exchange_txn_pct
    sebi = turnover * schedule.sebi_fee_pct
    gst = (brokerage + exchange + sebi) * schedule.gst_pct

    return ChargeBreakdown(
        brokerage=_r(brokerage),
        stt=_r(stt),
        exchange=_r(exchange),
        sebi=_r(sebi),
        stamp=_r(stamp),
        gst=_r(gst),
    )
