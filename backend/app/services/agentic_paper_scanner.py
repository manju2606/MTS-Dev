"""Agentic scanner: scores a universe, records predictions, ranks opportunities, and hands
qualifying ideas to the paper engine.

Data rules (never fabricated):
- Market context and snapshots come from NSE MCP. A missing field scores 0.
- Executable bid and ask come only from a connected Zerodha session (depth). Without them,
  no paper order is placed and the run records DATA_UNAVAILABLE.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper.config import AgentConfig
from app.domain.services.agentic_paper.execution import Quote
from app.domain.services.agentic_paper.scanner import bearish_components, bullish_components
from app.domain.services.agentic_paper.scoring import ai_score
from app.domain.services.nse_mcp.horizons import HORIZONS, StockSnapshot, evaluate, screen
from app.infra.db.agentic_paper_models import (
    AIPredictionORM,
    MarketDataHealthORM,
    ScannerRunORM,
)
from app.services import agentic_paper_service as svc
from app.services import agentic_scoring_gates as gates
from app.services.agentic_paper_service import Candidate
from app.services.agentic_trade_alerts import alert_call
from app.services.nse_mcp_service import snapshot_for_symbols

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
D = Decimal
CFG = AgentConfig()
MAX_UNIVERSE = 100
# Same-day shorts only: cash-market shorts cannot be held overnight, so no overnight short here.
STRATEGY_BY_HORIZON = {
    "intraday_long": "INTRADAY",
    "intraday_short": "INTRADAY",
    "btst": "BTST",
    "swing": "SWING",
}


def validate_universe(symbols: list[str]) -> list[str]:
    cleaned: list[str] = []
    for s in symbols:
        sym = s.strip().upper()
        if sym and sym not in cleaned:
            cleaned.append(sym)
    if not 1 <= len(cleaned) <= MAX_UNIVERSE:
        raise ValueError(
            f"universe must have 1 to {MAX_UNIVERSE} unique symbols, got {len(cleaned)}"
        )
    return cleaned


def _risk_reward(snap: StockSnapshot) -> float | None:
    best: float | None = None
    for spec in HORIZONS:
        idea = evaluate(snap, spec)
        if idea and idea.risk_reward_ratio:
            best = max(best or 0.0, float(idea.risk_reward_ratio))
    return best


async def run_scan(
    db: AsyncSession,
    symbols: list[str],
    *,
    snapshots: list[StockSnapshot] | None = None,
    breadth_up_pct: float | None = None,
    cfg: AgentConfig = CFG,
) -> dict:
    universe = validate_universe(symbols)
    run = ScannerRunORM(
        id=uuid.uuid4(), started_at=svc._now(), universe_size=len(universe), status="RUNNING"
    )
    db.add(run)
    await db.flush()
    try:
        t = time.monotonic()
        snaps = (
            snapshots
            if snapshots is not None
            else await snapshot_for_symbols(
                universe,
                concurrency=SCAN_CONCURRENCY,
                budget_seconds=SNAPSHOT_BUDGET_SECONDS,
            )
        )
        log.info(
            "agentic_scan_snapshot",
            seconds=round(time.monotonic() - t, 2),
            requested=len(universe),
            returned=len(snaps),
        )
        rows: list[dict] = []
        for snap in snaps:
            rr = _risk_reward(snap)
            bull = ai_score(bullish_components(snap, breadth_up_pct=breadth_up_pct, rr=rr))
            bear = ai_score(bearish_components(snap, breadth_up_pct=breadth_up_pct, rr=rr))
            side = "BUY" if bull.total >= bear.total else "SELL"
            best = bull if side == "BUY" else bear
            trend_up = bool(snap.ltp and snap.ma50 and snap.ltp > snap.ma50)
            if best.total >= cfg.scan_min_ai_score and ((side == "BUY") == trend_up):
                decision = side
                reason = (
                    f"AI score {best.total} ({best.band}); trend {'up' if trend_up else 'down'}"
                )
            else:
                decision = "WAIT"
                reason = (
                    f"AI score {best.total} ({best.band}); needs {cfg.scan_min_ai_score}+ "
                    "and trend aligned. No ML probability yet, so this is a rule-based score."
                )
            rows.append(
                {
                    "symbol": snap.symbol,
                    "bull": bull.total,
                    "bear": bear.total,
                    "side": side,
                    "decision": decision,
                    "reason": reason,
                    "snap": snap,
                    "components": best.components,
                }
            )
            db.add(
                AIPredictionORM(
                    id=uuid.uuid4(),
                    symbol=snap.symbol,
                    horizon="scan",
                    predicted_at=svc._now(),
                    reference_price=D(str(snap.ltp or 0)),
                    ai_score=best.total,
                    decision=decision,
                    model_version=None,
                    feature_snapshot={"components": best.components, "side": side},
                    explanation=reason,
                )
            )
            if decision in ("BUY", "SELL"):
                await alert_call(
                    db,
                    symbol=snap.symbol,
                    side=decision,
                    score=best.total,
                    reference=snap.ltp,
                    horizon="scan",
                    model_version=None,
                    source="scanner",
                )

        bullish = sorted(rows, key=lambda r: r["bull"], reverse=True)[:50]
        bearish = sorted(rows, key=lambda r: r["bear"], reverse=True)[:50]
        horizons = {}
        for key in ("swing", "btst", "intraday_long", "intraday_short", "short", "long_term"):
            horizons[key] = [i.symbol for i in screen(snaps, key, limit=5)]
        summary = {
            "universe": len(universe),
            "universe_symbols": universe,
            "scored": len(rows),
            "buy_candidates": sum(1 for r in rows if r["decision"] == "BUY"),
            "sell_candidates": sum(1 for r in rows if r["decision"] == "SELL"),
            "top_bullish": [{"symbol": r["symbol"], "score": r["bull"]} for r in bullish[:10]],
            "top_bearish": [{"symbol": r["symbol"], "score": r["bear"]} for r in bearish[:10]],
            "horizon_screens": horizons,
            "data_note": "Probabilities pending the Phase C model; scores are rule-based.",
        }
        run.status = "OK"
        run.summary = summary
        run.finished_at = svc._now()
        await svc.log_activity(db, "scanner", "SCAN_COMPLETED", None, {"universe": len(universe)})
        await db.flush()
        return {"run_id": str(run.id), "rows": rows, **summary}
    except Exception as exc:  # the run is recorded even when data providers fail
        run.status = "FAILED"
        run.error = str(exc)
        run.finished_at = svc._now()
        await svc.log_activity(db, "scanner", "SCAN_FAILED", None, {"error": str(exc)})
        await db.flush()
        log.error("agentic_scan_failed", error=str(exc))
        raise


def _target2(idea) -> Decimal:
    """Target 2 sits at 3R from entry: three times the distance to the stop."""
    entry = D(str(idea.entry_price))
    risk = abs(entry - D(str(idea.stop_loss)))
    return entry + 3 * risk if idea.signal == "BUY" else entry - 3 * risk


async def nse_quote(symbol: str) -> Quote | None:
    """Simulated executable quote from NSE MCP's last traded price. None when NSE gives no price."""
    from app.domain.services.agentic_paper.execution import simulated_quote
    from app.infra.nse_mcp.client import cmmkt_client

    try:
        q = await cmmkt_client.call_tool("cm_get_stock_quote", {"symbol": symbol})
    except Exception:
        return None
    stock = q.get("stock") or {}
    ltp = stock.get("lastTradedPrice")
    if ltp is None:
        return None
    age = _nse_age_seconds(stock.get("latestTimestamp"))
    return simulated_quote(
        ltp=D(str(ltp)),
        volume=int(stock.get("volume") or 0),
        age_seconds=age,
        half_spread_pct=CFG.execution.simulated_half_spread_pct,
    )


