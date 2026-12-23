"""MTS PRO BTST and swing backtest on five years of daily bars. Research only.

Reads the daily history saved by the research fetch (long_history.json), runs the fixed rules and
prints per-agent results with costs. Chronological split: first two-thirds selection, last third
out of sample. Each stock holds at most one position at a time."""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

from app.domain.services.mts_pro import backtest as BT
from app.domain.services.mts_pro import daily_strategies as DS

HISTORY = Path(sys.argv[1])
MIN_HISTORY = 1000  # stocks with a full five-year history only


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


def main() -> None:
    raw = json.loads(HISTORY.read_text(encoding="utf-8"))["series"]
    index = {r[0]: r[4] for r in raw["^NSEI"]}
    stocks = {
        k.removesuffix(".NS"): v for k, v in raw.items() if k != "^NSEI" and len(v) >= MIN_HISTORY
    }
    dates = sorted(set(index))
    split_day = dates[int(len(dates) * 2 / 3)]
    trades: dict[str, list[BT.AgentTrade]] = defaultdict(list)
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
            trades[agent].append(
                BT.AgentTrade(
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
            )
            busy_until = exit_i
    out: dict[str, object] = {
        "stocks": len(stocks),
        "days": len(dates),
        "split_day": split_day,
        "cost_pct": BT.COST_PCT,
        "agents": {},
    }
    agents_out: dict[str, object] = {}
    for agent, ts in trades.items():
        sel = [t for t in ts if t.day < split_day]
        oos = [t for t in ts if t.day >= split_day]
        agents_out[agent] = {
            "selection": BT.summarise(sel),
            "out_of_sample": BT.summarise(oos),
            "trades": [t.__dict__ for t in ts],
        }
    out["agents"] = agents_out
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
