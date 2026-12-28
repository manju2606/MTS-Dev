"""MTS PRO decisions for one cycle. Pure functions: no database, no network.

Exits: a stop or target touch on a bar after the entry bar ends the trade at that level; at or
after the force-exit time the trade closes at the last close. Entries: only before the entry cutoff,
from the agent's own strategy, subject to that agent's limits only.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import time

from app.domain.services.mts_pro.indicators import Bar, latest_session
from app.domain.services.mts_pro.portfolio import (
    AgentLimits,
    AgentState,
    entry_block_reasons,
    size_position,
)
from app.domain.services.mts_pro.strategies import AGENTS

ENTRY_CUTOFF = time(15, 10)
FORCE_EXIT = time(15, 15)


@dataclass(frozen=True)
class OpenPos:
    trade_id: str
    symbol: str
    side: str
    entry: float
    stop: float
    target: float
    atr: float
    quantity: int
    entry_index: int


@dataclass(frozen=True)
class Close:
    trade_id: str
    price: float
    reason: str  # STOP | TARGET | TIME


@dataclass(frozen=True)
class Open:
    symbol: str
    side: str
    entry: float
    stop: float
    target: float
    atr: float
    quantity: int
    entry_index: int


def decide_exits(
    positions: list[OpenPos], bars_by_symbol: dict[str, list[Bar]], now: time
) -> list[Close]:
    closes: list[Close] = []
    for p in positions:
        session = latest_session(bars_by_symbol.get(p.symbol, []))
        after = session[p.entry_index + 1 :] if session else []
        hit: Close | None = None
        for b in after:
            if p.side == "BUY":
                if b.low <= p.stop:
                    hit = Close(p.trade_id, min(b.open, p.stop), "STOP")
                    break
                if b.high >= p.target:
                    hit = Close(p.trade_id, max(b.open, p.target), "TARGET")
                    break
            else:
                if b.high >= p.stop:
                    hit = Close(p.trade_id, max(b.open, p.stop), "STOP")
                    break
                if b.low <= p.target:
                    hit = Close(p.trade_id, min(b.open, p.target), "TARGET")
                    break
        if hit is None and now >= FORCE_EXIT and session:
            hit = Close(p.trade_id, session[-1].close, "TIME")
        if hit is not None:
            closes.append(hit)
    return closes


def decide_entries(
    strategy: str,
    limits: AgentLimits,
    state: AgentState,
    bars_by_symbol: dict[str, list[Bar]],
    now: time,
) -> list[Open]:
    """New entries for one agent. State updates as entries are added, so later entries in the
    same cycle see the earlier ones."""
    if now >= ENTRY_CUTOFF:
        return []
    fn = AGENTS[strategy]
    opens: list[Open] = []
    for symbol in sorted(bars_by_symbol):
        bars = bars_by_symbol[symbol]
        if not bars or entry_block_reasons(limits, state, symbol):
            continue
        sig = fn(bars)
        if sig is None:
            continue
        session = latest_session(bars)
        qty, reason = size_position(limits, sig.entry, sig.stop, state)
        if reason is not None or qty <= 0:
            continue
        opens.append(
            Open(symbol, sig.side, sig.entry, sig.stop, sig.target, sig.atr, qty, len(session) - 1)
        )
        state.open_symbols.add(symbol)
        state.open_positions += 1
        state.invested += sig.entry * qty
        state.trades_today += 1
    return opens
