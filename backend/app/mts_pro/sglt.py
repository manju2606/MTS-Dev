"""MTS – Stage-Gated Level Trading (SGLT): rule set, scan and daily backtest. Paper only.

Every default below is an assumption chosen by the builder, not a validated setting. They are
exposed in the API and on the page so they can be reviewed and changed.

Rules (daily bars):
- Reference price: the previous day's close.
- Level 1 = reference x 0.95 (-5%). Level 2 = reference x 0.90 (-10%).
- Trigger: a fresh touch of Level 1 (today's low reaches it, yesterday's close was above it).
- Gates (information only, not a filter): G1 stock close above its 200-day average; G2 RSI(14)
  at or below 40; G3 Nifty close above its 50-day average. Out-of-sample, filtering on them did
  not beat taking every touch, so the rule set takes every touch.
- Entry fills at Level 1. Stop = Level 2. Half is sold at the reference price; the rest at
  reference x 1.05, or at the close after 10 trading days.
- If the stop and a target are both inside one day, the stop is assumed to hit first.
- Costs: 0.20% round trip, as in the other MTS PRO backtests.
"""

from __future__ import annotations

from typing import Any

L1_PCT = 0.05
L2_PCT = 0.10
RSI_MAX = 40.0
MIN_SCORE = 0  # no gate: every fresh Level 1 touch is taken. Gates are shown as information only.
TIME_STOP_DAYS = 10
FINAL_TARGET_PCT = 0.05
COST_PCT = 0.20
SMA_STOCK = 200
SMA_INDEX = 50


def levels(reference: float) -> tuple[float, float]:
    return reference * (1 - L1_PCT), reference * (1 - L2_PCT)


def sma(values: list[float], n: int) -> float | None:
    if len(values) < n:
        return None
    return sum(values[-n:]) / n


def rsi(closes: list[float], n: int = 14) -> float | None:
    """Wilder's RSI on the closes given (the last value is the most recent)."""
    if len(closes) < n + 1:
        return None
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    avg_gain, avg_loss = gains / n, losses / n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (n - 1) + max(d, 0.0)) / n
        avg_loss = (avg_loss * (n - 1) + max(-d, 0.0)) / n
    if avg_loss == 0:
        return 100.0
    return 100 - 100 / (1 + avg_gain / avg_loss)


def index_trend_ok(index_closes: dict[str, float]) -> dict[str, bool]:
    """For each date: was the index close that day above its 50-day average (including that day)?"""
    dates = sorted(index_closes)
    closes = [index_closes[d] for d in dates]
    out: dict[str, bool] = {}
    for i, d in enumerate(dates):
        avg = sma(closes[: i + 1], SMA_INDEX)
        out[d] = bool(avg is not None and closes[i] > avg)
    return out


def gates_on(closes_before: list[float], index_ok: bool) -> dict[str, Any]:
    """Gate results using only closes before the trigger day."""
    avg200 = sma(closes_before, SMA_STOCK)
    g1 = bool(avg200 is not None and closes_before and closes_before[-1] > avg200)
    r = rsi(closes_before, 14)
    g2 = bool(r is not None and r <= RSI_MAX)
    g3 = bool(index_ok)
    passed = [g1, g2, g3]
    return {
        "g1_above_200d": g1,
        "g2_rsi_low": g2,
        "g3_index_above_50d": g3,
        "rsi14": None if r is None else round(r, 2),
        "score": round(100 * sum(passed) / 3),
    }


