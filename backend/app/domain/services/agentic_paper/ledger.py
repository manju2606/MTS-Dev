"""Double-entry style cash and position ledger. Every change to cash or holdings is an entry.

Balances are derived from entries, so reconciliation is a real check: the cash and positions
implied by the ledger must equal the portfolio's stored values.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

D = Decimal


@dataclass(frozen=True)
class LedgerEntry:
    kind: str  # CAPITAL | BUY | SELL | FEE
    symbol: str | None
    quantity: int
    cash_delta: Decimal  # signed effect on cash
    ref: str  # order or trade id, for audit


@dataclass
class Ledger:
    entries: list[LedgerEntry] = field(default_factory=list)

    def add(self, entry: LedgerEntry) -> None:
        self.entries.append(entry)

    def cash(self) -> Decimal:
        return sum((e.cash_delta for e in self.entries), D("0"))

    def positions(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for e in self.entries:
            if e.symbol is None or e.kind not in ("BUY", "SELL"):
                continue
            signed = e.quantity if e.kind == "BUY" else -e.quantity
            out[e.symbol] = out.get(e.symbol, 0) + signed
        return {s: q for s, q in out.items() if q != 0}


def reconcile(
    ledger: Ledger, *, stored_cash: Decimal, stored_positions: dict[str, int]
) -> list[str]:
    """Return a list of discrepancies. An empty list means the portfolio reconciles."""
    issues: list[str] = []
    if ledger.cash() != stored_cash:
        issues.append(f"CASH_MISMATCH: ledger {ledger.cash()} vs stored {stored_cash}")
    derived = ledger.positions()
    for symbol in sorted(set(derived) | set(stored_positions)):
        if derived.get(symbol, 0) != stored_positions.get(symbol, 0):
            issues.append(
                f"POSITION_MISMATCH {symbol}: ledger {derived.get(symbol, 0)} "
                f"vs stored {stored_positions.get(symbol, 0)}"
            )
    return issues
