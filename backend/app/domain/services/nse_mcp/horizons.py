"""Rule-based trade screens for five horizons, built from NSE MCP market data.

Pure Python: no framework or I/O imports. Every idea carries the fields required by
the AI recommendation schema (signal, confidence, entry, stop, target, R:R, holding
period, explanation). These are mechanical screens, not predictions or advice.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

MIN_AVG_VOLUME = 1_000_000  # shares/day, liquidity floor
MIN_PRICE = 20.0
MIN_PASS_RATIO = 0.75  # share of rules that must pass for an idea to be listed


@dataclass
class StockSnapshot:
    symbol: str
    ltp: float | None = None  # live or last traded price
    open: float | None = None
    high: float | None = None
    low: float | None = None
    prev_close: float | None = None
    pct_change: float | None = None
    volume: float | None = None
    avg_volume: float | None = None  # 30-day average
    volume_vs_avg_pct: float | None = None
    ma20: float | None = None
    ma50: float | None = None
    ma200: float | None = None
    high52: float | None = None
    low52: float | None = None
    pos52: float | None = None  # 0..100 position in 52-week range
    perf_1w: float | None = None
    perf_1m: float | None = None
    perf_6m: float | None = None
    perf_1y: float | None = None
    ann_vol_pct: float | None = None
    quote_time: str | None = None


@dataclass
class Rule:
    label: str
    passed: bool


@dataclass
class TradeIdea:
    horizon: str
    symbol: str
    signal: str  # BUY | SELL | HOLD
    confidence: float
    entry_price: float | None
    stop_loss: float | None
    target: float | None
    risk_reward_ratio: float | None
    holding_period: str
    explanation: str
    rules: list[Rule] = field(default_factory=list)

    @property
    def pass_ratio(self) -> float:
        if not self.rules:
            return 0.0
        return sum(r.passed for r in self.rules) / len(self.rules)


@dataclass(frozen=True)
class HorizonSpec:
    key: str
    label: str
    side: str  # BUY or SELL
    holding_period: str
    rules: list[tuple[str, Callable[[StockSnapshot], bool | None]]]
    levels: Callable[[StockSnapshot], tuple[float, float] | None]  # -> (stop, target)
    min_pass: float = MIN_PASS_RATIO  # intraday screens require every rule


# ── helpers ───────────────────────────────────────────────────────────────────


def _ordered(*vals: float | None, desc: bool) -> bool | None:
    """True when the values are strictly descending (desc) or ascending. None if any is missing."""
    if any(v is None for v in vals):
        return None
    nums = [float(v) for v in vals if v is not None]
    pairs = list(zip(nums, nums[1:], strict=False))
    return all(a > b for a, b in pairs) if desc else all(a < b for a, b in pairs)


def _gt(v: float | None, x: float) -> bool | None:
    return None if v is None else v > x


def _lt(v: float | None, x: float) -> bool | None:
    return None if v is None else v < x


def _between(v: float | None, lo: float, hi: float) -> bool | None:
    return None if v is None else lo <= v <= hi


def _in_upper_range(s: StockSnapshot, frac: float) -> bool | None:
    if None in (s.ltp, s.high, s.low) or s.high <= s.low:  # type: ignore[operator]
        return None
    return (s.ltp - s.low) / (s.high - s.low) >= frac  # type: ignore[operator]


def _in_lower_range(s: StockSnapshot, frac: float) -> bool | None:
    if None in (s.ltp, s.high, s.low) or s.high <= s.low:  # type: ignore[operator]
        return None
    return (s.ltp - s.low) / (s.high - s.low) <= frac  # type: ignore[operator]


def _liquid(s: StockSnapshot) -> bool | None:
    if s.avg_volume is None or s.ltp is None:
        return None
    return s.avg_volume >= MIN_AVG_VOLUME and s.ltp >= MIN_PRICE


def _long_levels_intraday(s: StockSnapshot) -> tuple[float, float] | None:
    if s.ltp is None or s.low is None:
        return None
    stop = max(s.low, s.ltp * 0.99)
    return stop, s.ltp + 2 * (s.ltp - stop)


def _short_levels_intraday(s: StockSnapshot) -> tuple[float, float] | None:
    if s.ltp is None or s.high is None:
        return None
    stop = min(s.high, s.ltp * 1.01)
    return stop, s.ltp - 2 * (stop - s.ltp)


def _btst_levels(s: StockSnapshot) -> tuple[float, float] | None:
    if s.ltp is None or s.low is None:
        return None
    stop = max(s.low, s.ltp * 0.98)
    return stop, s.ltp + 2 * (s.ltp - stop)


def _swing_levels(s: StockSnapshot) -> tuple[float, float] | None:
    if s.ltp is None or s.ma50 is None:
        return None
    stop = max(s.ma50 * 0.99, s.ltp * 0.92)
    return stop, s.ltp + 2 * (s.ltp - stop)


def _short_swing_levels(s: StockSnapshot) -> tuple[float, float] | None:
    if s.ltp is None or s.ma20 is None:
        return None
    stop = min(s.ma20 * 1.01, s.ltp * 1.08)
    return stop, s.ltp - 2 * (stop - s.ltp)


def _long_levels(s: StockSnapshot) -> tuple[float, float] | None:
    if s.ltp is None or s.ma200 is None:
        return None
    stop = max(s.ma200 * 0.95, s.ltp * 0.85)
    return stop, s.ltp + 2 * (s.ltp - stop)


HORIZONS: list[HorizonSpec] = [
    HorizonSpec(
        key="intraday_long",
        label="Intraday · Long",
        side="BUY",
        holding_period="Same session — exit by 15:15 IST",
        rules=[
            ("Day move between +0.5% and +5%", lambda s: _between(s.pct_change, 0.5, 5.0)),
            ("Trading near day high (top 25% of range)", lambda s: _in_upper_range(s, 0.75)),
            (
                "Trading above today's open",
                lambda s: None if s.open is None or s.ltp is None else s.ltp > s.open,
            ),
            ("Liquid: 30d avg volume ≥ 1M and price ≥ ₹20", _liquid),
        ],
        levels=_long_levels_intraday,
        min_pass=1.0,
    ),
    HorizonSpec(
        key="intraday_short",
        label="Intraday · Short",
        side="SELL",
        holding_period="Same session — cover by 15:15 IST",
        rules=[
            ("Day move between -5% and -0.5%", lambda s: _between(s.pct_change, -5.0, -0.5)),
            ("Trading near day low (bottom 25% of range)", lambda s: _in_lower_range(s, 0.25)),
            (
                "Trading below today's open",
                lambda s: None if s.open is None or s.ltp is None else s.ltp < s.open,
            ),
            ("Liquid: 30d avg volume ≥ 1M and price ≥ ₹20", _liquid),
        ],
        levels=_short_levels_intraday,
        min_pass=1.0,
    ),
    HorizonSpec(
        key="btst",
        label="BTST",
        side="BUY",
        holding_period="1 session — buy today, sell next session",
        rules=[
            ("Closed up between +0.5% and +5%", lambda s: _between(s.pct_change, 0.5, 5.0)),
            ("Closed in top 25% of day range", lambda s: _in_upper_range(s, 0.75)),
            ("Volume ≥ 1.2× 30-day average", lambda s: _gt(s.volume_vs_avg_pct, 20.0)),
            (
                "Close above 20-day MA",
                lambda s: None if s.ma20 is None or s.ltp is None else s.ltp > s.ma20,
            ),
            ("Liquid: 30d avg volume ≥ 1M and price ≥ ₹20", _liquid),
        ],
        levels=_btst_levels,
    ),
    HorizonSpec(
        key="swing",
        label="Swing",
        side="BUY",
        holding_period="1–3 weeks",
        rules=[
            (
                "Price > 20-day MA > 50-day MA",
                lambda s: _ordered(s.ltp, s.ma20, s.ma50, desc=True),
            ),
            ("1-week return positive", lambda s: _gt(s.perf_1w, 0.0)),
            ("1-month return positive", lambda s: _gt(s.perf_1m, 0.0)),
            ("Mid-to-upper 52-week range (40–90%)", lambda s: _between(s.pos52, 40.0, 90.0)),
            (
                "Annualised volatility ≤ 45%",
                lambda s: None if s.ann_vol_pct is None else s.ann_vol_pct <= 45.0,
            ),
        ],
        levels=_swing_levels,
    ),
    HorizonSpec(
        key="short",
        label="Short (bearish)",
        side="SELL",
        holding_period="1–4 weeks — short-sell setup",
        rules=[
            (
                "Price < 20-day MA < 50-day MA",
                lambda s: _ordered(s.ltp, s.ma20, s.ma50, desc=False),
            ),
            ("1-week return negative", lambda s: _lt(s.perf_1w, 0.0)),
            ("1-month return negative", lambda s: _lt(s.perf_1m, 0.0)),
            ("Lower half of 52-week range (≤ 40%)", lambda s: _between(s.pos52, 0.0, 40.0)),
            (
                "Annualised volatility ≤ 45%",
                lambda s: None if s.ann_vol_pct is None else s.ann_vol_pct <= 45.0,
            ),
        ],
        levels=_short_swing_levels,
    ),
    HorizonSpec(
        key="long_term",
        label="Long term",
        side="BUY",
        holding_period="6–24 months",
        rules=[
            (
                "Price above 200-day MA",
                lambda s: None if s.ma200 is None or s.ltp is None else s.ltp > s.ma200,
            ),
            ("1-year return positive", lambda s: _gt(s.perf_1y, 0.0)),
            ("6-month return positive", lambda s: _gt(s.perf_6m, 0.0)),
            (
                "Within 25% of 52-week high",
                lambda s: None if s.high52 is None or s.ltp is None else s.ltp >= 0.75 * s.high52,
            ),
            (
                "Annualised volatility ≤ 40%",
                lambda s: None if s.ann_vol_pct is None else s.ann_vol_pct <= 40.0,
            ),
        ],
        levels=_long_levels,
    ),
]


def evaluate(snapshot: StockSnapshot, spec: HorizonSpec) -> TradeIdea | None:
    """Score one stock against one horizon. Returns None when the screen does not apply."""
    # Uncomputable rules (None) count as failed, so missing data never inflates confidence.
    rules = [Rule(label=label, passed=fn(snapshot) is True) for label, fn in spec.rules]
    passed = sum(r.passed for r in rules)
    ratio = passed / len(rules)
    levels = spec.levels(snapshot)
    if levels is None or snapshot.ltp is None:
        return None
    stop, target = levels
    risk = abs(snapshot.ltp - stop)
    reward = abs(target - snapshot.ltp)
    if risk <= 0 or reward <= 0:
        return None
    if spec.side == "BUY" and not (stop < snapshot.ltp < target):
        return None
    if spec.side == "SELL" and not (target < snapshot.ltp < stop):
        return None

    failed = [r.label for r in rules if not r.passed]
    listed = ratio >= spec.min_pass
    explanation = f"{passed}/{len(rules)} rules met." + (
        f" Not met: {'; '.join(failed)}." if failed else " All rules met."
    )
    return TradeIdea(
        horizon=spec.key,
        symbol=snapshot.symbol,
        signal=spec.side if listed else "HOLD",
        confidence=round(min(ratio, 0.9), 2),
        entry_price=round(snapshot.ltp, 2),
        stop_loss=round(stop, 2),
        target=round(target, 2),
        risk_reward_ratio=round(reward / risk, 2),
        holding_period=spec.holding_period,
        explanation=explanation,
        rules=rules,
    )


def screen(snapshots: list[StockSnapshot], horizon_key: str, limit: int = 8) -> list[TradeIdea]:
    """Return the best listed ideas (signal != HOLD) for one horizon, highest confidence first."""
    spec = next(h for h in HORIZONS if h.key == horizon_key)
    ideas = [i for s in snapshots if (i := evaluate(s, spec)) is not None]
    listed = [i for i in ideas if i.signal != "HOLD"]
    listed.sort(key=lambda i: (i.confidence, i.risk_reward_ratio or 0), reverse=True)
    return listed[:limit]
