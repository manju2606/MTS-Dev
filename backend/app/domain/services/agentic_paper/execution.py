"""Simulated order execution. Deterministic and broker-free.

This module has no broker dependency and no network I/O. It only computes what a fill would be
from quotes the caller already validated. A hard guard (assert_paper_mode) refuses to run unless
the configuration says paper mode, so live order placement is impossible from this code path.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from enum import StrEnum

from app.domain.services.agentic_paper.config import AgentConfig

D = Decimal
PRICE_Q = D("0.05")  # NSE tick size


class FillStatus(StrEnum):
    FILLED = "FILLED"
    PARTIAL = "PARTIAL"
    PENDING = "PENDING"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class Quote:
    bid: Decimal | None
    ask: Decimal | None
    ltp: Decimal | None
    volume_available: int | None  # volume we can assume tradable in this bar
    age_seconds: float | None


@dataclass(frozen=True)
class Fill:
    status: FillStatus
    quantity: int
    price: Decimal | None
    reason: str | None = None


def assert_paper_mode(config: AgentConfig) -> None:
    """Refuse to run unless the engine is explicitly in paper mode."""
    if not config.paper_mode_only:
        raise RuntimeError("agentic engine is paper-only; live execution is disabled")


def _tick(price: Decimal) -> Decimal:
    return (price / PRICE_Q).to_integral_value(rounding=ROUND_DOWN) * PRICE_Q


def _capped_quantity(quantity: int, volume: int | None, participation_pct: Decimal) -> int:
    if volume is None:
        return 0
    cap = int(D(volume) * participation_pct / D("100"))
    return min(quantity, cap)


def _adverse(price: Decimal, side: str, slippage_bps: Decimal) -> Decimal:
    factor = slippage_bps / D("10000")
    return price * (1 + factor) if side == "BUY" else price * (1 - factor)


def simulate_market_fill(*, side: str, quantity: int, quote: Quote, config: AgentConfig) -> Fill:
    """Market order: executes at the touch (ask for buys, bid for sells) plus adverse slippage."""
    assert_paper_mode(config)
    if quantity <= 0:
        return Fill(FillStatus.REJECTED, 0, None, "ZERO_QUANTITY")
    touch = quote.ask if side == "BUY" else quote.bid
    if touch is None or touch <= 0:
        return Fill(FillStatus.REJECTED, 0, None, "NO_EXECUTABLE_PRICE")
    qty = _capped_quantity(quantity, quote.volume_available, config.execution.max_participation_pct)
    if qty <= 0:
        return Fill(FillStatus.PENDING, 0, None, "NO_LIQUIDITY_THIS_BAR")
    price = _tick(_adverse(touch, side, config.execution.slippage_bps))
    status = FillStatus.FILLED if qty == quantity else FillStatus.PARTIAL
    return Fill(status, qty, price)


def simulate_limit_fill(
    *, side: str, quantity: int, limit: Decimal, quote: Quote, config: AgentConfig
) -> Fill:
    """Limit order: fills only when the touch crosses the limit. Otherwise it stays pending."""
    assert_paper_mode(config)
    if quantity <= 0:
        return Fill(FillStatus.REJECTED, 0, None, "ZERO_QUANTITY")
    touch = quote.ask if side == "BUY" else quote.bid
    if touch is None:
        return Fill(FillStatus.PENDING, 0, None, "NO_QUOTE")
    crosses = touch <= limit if side == "BUY" else touch >= limit
    if not crosses:
        return Fill(FillStatus.PENDING, 0, None, "LIMIT_NOT_REACHED")
    qty = _capped_quantity(quantity, quote.volume_available, config.execution.max_participation_pct)
    if qty <= 0:
        return Fill(FillStatus.PENDING, 0, None, "NO_LIQUIDITY_THIS_BAR")
    adverse = _adverse(touch, side, config.execution.slippage_bps)
    # Never worse than the limit.
    price = _tick(min(adverse, limit) if side == "BUY" else max(adverse, limit))
    status = FillStatus.FILLED if qty == quantity else FillStatus.PARTIAL
    return Fill(status, qty, price)


def simulate_btst_open_fill(
    *,
    side: str,
    quantity: int,
    reference_close: Decimal,
    open_price: Decimal | None,
    entry_low: Decimal,
    entry_high: Decimal,
    config: AgentConfig,
) -> Fill:
    """BTST entry at the next session open. The reference close is never used as the fill price.

    - Opening gap beyond tolerance: skipped (no chasing).
    - Open inside the entry range: filled at the open plus slippage.
    - Open better than the range (cheaper buy, higher sell): filled at the open.
    - Open worse than the range: skipped.
    """
    assert_paper_mode(config)
    if quantity <= 0:
        return Fill(FillStatus.REJECTED, 0, None, "ZERO_QUANTITY")
    if open_price is None or open_price <= 0:
        return Fill(FillStatus.REJECTED, 0, None, "NO_OPENING_PRICE")
    if reference_close <= 0:
        return Fill(FillStatus.REJECTED, 0, None, "NO_REFERENCE_PRICE")

    gap_pct = abs(open_price - reference_close) / reference_close * 100
    if gap_pct > config.execution.btst_gap_tolerance_pct:
        return Fill(FillStatus.REJECTED, 0, None, f"GAP_TOO_LARGE: {gap_pct:.2f}%")

    worse = open_price > entry_high if side == "BUY" else open_price < entry_low
    if worse:
        return Fill(FillStatus.REJECTED, 0, None, "OPEN_OUTSIDE_ENTRY_RANGE")

    price = _tick(_adverse(open_price, side, config.execution.slippage_bps))
    return Fill(FillStatus.FILLED, quantity, price)


def simulated_quote(
    *, ltp: Decimal, volume: int | None, age_seconds: float | None, half_spread_pct: Decimal
) -> Quote:
    """A quote built from the last traded price, for sources that give no bid or ask.

    The spread is an assumption, not a measurement: bid and ask sit half_spread_pct either side
    of the last price. Callers must label results as simulated.
    """
    if ltp is None or ltp <= 0:
        return Quote(bid=None, ask=None, ltp=None, volume_available=volume, age_seconds=age_seconds)
    half = ltp * half_spread_pct / D("100")
    return Quote(
        bid=_tick(ltp - half),
        ask=_tick(ltp + half),
        ltp=ltp,
        volume_available=volume,
        age_seconds=age_seconds,
    )