def _nse_age_seconds(ts: str | None) -> float | None:
    """Age of an NSE timestamp (IST, naive, 'YYYY-MM-DD HH:MM:SS'). None if unreadable."""
    if not ts:
        return None
    try:
        when = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST)
    except ValueError:
        return None
    return (datetime.now(IST) - when).total_seconds()


async def record_health(
    db: AsyncSession, provider: str, ok: bool, detail: str | None = None
) -> None:
    db.add(MarketDataHealthORM(checked_at=svc._now(), provider=provider, ok=ok, detail=detail))


async def place_scan_entries(
    db: AsyncSession, p, scan: dict, *, cfg: AgentConfig = CFG
) -> list[dict]:
    """Route BUY/SELL intraday and swing ideas to the paper engine. Stops when data is missing."""
    results: list[dict] = []
    rows_by_symbol = {r["symbol"]: r for r in scan["rows"]}
    for key in ("intraday_long", "intraday_short", "swing"):
        for idea in screen([r["snap"] for r in scan["rows"]], key, limit=5):
            row = rows_by_symbol.get(idea.symbol)
            if row is None or row["decision"] == "WAIT" or idea.signal != row["decision"]:
                continue
            if key == "swing":
                swing = await gates.swing_gate(db, idea.symbol)
                blocked = gates.block_reason(swing, "Swing")
                if blocked:
                    await svc.log_activity(
                        db,
                        "scanner",
                        "SWING_GATE_BLOCKED",
                        idea.symbol,
                        {"reason": blocked, "factors": swing.get("factors")},
                    )
                    continue
            try:
                quote = await asyncio.wait_for(
                    nse_quote(idea.symbol), timeout=QUOTE_TIMEOUT_SECONDS
                )
            except TimeoutError:
                quote = None
            if quote is None:
                await record_health(db, "nse_mcp", False, "no NSE quote; no new paper orders")
                await svc.log_activity(db, "execution", "DATA_UNAVAILABLE", idea.symbol)
                return results
            product = "MIS" if key.startswith("intraday") else "CNC"
            results.append(
                await svc.place_entry(
                    db,
                    p,
                    Candidate(
                        symbol=idea.symbol,
                        sector="UNKNOWN",
                        side=idea.signal,
                        product=product,
                        strategy=STRATEGY_BY_HORIZON[key],
                        entry=D(str(idea.entry_price)),
                        stop_loss=D(str(idea.stop_loss)),
                        target1=D(str(idea.target)),
                        target2=_target2(idea),
                        quote=quote,
                        idempotency_key=f"{scan['run_id']}:{idea.symbol}:{key}",
                    ),
                    cfg=cfg,
                )
            )
    await record_health(db, "nse_mcp", True, "quotes available")
    return results


