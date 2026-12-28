"""MTS PRO daily replay for BTST and swing: fixed rules, fills at the next open, costs included, one
position per stock at a time. Pure: takes the bars and index closes it is given."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.domain.services.mts_pro import backtest as BT
from app.domain.services.mts_pro import daily_strategies as DS
from app.domain.services.mts_pro.portfolio import AgentLimits

RISK_INR = AgentLimits().risk_per_trade
MIN_HISTORY = 1000


def _find(
    bars: list[DS.DailyBar], t: int, idx_close: list[float]
) -> tuple[str, DS.DailySignal] | None:
    sig = DS.btst(bars[: t + 1])
    if sig is not None:
        return "BTST", sig
    sig = DS.swing(bars[: t + 1], idx_close[: t + 1])
    if sig is not None:
        return "SWING", sig
    return None


def _exit(
    bars: list[DS.DailyBar], t: int, fill: float, risk: float, target_d: float, hold: int
) -> tuple[str, float, int]:
    stop, target = fill - risk, fill + target_d
    last = min(t + hold, len(bars) - 1)
    for j in range(t + 1, last + 1):
        b = bars[j]
        if b.low <= stop:
            return "STOP", min(b.open, stop), j
        if b.high >= target:
            return "TARGET", max(b.open, target), j
    return "TIME", bars[last].close, last


def replay(series: dict[str, list[list[Any]]], index: dict[str, float]) -> dict[str, Any]:
    """series: symbol -> rows of [date, open, high, low, close, volume], oldest first.
    index: date -> index close. Returns per-agent summaries, every trade, and the split date."""
    stocks = {k: v for k, v in series.items() if len(v) >= MIN_HISTORY}
    dates = sorted(index)
    split_day = dates[int(len(dates) * 2 / 3)] if dates else ""
    trades: dict[str, list[BT.AgentTrade]] = defaultdict(list)
    rows_out: list[dict[str, Any]] = []
    for sym, rows in stocks.items():
        bars = [DS.DailyBar(r[1], r[2], r[3], r[4], r[5]) for r in rows]
        day_of = [r[0] for r in rows]
        idx_close = [index.get(d, float("nan")) for d in day_of]
        busy_until = -1
        for t in range(len(bars) - 1):
            if t <= busy_until:
                continue
            found = _find(bars, t, idx_close)
            if found is None:
                continue
            agent, sig = found
            fill = bars[t + 1].open
            risk = sig.stop_distance
            if fill <= 0 or risk <= 0:
                continue
            hold = 1 if agent == "BTST" else DS.SWING_HOLD
            outcome, exit_price, exit_i = _exit(bars, t, fill, risk, sig.target_distance, hold)
            gross = (exit_price - fill) / risk
            cost = BT.COST_PCT / 100 * fill / risk
            t_obj = BT.AgentTrade(
                agent,
                sym,
                day_of[t],
                "BUY",
                fill,
                exit_price,
                outcome,
                round(gross, 4),
                round(gross - cost, 4),
            )
            trades[agent].append(t_obj)
            rows_out.append(
                {
                    "agent": agent,
                    "symbol": sym,
                    "day": day_of[t],
                    "exit_day": day_of[exit_i],
                    "fill": round(fill, 2),
                    "exit": round(exit_price, 2),
                    "outcome": outcome,
                    "r_net": t_obj.r_net,
                    "pnl_inr": round(t_obj.r_net * RISK_INR, 2),
                }
            )
            busy_until = exit_i
    summary: dict[str, Any] = {}
    for agent, ts in trades.items():
        overall = BT.summarise(ts)
        overall["pnl_inr"] = round(sum(t.r_net for t in ts) * RISK_INR, 2)
        ordered = sorted(ts, key=lambda t: t.day)
        overall["max_drawdown_inr"] = _max_dd([t.r_net * RISK_INR for t in ordered])
        overall["selection"] = BT.summarise([t for t in ts if t.day < split_day])
        overall["out_of_sample"] = BT.summarise([t for t in ts if t.day >= split_day])
        summary[agent] = overall
    rows_out.sort(key=lambda r: (r["day"], r["symbol"]))
    return {
        "summary": summary,
        "trades": rows_out,
        "split_day": split_day,
        "stocks": len(stocks),
        "days": len(dates),
    }


def _max_dd(pnls: list[float]) -> float:
    eq = peak = dd = 0.0
    for p in pnls:
        eq += p
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return round(dd, 2)
