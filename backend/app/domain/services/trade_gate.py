"""Pre-trade gate for manual live orders.

Every manual order must carry a stop loss, a target and a reference price, and must agree
with the stock's latest AI signal: same direction, recent, and confident enough. An explicit
override skips the AI checks only. It never skips the risk checks, because risk controls
always override AI signals.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.domain.models.ai_signal import AISignal

MIN_AI_CONFIDENCE = 0.6
MAX_SIGNAL_AGE = timedelta(hours=2)


@dataclass(frozen=True)
class GateResult:
    passed: bool
    reasons: list[str]


def check_order_gate(
    *,
    signal: str,
    price: float | None,
    stop_loss: float | None,
    target: float | None,
    latest_ai: AISignal | None,
    now: datetime,
    override: bool,
) -> GateResult:
    reasons: list[str] = []

    if price is None or stop_loss is None or target is None:
        reasons.append("Price, stop loss and target are all required for a manual order")

    if not override:
        if latest_ai is None:
            reasons.append("No AI signal for this stock. Run the AI analysis first.")
        else:
            age = now - latest_ai.created_at
            if age > MAX_SIGNAL_AGE:
                reasons.append(
                    f"Latest AI signal is {int(age.total_seconds() // 60)} minutes old "
                    f"(max {int(MAX_SIGNAL_AGE.total_seconds() // 60)}). Re-run the analysis."
                )
            if latest_ai.signal.upper() != signal.upper():
                reasons.append(
                    f"AI signal is {latest_ai.signal}, but this order is {signal}"
                )
            if latest_ai.confidence < MIN_AI_CONFIDENCE:
                reasons.append(
                    f"AI confidence {latest_ai.confidence:.2f} is below the minimum "
                    f"{MIN_AI_CONFIDENCE:.2f}"
                )

    return GateResult(passed=not reasons, reasons=reasons)
