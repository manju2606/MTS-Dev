"""Configuration for the agentic paper-trading engine.

Pure Python, no framework imports. Every value here is simulated-trading policy. Nothing in
this package can place a real order: the execution engine has no broker dependency at all.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

D = Decimal


@dataclass(frozen=True)
class RiskLimits:
    starting_capital: Decimal = D("100000")
    max_risk_per_trade_pct: Decimal = D("0.5")  # of starting capital
    max_open_positions: int = 5
    max_daily_loss: Decimal = D("2000")
    max_weekly_loss: Decimal = D("4000")
    max_exposure: Decimal = D("90000")
    max_positions_per_sector: int = 2
    max_consecutive_losses: int = 3
    max_drawdown_pct: Decimal = D("10")  # halt new entries beyond this drawdown from peak
    max_quote_age_seconds: int = 120

    @property
    def max_planned_risk(self) -> Decimal:
        """Maximum rupee risk on a single trade: 0.5% of starting capital = ₹500 by default."""
        return (self.starting_capital * self.max_risk_per_trade_pct / D("100")).quantize(D("0.01"))


@dataclass(frozen=True)
class FeeSchedule:
    """Approximate Indian equity charges. VERIFY against the broker's current charges page.

    Brokerage is zero for delivery (CNC) and capped at ₹20 per order for intraday (MIS).
    STT is charged on sell-side for intraday and on both sides for delivery.
    GST applies to brokerage, exchange transaction charges and SEBI turnover fees.
    """

    intraday_brokerage_pct: Decimal = D("0.0003")
    intraday_brokerage_cap: Decimal = D("20")
    stt_intraday_sell_pct: Decimal = D("0.00025")
    stt_delivery_pct: Decimal = D("0.001")
    exchange_txn_pct: Decimal = D("0.0000297")  # NSE equity
    sebi_fee_pct: Decimal = D("0.000001")  # ₹10 per crore
    stamp_intraday_buy_pct: Decimal = D("0.00003")
    stamp_delivery_buy_pct: Decimal = D("0.00015")
    gst_pct: Decimal = D("0.18")


@dataclass(frozen=True)
class ExecutionAssumptions:
    slippage_bps: Decimal = D("5")  # adverse slippage per fill, in basis points
    max_participation_pct: Decimal = D("5")  # max share of a bar's volume we may fill
    btst_gap_tolerance_pct: Decimal = D(
        "1.5"
    )  # BTST entry skipped if the open gaps further than this
    # NSE MCP gives no bid or ask, so paper quotes are simulated: last price +/- this half-spread.
    simulated_half_spread_pct: Decimal = D("0.05")


@dataclass(frozen=True)
class AgentConfig:
    limits: RiskLimits = field(default_factory=RiskLimits)
    fees: FeeSchedule = field(default_factory=FeeSchedule)
    execution: ExecutionAssumptions = field(default_factory=ExecutionAssumptions)
    scan_min_ai_score: int = 75
    btst_min_ai_score: int = 80
    btst_min_probability_up: Decimal = D("0.65")
    min_risk_reward: Decimal = D("2")
    target1_fraction: Decimal = D("0.5")  # share of position closed at target 1
    paper_mode_only: bool = True  # hard requirement; see execution.assert_paper_mode
