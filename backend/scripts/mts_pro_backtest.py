"""Replay the six MTS PRO agents on the same five-minute history, chronological split, JSON output.

Run from the backend folder with PYTHONPATH set to it. Reads Yahoo five-minute bars (about 60 days).
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict

import intraday_backtest as IB  # noqa: E402  (same data loader and symbol list as the intraday replay)

from app.domain.services.mts_pro import backtest as BT
from app.domain.services.mts_pro.strategies import AGENTS


def main() -> None:
    sessions = {}
    for i, sym in enumerate(IB.DEFAULT):
        try:
            data = IB.sessions_for(sym)
        except Exception as exc:
            print(f"skip {sym}: {exc}", file=sys.stderr)
            continue
        if data:
            sessions[sym] = data
        if i < len(IB.DEFAULT) - 1:
            time.sleep(IB.PAUSE_SECONDS)
    days = sorted({d for data in sessions.values() for d in data})
    split = int(len(days) * 2 / 3)
    selection, test = set(days[:split]), set(days[split:])

    trades: dict[str, list] = defaultdict(list)
    for agent in AGENTS:
        for sym, data in sessions.items():
            for day, (bars, last_entry, _open_start, first_index, _mins) in data.items():
                if last_entry < 0:
                    continue
                t = BT.replay_day(agent, sym, day, bars, first_index, last_entry)
                if t is not None:
                    trades[agent].append(t)

    report = {
        "symbols": len(sessions),
        "days": len(days),
        "selection_period": [days[0], days[split - 1]] if split else [],
        "out_of_sample_period": [days[split], days[-1]] if days else [],
        "cost_pct_round_trip": BT.COST_PCT,
        "agents": {},
    }
    for agent, ts in trades.items():
        report["agents"][agent] = {
            "selection": BT.summarise([t for t in ts if t.day in selection]),
            "out_of_sample": BT.summarise([t for t in ts if t.day in test]),
        }
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
