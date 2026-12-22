"""Stop-loss and target logic for an open paper position. Deterministic, bar-based.

Conservative rules, documented because they change results:
- If a bar's range touches both the stop and a target, the stop is assumed to hit first.
- A gap through the stop fills at the bar's open (the worse price), not at the stop level.
- Target 1 closes a fraction of the position and moves the stop to breakeven.
- Target 2 closes the remainder.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.domain.services.agentic_paper.config import AgentConfig


class ExitKind(StrEnum):
    STOP = "STOP"
    TARGET1 = "TARGET1"
    TARGET2 = "TARGET2"


@dataclass(frozen=True)
class PositionLevels:
    side: str  # BUY (long) or SELL (short)
    entry: Decimal
    stop: Decimal
    target1: Decimal
    target2: Decimal
    target1_hit: bool = False


@dataclass(frozen=True)
class Bar:
    open: Decimal
    high: Decimal
    low: Decimal


@dataclass(frozen=True)
class ExitAction:
    kind: ExitKind
    price: Decimal
    fraction_of_remaining: Decimal  # 1 closes everything that is left


def next_exit_action(levels: PositionLevels, bar: Bar, config: AgentConfig) -> ExitAction | None:
    if levels.side not in ("BUY", "SELL"):
        raise ValueError(f"invalid side {levels.side!r}")
    one = Decimal("1")

    if levels.side == "BUY":
        if bar.open <= levels.stop:
            return ExitAction(ExitKind.STOP, bar.open, one)
        if bar.low <= levels.stop:
            return ExitAction(ExitKind.STOP, levels.stop, one)
        if levels.target1_hit:
            if bar.high >= levels.target2:
                return ExitAction(ExitKind.TARGET2, levels.target2, one)
            return None
        if bar.high >= levels.target1:
            return ExitAction(ExitKind.TARGET1, levels.target1, config.target1_fraction)
        return None

    # SELL (short): stop is above entry, targets are below.
    if bar.open >= levels.stop:
        return ExitAction(ExitKind.STOP, bar.open, one)
    if bar.high >= levels.stop:
        return ExitAction(ExitKind.STOP, levels.stop, one)
    if levels.target1_hit:
        if bar.low <= levels.target2:
            return ExitAction(ExitKind.TARGET2, levels.target2, one)
        return None
    if bar.low <= levels.target1:
        return ExitAction(ExitKind.TARGET1, levels.target1, config.target1_fraction)
    return None


def breakeven_stop(levels: PositionLevels) -> Decimal:
    """Stop after target 1 is hit: moved to entry so the remainder cannot lose money."""
    return levels.entry
