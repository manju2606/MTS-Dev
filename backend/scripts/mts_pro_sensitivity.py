"""MTS PRO exit sensitivity. Entries stay fixed (each agent's own signals, filled at the next open);
only the stop and target distances change, over a grid. The best setting is chosen on the selection
period only, then reported out of sample. Costs are included. Research only."""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from statistics import mean
from typing import Any

from app.domain.services.mts_pro import backtest as BT
from app.domain.services.mts_pro.strategies import AGENTS
from app.mts_pro import backtest_data as D
from app.mts_pro import market

STOPS = [0.5, 1.0, 1.5, 2.0]
TARGETS = [1.0, 1.5, 2.0, 3.0]
MIN_TRADES = 30


def collect(sessions: dict[str, Any]) -> dict[str, list[tuple[str, list, int, Any, int]]]:
    """Per agent: (day, bars, index, signal, fill_index) for the first signal per stock per day."""
    out: dict[str, list] = defaultdict(list)
    for agent, fn in AGENTS.items():
        for _sym, data in sessions.items():
            for _day, (bars, last_entry, first) in data.items():
                if last_entry < 0:
                    continue
                for t in range(max(first, 1), last_entry + 1):
                    if t + 1 >= len(bars):
                        break
                    sig = fn(bars[: t + 1])
                    if sig is None or sig.atr <= 0 or bars[t + 1].open <= 0:
                        continue
                    out[agent].append((day, sym, bars, t + 1, sig, bars[t + 1].open))
                    break
    return out


def evaluate(entries: list, stop_m: float, target_m: float) -> list[float]:
    rs = []
    for _day, _sym, bars, start, sig, fill in entries:
        _outcome, exit_price = BT._simulate(sig, fill, bars, start, stop_m, target_m)
        risk = stop_m * sig.atr
        sign = 1 if sig.side == "BUY" else -1
        gross = sign * (exit_price - fill) / risk
        rs.append(gross - BT.COST_PCT / 100 * fill / risk)
    return rs


def stats(rs: list[float]) -> dict[str, Any]:
    if not rs:
        return {"trades": 0}
    wins = [r for r in rs if r > 0]
    losses = [-r for r in rs if r <= 0]
    return {
        "trades": len(rs),
        "win_rate_pct": round(len(wins) / len(rs) * 100, 1),
        "net_expectancy_r": round(mean(rs), 3),
        "profit_factor": round(sum(wins) / sum(losses), 2) if losses else None,
    }


def main() -> None:
    sessions = {}
    for i, sym in enumerate(market.UNIVERSE):
        try:
            data = D.load_days(sym)
        except Exception as exc:
            print(f"skip {sym}: {exc}", file=sys.stderr)
            continue
        if data:
            sessions[sym] = data
        if i < len(market.UNIVERSE) - 1:
            time.sleep(3.0)
    days = sorted({d for data in sessions.values() for d in data})
    split = int(len(days) * 2 / 3)
    selection = set(days[:split])
    entries = collect(sessions)
    report: dict[str, Any] = {
        "symbols": len(sessions),
        "days": len(days),
        "selection_until": days[split - 1] if split else None,
        "cost_pct_round_trip": BT.COST_PCT,
        "agents": {},
    }
    for agent, ents in entries.items():
        sel = [e for e in ents if e[0] in selection]
        oos = [e for e in ents if e[0] not in selection]
        grid = []
        for s_m in STOPS:
            for t_m in TARGETS:
                grid.append(
                    {
                        "stop_atr": s_m,
                        "target_atr": t_m,
                        "selection": stats(evaluate(sel, s_m, t_m)),
                        "out_of_sample": stats(evaluate(oos, s_m, t_m)),
                    }
                )
        eligible = [g for g in grid if g["selection"]["trades"] >= MIN_TRADES]
        best = max(eligible, key=lambda g: g["selection"]["net_expectancy_r"]) if eligible else None
        baseline = next(g for g in grid if g["stop_atr"] == 1.0 and g["target_atr"] == 2.0)
        report["agents"][agent] = {"baseline": baseline, "best_on_selection": best, "grid": grid}
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