def simulate(rows: list[list[Any]], index_ok: dict[str, bool]) -> list[dict[str, Any]]:
    """Walk one stock's daily rows: [date, open, high, low, close, volume] in date order.

    A position closed on a bar cannot open a new one on that same bar.
    """
    trades: list[dict[str, Any]] = []
    closes: list[float] = []
    pos: dict[str, Any] | None = None
    for i, row in enumerate(rows):
        d = str(row[0])
        high, low, close = float(row[2]), float(row[3]), float(row[4])
        closed_this_bar = False
        if pos is not None:
            pos["days"] += 1
            if low <= pos["stop"]:
                _close(trades, pos, pos["stop"], d, "STOP")
                pos = None
            else:
                if not pos["partial"] and high >= pos["reference"]:
                    pos["partial"] = True
                    pos["partial_price"] = pos["reference"]
                if pos["partial"] and high >= pos["final_target"]:
                    _close(trades, pos, pos["final_target"], d, "TARGET")
                    pos = None
                elif pos["days"] >= TIME_STOP_DAYS:
                    _close(trades, pos, close, d, "TIME")
                    pos = None
            closed_this_bar = pos is None
        if pos is None and i > 0 and not closed_this_bar:
            prev_close = closes[-1]
            l1, l2 = levels(prev_close)
            if prev_close > l1 and low <= l1:
                g = gates_on(closes, index_ok.get(str(rows[i - 1][0]), False))
                if g["score"] >= MIN_SCORE:
                    pos = {
                        "entry_date": d,
                        "entry": l1,
                        "stop": l2,
                        "reference": prev_close,
                        "final_target": prev_close * (1 + FINAL_TARGET_PCT),
                        "partial": False,
                        "partial_price": None,
                        "days": 0,
                        "score": g["score"],
                        "gates": g,
                    }
        closes.append(close)
    if pos is not None and rows:
        _close(trades, pos, float(rows[-1][4]), str(rows[-1][0]), "OPEN_AT_END")
    return trades


def _close(
    trades: list[dict[str, Any]], pos: dict[str, Any], exit_price: float, d: str, reason: str
) -> None:
    """Return on the entry in percent: half at the reference when partial, the rest at exit."""
    entry = pos["entry"]
    if pos["partial"]:
        ret = 0.5 * (pos["partial_price"] / entry - 1) + 0.5 * (exit_price / entry - 1)
    else:
        ret = exit_price / entry - 1
    ret_pct = round(ret * 100 - COST_PCT, 3)
    trades.append(
        {
            "entry_date": pos["entry_date"],
            "exit_date": d,
            "entry": round(entry, 2),
            "exit": round(exit_price, 2),
            "reason": reason,
            "partial_taken": pos["partial"],
            "days_held": pos["days"],
            "score": pos["score"],
            "return_pct": ret_pct,
            "symbol": pos.get("symbol"),
        }
    )


def summarise(trades: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(trades)
    if not n:
        return {
            "trades": 0,
            "win_rate_pct": None,
            "avg_return_pct": None,
            "total_return_pct": 0.0,
            "profit_factor": None,
        }
    rets = [t["return_pct"] for t in trades]
    wins = [r for r in rets if r > 0]
    losses = [-r for r in rets if r < 0]
    return {
        "trades": n,
        "win_rate_pct": round(len(wins) / n * 100, 1),
        "avg_return_pct": round(sum(rets) / n, 2),
        "total_return_pct": round(sum(rets), 2),
        "profit_factor": round(sum(wins) / sum(losses), 2) if losses else None,
    }


def scan_one(symbol: str, rows: list[list[Any]], index_ok_today: bool) -> dict[str, Any] | None:
    """Levels for the next session (from the latest close), and whether today's bar touched Level 1
    measured from the close before it. Gates for the next session use every close so far."""
    if len(rows) < 3:
        return None
    closes = [float(r[4]) for r in rows]
    last = rows[-1]
    reference = closes[-1]
    l1, l2 = levels(reference)
    prev_l1, _ = levels(closes[-2])
    touched_today = float(last[3]) <= prev_l1
    g = gates_on(closes, index_ok_today)
    dist_pct = (reference - l1) / reference * 100
    if touched_today:
        trigger = "TOUCHED_TODAY"
    elif dist_pct <= 2.0:
        trigger = "NEAR"
    else:
        trigger = "FAR"
    return {
        "symbol": symbol,
        "as_of": str(last[0]),
        "reference": round(reference, 2),
        "level1": round(l1, 2),
        "level2": round(l2, 2),
        "distance_to_level1_pct": round(dist_pct, 2),
        "trigger": trigger,
        "entry_gate": "PASS" if g["score"] >= MIN_SCORE else "BLOCKED",
        "score": g["score"],
        "gates": g,
    }
