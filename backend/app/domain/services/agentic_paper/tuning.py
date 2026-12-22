"""Tunable engine settings, applying overrides, and the optimizer's suggestion rules.

Pure Python. The optimizer only suggests values. A suggestion takes effect only when someone
switches it on, which stores the value as an override. Overrides are bounded, and they never
change the paper-only guard or the fee schedule.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

from app.domain.services.agentic_paper.config import AgentConfig

D = Decimal

# Minimum number of evaluated predictions or closed trades before any suggestion is made.
MIN_SAMPLE = 20


@dataclass(frozen=True)
class Tunable:
    key: str
    label: str
    kind: str  # "int" or "decimal"
    low: Decimal
    high: Decimal


TUNABLES: dict[str, Tunable] = {
    t.key: t
    for t in (
        Tunable("scan_min_ai_score", "Minimum AI score for scan entries", "int", D("60"), D("95")),
        Tunable("btst_min_ai_score", "Minimum AI score for BTST calls", "int", D("60"), D("95")),
        Tunable(
            "btst_min_probability_up",
            "Minimum model chance of an up move for BTST",
            "decimal",
            D("0.50"),
            D("0.90"),
        ),
        Tunable(
            "max_risk_per_trade_pct",
            "Risk per trade (% of starting capital)",
            "decimal",
            D("0.10"),
            D("1.00"),
        ),
    )
}


def default_value(cfg: AgentConfig, key: str) -> Any:
    if key == "max_risk_per_trade_pct":
        return cfg.limits.max_risk_per_trade_pct
    return getattr(cfg, key)


def coerce(key: str, value: Any) -> Any:
    """Convert a stored or submitted value and clamp it to the tunable's bounds."""
    t = TUNABLES[key]
    v = int(value) if t.kind == "int" else D(str(value))
    v = min(max(v, t.low), t.high)
    return int(v) if t.kind == "int" else v.quantize(D("0.01"))


def apply_overrides(cfg: AgentConfig, overrides: Mapping[str, Any]) -> AgentConfig:
    """Return a copy of the config with the applied overrides. Unknown keys are ignored."""
    out = cfg
    for key, value in overrides.items():
        if key not in TUNABLES:
            continue
        v = coerce(key, value)
        if key == "max_risk_per_trade_pct":
            out = replace(out, limits=replace(out.limits, max_risk_per_trade_pct=v))
        else:
            out = replace(out, **{key: v})
    return out


@dataclass(frozen=True)
class Suggestion:
    key: str
    suggested: Any
    reason: str
    sample: int


def _rate(n: int, hits: float) -> float:
    return hits / n if n else 0.0


def suggest(cfg: AgentConfig, stats: Mapping[str, Any]) -> list[Suggestion]:
    """Turn outcome statistics into suggested values. Returns only rules that fire.

    stats keys (all optional; a missing or small sample gives no suggestion):
      scan_75_79: {"n", "hit"}   scan BUY outcomes with AI score 75-79, hit = target hit rate
      scan_80_plus: {"n", "hit"} same for AI score 80 and above
      btst_mid: {"n", "hit"}     BTST outcomes with model P(up) 0.65-0.75
      closed: {"n", "win_rate", "avg_win", "avg_loss"}  closed paper trades, all strategies
    """
    out: list[Suggestion] = []
    s75 = stats.get("scan_75_79") or {}
    s80 = stats.get("scan_80_plus") or {}
    if (
        s75.get("n", 0) >= MIN_SAMPLE
        and s80.get("n", 0) >= MIN_SAMPLE
        and s80["hit"] - s75["hit"] >= 0.10
        and cfg.scan_min_ai_score < 80
    ):
        out.append(
            Suggestion(
                "scan_min_ai_score",
                80,
                f"Scan calls scored 80+ hit target {s80['hit']:.0%} of the time, against "
                f"{s75['hit']:.0%} for 75-79.",
                min(s75["n"], s80["n"]),
            )
        )
    mid = stats.get("btst_mid") or {}
    if (
        mid.get("n", 0) >= MIN_SAMPLE
        and mid["hit"] < 0.50
        and cfg.btst_min_probability_up < D("0.70")
    ):
        out.append(
            Suggestion(
                "btst_min_probability_up",
                0.70,
                f"BTST calls with P(up) 0.65-0.75 hit target only {mid['hit']:.0%} of the time.",
                mid["n"],
            )
        )
    closed = stats.get("closed") or {}
    if (
        closed.get("n", 0) >= MIN_SAMPLE
        and closed["win_rate"] < 0.40
        and closed["avg_win"] > 0
        and closed["avg_loss"] > 1.5 * closed["avg_win"]
        and cfg.limits.max_risk_per_trade_pct > D("0.25")
    ):
        out.append(
            Suggestion(
                "max_risk_per_trade_pct",
                0.25,
                f"Closed trades win {closed['win_rate']:.0%} of the time, and the average loss "
                f"is more than 1.5 times the average win. Lower the risk per trade.",
                closed["n"],
            )
        )
    return out