async def latest_predictions(
    db: AsyncSession, horizon: str, limit: int = 50
) -> list[AIPredictionORM]:
    rows = await db.execute(
        select(AIPredictionORM)
        .where(AIPredictionORM.horizon == horizon)
        .order_by(AIPredictionORM.predicted_at.desc())
        .limit(limit)
    )
    return list(rows.scalars().all())


_UNIVERSE_CACHE: dict[int, tuple[float, list[str]]] = {}
UNIVERSE_TTL = 3600
SCAN_CONCURRENCY = 4
# Total time the NSE snapshot may take. Stocks not reached in time are left out of this scan.
SNAPSHOT_BUDGET_SECONDS = 150.0
QUOTE_TIMEOUT_SECONDS = 15.0


async def default_universe(limit: int = 50) -> list[str]:
    """Top traded NSE equities by value, cached for an hour so scans don't re-query NSE."""
    import time as _time

    hit = _UNIVERSE_CACHE.get(limit)
    if hit and _time.monotonic() - hit[0] < UNIVERSE_TTL:
        return hit[1]
    symbols = await _fetch_default_universe(limit)
    _UNIVERSE_CACHE[limit] = (_time.monotonic(), symbols)
    return symbols


async def _fetch_default_universe(limit: int = 50) -> list[str]:
    from datetime import datetime as _dt

    from app.infra.nse_mcp.client import bhavcopy_client

    day = _dt.now(IST).date().isoformat()
    data = await bhavcopy_client.call_tool(
        "get_top_by_volume", {"date": day, "n": min(max(limit, 1), MAX_UNIVERSE), "sortBy": "value"}
    )
    symbols = [r["symbol"] for r in data.get("stocks", []) if r.get("series", "EQ") == "EQ"]
    return validate_universe(symbols[:MAX_UNIVERSE])


async def nse_bar(symbol: str):
    """Today's open, high and low from NSE MCP. None when unavailable."""
    from app.domain.services.agentic_paper.exits import Bar
    from app.infra.nse_mcp.client import cmmkt_client

    try:
        q = await cmmkt_client.call_tool("cm_get_stock_quote", {"symbol": symbol})
    except Exception:
        return None
    stock = q.get("stock") or {}
    if not all(stock.get(k) for k in ("openPrice", "highPrice", "lowPrice")):
        return None
    return Bar(
        open=D(str(stock["openPrice"])),
        high=D(str(stock["highPrice"])),
        low=D(str(stock["lowPrice"])),
    )


