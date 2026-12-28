"""MTS PRO portfolio replay on five-minute bars (last 60 days): each agent under its own limits,
with capital used and every blocked signal counted. Prints JSON. Research only."""

from __future__ import annotations

import json
import sys
import time
from typing import Any

from app.domain.services.mts_pro import portfolio_replay as PR
from app.domain.services.mts_pro.strategies import AGENTS
from app.mts_pro import backtest_data as D
from app.mts_pro import market


def main() -> None:
    sessions: PR.Sessions = {}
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
    out: dict[str, Any] = {
        "symbols": len(sessions),
        "days": len(days),
        "first_day": days[0] if days else None,
        "last_day": days[-1] if days else None,
        "rules": PR.rules(),
        "agents": {},
    }
    for agent in AGENTS:
        res = PR.simulate_agent(agent, sessions)
        out["agents"][agent] = {"summary": PR.summary(res), "trades": res.trades}
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
