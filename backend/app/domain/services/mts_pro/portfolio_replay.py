"""MTS PRO portfolio-constrained replay. Pure Python.

Each agent runs on its own ₹1,00,000 portfolio, in time order, under the same limits as the live
portfolios: risk per trade, reserve, exposure, open-position count, one position per stock, no
averaging down, a maximum of new trades per day, and daily and weekly loss limits. A signal is
decided on a closed bar and filled at the next bar's open. Stops and targets are checked on every
bar from the fill bar onward; a trade still open at the day's last bar closes there. Costs are
charged on the traded value at exit.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from app.domain.services.mts_pro.indicators import Bar
from app.domain.services.mts_pro.portfolio import (
    AgentLimits,
    AgentState,
    entry_block_reasons,
    size_position,
)
from app.domain.services.mts_pro.strategies import AGENTS, AgentSignal

Sessions = dict[str, dict[str, tuple[list[Bar], int, int]]]


@dataclass
class _Pos:
    symbol: str
    side: str
    entry: float
    stop: float
    target: float
    qty: int


@dataclass
class Result:
    trades: list[dict[str, Any]] = field(default_factory=list)
    blocked: Counter[str] = field(default_factory=Counter)
    invested_samples: list[float] = field(default_factory=list)
    day_pnl: dict[str, float] = field(default_factory=dict)


def _levels(sig: AgentSignal, fill: float) -> tuple[float, float, float]:
    """Stop and target from the fill, keeping the signal's distances. Returns stop, target, risk."""
    d_stop = abs(sig.entry - sig.stop)
    d_target = abs(sig.target - sig.entry)
    if sig.side == "BUY":
        return fill - d_stop, fill + d_target, d_stop
    return fill + d_stop, fill - d_target, d_stop


def _check_exit(p: _Pos, bar: Bar) -> tuple[str, float] | None:
    if p.side == "BUY":
        if bar.low <= p.stop:
            return "STOP", min(bar.open, p.stop)
        if bar.high >= p.target:
            return "TARGET", max(bar.open, p.target)
    else:
        if bar.high >= p.stop:
            return "STOP", max(bar.open, p.stop)
        if bar.low <= p.target:
            return "TARGET", min(bar.open, p.target)
    return None


def _week(day: str) -> tuple[int, int]:
    y, m, d = (int(x) for x in day.split("-"))
    iso = date(y, m, d).isocalendar()
    return iso[0], iso[1]


def simulate_agent(agent: str, sessions: Sessions, limits: AgentLimits | None = None) -> Result:
    limits = limits or AgentLimits()
    fn = AGENTS[agent]
    res = Result()
    state = AgentState()
    open_pos: dict[str, _Pos] = {}
    days = sorted({d for data in sessions.values() for d in data})
    prev_week: tuple[int, int] | None = None
    for day in days:
        week = _week(day)
        if week != prev_week:
            state.realised_week = 0.0
            prev_week = week
        state.realised_today = 0.0
        state.trades_today = 0
        res.day_pnl.setdefault(day, 0.0)
        view = {s: d[day] for s, d in sessions.items() if day in d}
        if not view:
            continue
        length = max(len(bars) - first for bars, _, first in view.values())
        pending: dict[str, AgentSignal] = {}
        for k in range(length):
            # 1) fill last bar's pending signals at this bar's open, then check exits on this bar
            for sym, (bars, _last, first) in view.items():
                idx = first + k
                if idx >= len(bars):
                    continue
                bar = bars[idx]
                sig = pending.pop(sym, None)
                if sig is not None and sym not in open_pos:
                    fill = bar.open
                    stop, target, risk_dist = _levels(sig, fill)
                    qty, reason = size_position(limits, fill, stop, state)
                    if reason is not None or qty <= 0:
                        res.blocked[reason or "SIZE"] += 1
                    else:
                        open_pos[sym] = _Pos(sym, sig.side, fill, stop, target, qty)
                        state.open_positions += 1
                        state.open_symbols.add(sym)
                        state.invested += fill * qty
                        state.trades_today += 1
                p = open_pos.get(sym)
                if p is None:
                    continue
                hit = _check_exit(p, bar)
                if hit is None and (idx == len(bars) - 1 or k == length - 1):
                    hit = ("TIME", bar.close)
                if hit is None:
                    continue
                reason_exit, price = hit
                sign = 1 if p.side == "BUY" else -1
                gross = sign * (price - p.entry) * p.qty
                cost = limits.cost_pct / 100 * (p.entry + price) * p.qty / 2
                net = gross - cost
                state.realised_today += net
                state.realised_week += net
                state.realised_total += net
                state.invested -= p.entry * p.qty
                state.open_positions -= 1
                state.open_symbols.discard(sym)
                del open_pos[sym]
                res.day_pnl[day] += net
                res.trades.append(
                    {
                        "day": day,
                        "symbol": sym,
                        "side": p.side,
                        "fill": round(p.entry, 2),
                        "exit": round(price, 2),
                        "outcome": reason_exit,
                        "pnl_inr": round(net, 2),
                    }
                )
            # 2) decide new entries at this bar's close (only when the agent has a signal)
            for sym, (bars, last_entry, first) in view.items():
                idx = first + k
                if idx >= len(bars) or sym in open_pos or sym in pending:
                    continue
                if idx >= last_entry or k >= length - 1:
                    continue
                sig = fn(bars[: idx + 1])
                if sig is None:
                    continue
                reasons = entry_block_reasons(limits, state, sym)
                if reasons:
                    res.blocked[reasons[0]] += 1
                    continue
                pending[sym] = sig
            res.invested_samples.append(state.invested)
        pending.clear()
    return res


