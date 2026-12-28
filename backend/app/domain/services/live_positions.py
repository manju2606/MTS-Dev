"""Positions rebuilt from filled live orders, using average cost.

Orders are the source of truth: a position is whatever the filled BUY and SELL
orders add up to, so it survives restarts and does not depend on in-memory
broker state.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.domain.models.order import LiveOrder


def normalise_symbol(symbol: str) -> str:
    """'DRREDDY.NS' and 'DRREDDY' refer to the same stock."""
    s = symbol.strip().upper()
    for suffix in (".NS", ".BO"):
        if s.endswith(suffix):
            return s[: -len(suffix)]
    return s


@dataclass
class LivePosition:
    symbol: str
    quantity: int = 0  # signed: >0 long, <0 short, 0 closed
    avg_price: float = 0.0
    realized_pnl: float = 0.0
    opened_at: datetime | None = None
    last_fill_at: datetime | None = None
    exchange: str = "NSE"

    @property
    def is_open(self) -> bool:
        return self.quantity != 0


def build_positions(orders: Iterable[LiveOrder]) -> dict[str, LivePosition]:
    """Net every filled order per symbol, in fill order."""
    filled = [
        o
        for o in orders
        if o.status == "filled" and o.fill_price is not None and o.quantity > 0
    ]
    filled.sort(key=lambda o: o.fill_time or o.created_at)

    positions: dict[str, LivePosition] = {}
    for o in filled:
        key = normalise_symbol(o.symbol)
        pos = positions.setdefault(key, LivePosition(symbol=key, exchange=o.exchange))
        when = o.fill_time or o.created_at
        signed = o.quantity if o.signal == "BUY" else -o.quantity
        _apply_fill(pos, signed, float(o.fill_price), when)
    return positions


def _apply_fill(pos: LivePosition, signed: int, price: float, when: datetime) -> None:
    pos.last_fill_at = when
    old = pos.quantity
    new = old + signed

    if old == 0 or (old > 0) == (signed > 0):
        # Opening, or adding to the same side: average the cost.
        total = abs(old) + abs(signed)
        pos.avg_price = (abs(old) * pos.avg_price + abs(signed) * price) / total
        if old == 0:
            pos.opened_at = when
        pos.quantity = new
        return

    # Reducing, closing or flipping: realise P&L on the part that closes.
    closed_qty = min(abs(signed), abs(old))
    direction = 1 if old > 0 else -1
    pos.realized_pnl += closed_qty * (price - pos.avg_price) * direction

    if new == 0:
        pos.quantity = 0
        pos.avg_price = 0.0
        pos.opened_at = None
    elif (new > 0) == (old > 0):
        pos.quantity = new  # still on the same side, cost unchanged
    else:
        # Flipped through zero: the remainder opens at this fill's price.
        pos.quantity = new
        pos.avg_price = price
        pos.opened_at = when


def open_position_rows(positions: dict[str, LivePosition]) -> list[dict[str, Any]]:
    """Open positions in the shape the Live page expects (symbol, exchange, signal, qty, avg)."""
    rows = []
    for pos in positions.values():
        if not pos.is_open:
            continue
        rows.append(
            {
                "symbol": pos.symbol,
                "exchange": pos.exchange,
                "signal": "BUY" if pos.quantity > 0 else "SELL",
                "quantity": abs(pos.quantity),
                "avg_price": round(pos.avg_price, 2),
            }
        )
    return rows


def position_view(pos: LivePosition, ltp: float | None) -> dict[str, Any]:
    """Shape a position for the watchlist: status, buy price, LTP and P&L."""
    invested = abs(pos.quantity) * pos.avg_price if pos.is_open else 0.0
    unrealized: float | None = None
    if pos.is_open and ltp is not None:
        unrealized = (ltp - pos.avg_price) * pos.quantity
    total = pos.realized_pnl + (unrealized or 0.0)
    pct = round(unrealized / invested * 100, 2) if unrealized is not None and invested else None

    return {
        "status": "OPEN" if pos.is_open else "CLOSED",
        "quantity": pos.quantity,
        "avg_price": round(pos.avg_price, 2),
        "ltp": ltp,
        "invested": round(invested, 2),
        "unrealized_pnl": round(unrealized, 2) if unrealized is not None else None,
        "realized_pnl": round(pos.realized_pnl, 2),
        "total_pnl": round(total, 2),
        "total_pnl_pct": pct,
        "opened_at": pos.opened_at.isoformat() if pos.opened_at else None,
    }
