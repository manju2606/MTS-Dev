"""Transparent AI score (0–100) and BUY/SELL/WAIT decision. Deterministic, no I/O.

The score is a weighted sum of component scores (each 0–1). It is a ranking aid. It is NOT a
calibrated probability of profit: that is reported separately by the prediction-outcome tracker.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

WEIGHTS: dict[str, int] = {
    "price_momentum": 20,
    "volume_confirmation": 15,
    "liquidity": 20,
    "technicals": 15,
    "market_sentiment": 15,
    "risk_reward": 10,
    "news_events": 5,
}
assert sum(WEIGHTS.values()) == 100, "score weights must total 100"


@dataclass(frozen=True)
class ScoreBreakdown:
    total: int
    components: dict[str, float]
    band: str


def clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def ai_score(components: dict[str, float]) -> ScoreBreakdown:
    """components: name -> value in [0, 1]. Missing components count as 0 (never inflate)."""
    unknown = set(components) - set(WEIGHTS)
    if unknown:
        raise ValueError(f"unknown score components: {sorted(unknown)}")
    contributions = {
        name: round(WEIGHTS[name] * clamp01(components.get(name, 0.0)), 2) for name in WEIGHTS
    }
    total = int(round(sum(contributions.values())))
    return ScoreBreakdown(total=total, components=contributions, band=score_band(total))


def score_band(score: int) -> str:
    if score >= 85:
        return "STRONG_OPPORTUNITY"
    if score >= 75:
        return "GOOD_OPPORTUNITY"
    if score >= 65:
        return "WATCHLIST"
    if score >= 50:
        return "WEAK"
    return "AVOID"


@dataclass(frozen=True)
class Decision:
    action: str  # BUY | SELL | WAIT
    reason: str


def decide(
    *,
    score: int,
    prob_up: Decimal,
    prob_down: Decimal,
    min_score: int,
    min_probability: Decimal,
    trend_up: bool,
) -> Decision:
    """BUY needs a high score, high probability of up, and an uptrend. SELL is the mirror image.

    Everything else is WAIT. Shorts are research signals only; the engine decides whether to
    execute them under its own rules.
    """
    if score >= min_score and prob_up >= min_probability and trend_up:
        return Decision("BUY", f"score {score}, P(up) {prob_up}, uptrend")
    if score >= min_score and prob_down >= min_probability and not trend_up:
        return Decision("SELL", f"score {score}, P(down) {prob_down}, downtrend")
    return Decision(
        "WAIT", f"score {score} / P(up) {prob_up} / P(down) {prob_down} did not all pass"
    )