def summary(res: Result, limits: AgentLimits | None = None) -> dict[str, Any]:
    limits = limits or AgentLimits()
    pnls = [t["pnl_inr"] for t in res.trades]
    n = len(pnls)
    wins = [p for p in pnls if p > 0]
    losses = [-p for p in pnls if p <= 0]
    eq = peak = dd = 0.0
    for p in pnls:
        eq += p
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    samples = res.invested_samples or [0.0]
    avg = sum(samples) / len(samples)
    return {
        "trades": n,
        "win_rate_pct": round(len(wins) / n * 100, 1) if n else None,
        "pnl_inr": round(sum(pnls), 2),
        "return_pct": round(sum(pnls) / limits.capital * 100, 2),
        "profit_factor": round(sum(wins) / sum(losses), 2) if losses else None,
        "max_drawdown_inr": round(dd, 2),
        "capital_used": {
            "portfolio_inr": limits.capital,
            "reserve_inr": limits.reserve,
            "max_exposure_inr": limits.max_exposure,
            "peak_invested_inr": round(max(samples), 2),
            "peak_used_pct": round(max(samples) / limits.capital * 100, 1),
            "average_invested_inr": round(avg, 2),
            "average_used_pct": round(avg / limits.capital * 100, 1),
        },
        "blocked_signals": dict(res.blocked.most_common()),
        "trading_days_with_pnl": sum(1 for v in res.day_pnl.values() if v != 0),
    }


def rules(limits: AgentLimits | None = None) -> list[str]:
    limits = limits or AgentLimits()
    return [
        f"Virtual capital ₹{limits.capital:,.0f} per agent.",
        f"Risk per trade ₹{limits.risk_per_trade:,.0f}: quantity = risk ÷ stop distance.",
        f"Reserve ₹{limits.reserve:,.0f} is never invested. Exposure capped at "
        f"₹{limits.max_exposure:,.0f}.",
        f"At most {limits.max_positions} open positions; one per stock; no averaging down.",
        f"At most {limits.max_new_trades_per_day} new trades per day.",
        f"Daily loss limit ₹{limits.max_daily_loss:,.0f}. Weekly loss limit "
        f"₹{limits.max_weekly_loss:,.0f}.",
        "No new entries after 15:10; open trades close on stop, target, or at 15:15.",
        f"Costs {limits.cost_pct}% round trip on traded value (approximate).",
        "Signal on a closed bar, filled at the next bar's open. No look-ahead.",
    ]