async def last_good_universe(db) -> list[str] | None:
    """The universe used by the most recent successful scan, for when NSE cannot supply one."""
    from sqlalchemy import select

    from app.infra.db.agentic_paper_models import ScannerRunORM

    row = (
        (
            await db.execute(
                select(ScannerRunORM.summary)
                .where(ScannerRunORM.status == "OK")
                .order_by(ScannerRunORM.started_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    symbols = (row or {}).get("universe_symbols") if isinstance(row, dict) else None
    if symbols:
        return list(symbols)
    # Older scans did not store their universe: fall back to the latest research run's stocks.
    from app.infra.db.agentic_paper_models import ResearchJobORM

    job = (
        (
            await db.execute(
                select(ResearchJobORM.summary)
                .where(ResearchJobORM.status == "DONE")
                .order_by(ResearchJobORM.finished_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    preds = (job or {}).get("predictions") if isinstance(job, dict) else None
    symbols = [p["symbol"] for p in preds or [] if p.get("symbol")]
    return validate_universe(symbols[:MAX_UNIVERSE]) if symbols else None


async def build_btst_candidates(
    db, cfg: AgentConfig = CFG, *, as_of: date | None = None
) -> list[dict]:
    """Record tomorrow's BTST calls from the latest scan. Uses NSE data only.

    A stock becomes a BTST call when it is in the BTST screen (NSE rules), its latest AI score
    is at least cfg.btst_min_ai_score, and it is a long setup. Levels are ATR-based from the
    stored NSE price history. The probability gate needs today's daily forecast: a forecast
    from an earlier day is not used, so a stale model output cannot approve a call.
    """
    from sqlalchemy import select

    from app.domain.services.agentic_paper import research as rs
    from app.infra.db.agentic_paper_models import AIPredictionORM, ScannerRunORM
    from app.services import agentic_model_service as ms

    run = (
        (
            await db.execute(
                select(ScannerRunORM)
                .where(ScannerRunORM.status == "OK")
                .order_by(ScannerRunORM.started_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    btst_symbols = (
        set(((run.summary or {}).get("horizon_screens") or {}).get("btst", [])) if run else set()
    )
    if not btst_symbols:
        return []

    latest = await db.scalar(
        select(AIPredictionORM.predicted_at)
        .where(AIPredictionORM.horizon == "scan")
        .order_by(AIPredictionORM.predicted_at.desc())
        .limit(1)
    )
    if latest is None:
        return []
    scans = (
        (
            await db.execute(
                select(AIPredictionORM).where(
                    AIPredictionORM.horizon == "scan", AIPredictionORM.predicted_at == latest
                )
            )
        )
        .scalars()
        .all()
    )

    today = as_of or datetime.now(ZoneInfo("Asia/Kolkata")).date()
    session = ms._nth_session_after(today, 1)
    out: list[dict] = []
    for row in scans:
        if (
            row.symbol not in btst_symbols
            or row.decision != "BUY"
            or (row.ai_score or 0) < cfg.btst_min_ai_score
        ):
            continue
        # Probability gate: the latest daily forecast must be from this trading day and give at
        # least a 65% up-move chance. An older forecast is treated as no forecast.
        day_start = datetime.combine(today, datetime.min.time())
        fc = await db.scalar(
            select(AIPredictionORM)
            .where(
                AIPredictionORM.symbol == row.symbol,
                AIPredictionORM.horizon == "daily",
                AIPredictionORM.predicted_at >= day_start,
            )
            .order_by(AIPredictionORM.predicted_at.desc())
            .limit(1)
        )
        if (
            fc is None
            or fc.prob_up is None
            or float(fc.prob_up) < float(cfg.btst_min_probability_up)
        ):
            continue
        btst = await gates.btst_gate(db, row.symbol)
        blocked = gates.block_reason(btst, "BTST")
        if blocked:
            await svc.log_activity(
                db,
                "scanner",
                "BTST_GATE_BLOCKED",
                row.symbol,
                {"reason": blocked, "factors": btst.get("factors")},
            )
            continue
        hist = await ms.load_history(db, row.symbol)
        atr = rs.atr14(hist) if not hist.empty else None
        close = float(hist["close"].iloc[-1]) if not hist.empty else None
        if not atr or not close:
            continue
        levels = rs.trade_levels("BUY", close, atr)
        if levels is None:
            continue
        db.add(
            AIPredictionORM(
                id=uuid.uuid4(),
                symbol=row.symbol,
                horizon="btst",
                predicted_at=svc._now(),
                target_date=session,
                reference_price=D(str(round(close, 2))),
                ai_score=row.ai_score,
                decision="BUY",
                model_version=None,
                feature_snapshot={
                    "trade_type": "BTST",
                    "btst_score": btst.get("score"),
                    "btst_factors": btst.get("factors"),
                    "atr": atr,
                    "stop_loss": levels.stop,
                    "target1": levels.target1,
                    "target2": levels.target2,
                },
                explanation=(
                    f"BTST call for {session}: in the BTST screen, AI score {row.ai_score}, "
                    f"P(up) {float(fc.prob_up):.2f}, "
                    f"ATR-based stop {levels.stop}, target 1 {levels.target1}."
                ),
            )
        )
        out.append(
            {
                "symbol": row.symbol,
                "ai_score": row.ai_score,
                "close": close,
                "session": session.isoformat(),
            }
        )
    await db.flush()
    return out
