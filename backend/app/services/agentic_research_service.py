"""Research pipeline: sync price history, train forecasts, analyze the universe, and keep the
database tidy. Read-only analysis: nothing here places an order.

Long steps run as background jobs whose status lives in `research_jobs`, so any backend machine
can answer a status request, and no HTTP request waits for the work.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper import ml
from app.domain.services.agentic_paper import research as rs
from app.domain.services.agentic_paper.scanner import bearish_components, bullish_components
from app.domain.services.agentic_paper.scoring import ai_score, decide
from app.infra.db.agentic_paper_models import (
    AIPredictionORM,
    MarketDailyOHLCVORM,
    ResearchJobORM,
)
from app.services import agentic_model_service as ms
from app.services.agentic_trade_alerts import alert_call

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
D = Decimal
HORIZON_KEYS = ("daily", "weekly", "monthly")
RETENTION_DAYS = 730
MIN_PROB = 0.60
MAX_UNIVERSE = 100
_tasks: set[asyncio.Task] = set()


def _now() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


# ── history sync ──────────────────────────────────────────────────────────────


async def fetch_nse_history(symbol: str, months: int = 13) -> pd.DataFrame:
    """Daily OHLCV from NSE MCP, paged in three-month chunks. Returns validated bars only."""
    from app.infra.nse_mcp.client import bhavcopy_client

    rows: list[dict] = []
    end = datetime.now(IST).date().isoformat()
    covered = 0
    while covered < months:
        resp = await bhavcopy_client.call_tool(
            "get_stock_history",
            {"symbol": symbol, "months": min(3, months - covered), "endDate": end},
        )
        data = resp.get("data") or []
        rows.extend(data)
        covered += min(3, months - covered)
        nxt = resp.get("next_end_date")
        if not data or not nxt or nxt == end:
            break
        end = nxt
    if not rows:
        return pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume"])
    df = pd.DataFrame(rows)[["date", "open", "high", "low", "close", "volume"]]
    clean, _ = ms._validate_ohlcv(df)
    return clean


async def sync_history(db: AsyncSession, symbols: list[str], months: int = 13) -> dict:
    sem = asyncio.Semaphore(6)
    report: dict[str, Any] = {"synced": [], "failed": {}}

    async def one(sym: str) -> None:
        async with sem:
            try:
                clean = await fetch_nse_history(sym, months)
                if clean.empty:
                    report["failed"][sym] = "no history returned"  # type: ignore[index]
                    return
                await ms._store(db, sym, clean, source="nse_mcp")
                report["synced"].append(sym)  # type: ignore[union-attr]
            except Exception as exc:  # one bad symbol must not stop the run
                report["failed"][sym] = str(exc)[:200]  # type: ignore[index]

    await asyncio.gather(*(one(s) for s in symbols))
    await db.flush()
    report["synced_count"] = len(report["synced"])  # type: ignore[arg-type]
    return report


async def purge_old_history(db: AsyncSession) -> int:
    cutoff = date.today() - timedelta(days=RETENTION_DAYS)
    res = await db.execute(
        delete(MarketDailyOHLCVORM).where(MarketDailyOHLCVORM.trade_date < cutoff)
    )
    return int(getattr(res, "rowcount", 0) or 0)


# ── training ──────────────────────────────────────────────────────────────────


async def train_all(db: AsyncSession, symbols: list[str]) -> dict:
    out: dict[str, object] = {}
    for h in HORIZON_KEYS:
        try:
            out[h] = await ms.train_horizon(db, h, symbols, min_train=120, test_size=40)
        except ValueError as exc:
            out[h] = {"error": str(exc)}
    return out


# ── analysis ──────────────────────────────────────────────────────────────────


async def mood_context() -> dict:
    from app.services.nse_mcp_service import market_mood_summary

    try:
        return await market_mood_summary()
    except Exception as exc:  # mood is context, not a gate; record the gap instead
        log.warning("research_mood_unavailable", error=str(exc))
        return {"error": str(exc)}


def _target(horizon: str) -> date:
    return ms._nth_session_after(datetime.now(IST).date(), ml.HORIZONS[horizon])


async def _save_calls(db: AsyncSession, calls: list[dict]) -> None:
    """Persist each BUY/SELL call with its time, LTP at the call, expected price and AI score.

    Calls are append-only. Each one keeps the levels and the LTP the moment it was made.
    """
    if not calls:
        return
    ltp_map = await live_ltp([c["symbol"] for c in calls])
    now = _now()
    for c in calls:
        live = ltp_map.get(c["symbol"], {})
        db.add(
            AIPredictionORM(
                id=uuid.uuid4(),
                symbol=c["symbol"],
                horizon="call",
                predicted_at=now,
                target_date=_target("daily"),
                reference_price=D(str(c["entry"])),
                predicted_price=D(str(c["predicted_price"])),
                expected_return_pct=D(str(c["expected_return_pct"])),
                prob_up=D(str(c["prob_up"])),
                prob_down=D(str(c["prob_down"])),
                prob_neutral=D("0"),
                ai_score=int(c["score"]),
                decision=c["side"],
                model_version=None,
                feature_snapshot={
                    "ltp_at_call": live.get("ltp"),
                    "ltp_at_call_as_of": live.get("as_of"),
                    "stop_loss": c["stop_loss"],
                    "target1": c["target1"],
                    "target2": c["target2"],
                    "risk_reward": c["risk_reward"],
                    "atr_pct": c["atr_pct"],
                    "band": c["band"],
                },
                explanation=c["reason"],
            )
        )
        await alert_call(
            db,
            symbol=c["symbol"],
            side=c["side"],
            score=c["score"],
            reference=c["entry"],
            expected_price=c["predicted_price"],
            expected_return_pct=c["expected_return_pct"],
            prob_up=c["prob_up"],
            prob_down=c["prob_down"],
            horizon="next session",
            model_version=None,
            stop=c["stop_loss"],
            target1=c["target1"],
            target2=c["target2"],
            source="research",
        )


async def analyze(db: AsyncSession, symbols: list[str]) -> dict:
    mood = await mood_context()
    breadth = (mood.get("stock_breadth") or {}).get("up_pct")
    breadth = float(breadth) if breadth is not None else None
    active: dict[str, tuple[str, ml.TrainedBundle]] = {}
    for h in HORIZON_KEYS:
        got = await ms.champion(db, h)
        if got is not None:
            active[h] = got
    bundles = {h: v[1] for h, v in active.items()}

    candidates: list[dict] = []
    predictions: list[dict] = []
    skipped: list[dict] = []
    as_of: str | None = None

    for sym in symbols:
        hist = await ms.load_history(db, sym)
        if hist.empty or len(hist) < rs.MIN_BARS:
            skipped.append({"symbol": sym, "reason": "not enough history"})
            continue
        as_of = max(as_of or "", str(hist.index[-1].date()))
        snap = rs.snapshot_from_history(sym, hist)
        if snap is None:
            skipped.append({"symbol": sym, "reason": "no snapshot"})
            continue
        feats = ml.build_features(hist)
        atr = rs.atr14(hist)
        atr_pct = (atr / snap.ltp * 100) if atr and snap.ltp else None
        close = float(hist["close"].iloc[-1])

        row: dict[str, object] = {
            "symbol": sym,
            "reference_price": round(close, 2),
            "atr_pct": round(atr_pct, 2) if atr_pct else None,
            "rsi14": (round(v, 1) if (v := rs.rsi14(hist["close"])) else None),
        }
        forecasts: dict[str, object] = {}
        for h, bundle in bundles.items():
            fc = ml.predict_latest(bundle, feats)
            if fc is None:
                forecasts[h] = None
                continue
            pred_price = round(close * (1 + fc.expected_return_pct / 100), 2)
            forecasts[h] = {
                "predicted_price": pred_price,
                "expected_return_pct": round(fc.expected_return_pct, 2),
                "interval_low_price": round(close * (1 + fc.interval_low_pct / 100), 2),
                "interval_high_price": round(close * (1 + fc.interval_high_pct / 100), 2),
                "prob_up": round(fc.prob_up, 3),
                "prob_down": round(fc.prob_down, 3),
                "target_date": _target(h).isoformat(),
            }
            db.add(
                AIPredictionORM(
                    id=uuid.uuid4(),
                    symbol=sym,
                    horizon=h,
                    predicted_at=_now(),
                    target_date=_target(h),
                    reference_price=D(str(round(close, 2))),
                    predicted_price=D(str(pred_price)),
                    expected_return_pct=D(str(round(fc.expected_return_pct, 4))),
                    prob_up=D(str(round(fc.prob_up, 4))),
                    prob_down=D(str(round(fc.prob_down, 4))),
                    prob_neutral=D(str(round(fc.prob_neutral, 4))),
                    ai_score=0,
                    decision="WAIT",
                    model_version=active[h][0],
                    feature_snapshot={
                        "interval_pct": [
                            round(fc.interval_low_pct, 3),
                            round(fc.interval_high_pct, 3),
                        ]
                    },
                    explanation="Research forecast; see candidate rules for the decision.",
                )
            )
        daily: dict[str, Any] | None = forecasts.get("daily")  # type: ignore[assignment]
        exp_pct = daily["expected_return_pct"] if daily else 0.0  # type: ignore[index]
        rr = rs.expected_rr(exp_pct, atr_pct)
        bull = ai_score(bullish_components(snap, breadth_up_pct=breadth, rr=rr))
        bear = ai_score(bearish_components(snap, breadth_up_pct=breadth, rr=rr))
        side = "BUY" if bull.total >= bear.total else "SELL"
        best = bull if side == "BUY" else bear
        predictions.append(
            {
                "symbol": sym,
                "reference_price": round(close, 2),
                "atr_pct": row["atr_pct"],
                "rsi14": row["rsi14"],
                "ai_score": best.total,
                "ai_side": side,
                "ai_band": best.band,
                **forecasts,
            }
        )
        if daily is None:
            skipped.append({"symbol": sym, "reason": "no daily model forecast"})
            continue
        trend_up = bool(snap.ma50 and close > snap.ma50)
        prob = daily["prob_up"] if side == "BUY" else daily["prob_down"]  # type: ignore[index]
        decision = decide(
            score=best.total,
            prob_up=D(str(daily["prob_up"])),  # type: ignore[index]
            prob_down=D(str(daily["prob_down"])),  # type: ignore[index]
            min_score=75,
            min_probability=D(str(MIN_PROB)),
            trend_up=trend_up,
        ).action
        levels = rs.trade_levels(side, close, atr) if atr else None
        listed = decision in ("BUY", "SELL") and levels is not None and decision == side
        if listed and levels is not None:
            candidates.append(
                {
                    "symbol": sym,
                    "side": side,
                    "score": best.total,
                    "band": best.band,
                    "probability": prob,
                    "prob_up": daily["prob_up"],  # type: ignore[index]
                    "prob_down": daily["prob_down"],  # type: ignore[index]
                    "expected_return_pct": exp_pct,
                    "predicted_price": daily["predicted_price"],  # type: ignore[index]
                    "entry": round(close, 2),
                    "stop_loss": levels.stop,
                    "target1": levels.target1,
                    "target2": levels.target2,
                    "risk_reward": levels.risk_reward,
                    "atr_pct": row["atr_pct"],
                    "rsi14": row["rsi14"],
                    "trend": "up" if trend_up else "down",
                    "target_date": daily["target_date"],  # type: ignore[index]
                    "reason": (
                        f"score {best.total} ({best.band}); P({'up' if side == 'BUY' else 'down'}) "
                        f"{prob:.2f}; expected {exp_pct:+.2f}% next session; "
                        f"trend {'up' if trend_up else 'down'}; RSI {row['rsi14']}"
                    ),
                    "components": best.components,
                }
            )
        else:
            skipped.append(
                {"symbol": sym, "reason": f"{best.total} score / {decision} / no levels"}
            )

    candidates.sort(key=lambda c: (c["score"], c["probability"]), reverse=True)  # type: ignore[index]
    await _save_calls(db, candidates[:15])
    await db.flush()
    return {
        "as_of": as_of,
        "mood": mood,
        "candidates_next_session": candidates[:15],
        "predictions": predictions,
        "skipped_count": len(skipped),
        "skipped_sample": skipped[:20],
        "analyzed": len(predictions),
        "models_active": {h: v[0] for h, v in active.items()},
    }


# ── jobs ──────────────────────────────────────────────────────────────────────


async def _universe(limit: int) -> list[str]:
    from app.services.agentic_paper_scanner import default_universe

    return await default_universe(min(max(limit, 1), MAX_UNIVERSE))


async def _universe_with_fallback(db: AsyncSession) -> list[str]:
    """NSE's top-traded list, or the last good universe when NSE refuses the request."""
    from app.services.agentic_paper_scanner import last_good_universe

    try:
        return await _universe(MAX_UNIVERSE)
    except Exception as exc:
        symbols = await last_good_universe(db)
        log.warning("research_universe_fallback", error=str(exc)[:160], symbols=len(symbols or []))
        if symbols:
            return symbols
        raise


async def _run_job(job_id: uuid.UUID, kind: str, symbols: list[str] | None, months: int) -> None:
    from app.infra.db.session import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        job = await db.get(ResearchJobORM, job_id)
        if job is None:
            return
        try:
            universe = symbols or await _universe_with_fallback(db)
            job.progress = f"syncing {len(universe)} symbols"
            await db.commit()
            sync = await sync_history(db, universe, months=months)
            await db.commit()

            job.progress = "training daily, weekly, monthly models"
            await db.commit()
            trained = await train_all(db, universe)
            await db.commit()

            job.progress = "analyzing universe"
            await db.commit()
            result = await analyze(db, universe)
            purged = await purge_old_history(db)
            job.status = "DONE"
            job.finished_at = _now()
            job.progress = "done"
            job.summary = {
                "kind": kind,
                "universe_size": len(universe),
                "sync": {"synced": sync["synced_count"], "failed": sync["failed"]},  # type: ignore[index]
                "models": trained,
                "purged_rows": purged,
                **result,
            }
            await db.commit()
        except Exception as exc:
            await db.rollback()
            job = await db.get(ResearchJobORM, job_id)
            if job is None:
                return
            job.status = "FAILED"
            job.finished_at = _now()
            job.error = str(exc)[:1000]
            await db.commit()
            log.error("research_job_failed", job=str(job_id), error=str(exc))


async def start_job(
    db: AsyncSession, kind: str, symbols: list[str] | None, months: int = 13
) -> uuid.UUID:
    job = ResearchJobORM(
        id=uuid.uuid4(), kind=kind, status="RUNNING", progress="queued", started_at=_now()
    )
    db.add(job)
    await db.flush()
    task = asyncio.create_task(_run_job(job.id, kind, symbols, months))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return job.id


async def latest_done(db: AsyncSession) -> ResearchJobORM | None:
    row = await db.execute(
        select(ResearchJobORM)
        .where(ResearchJobORM.status == "DONE")
        .order_by(ResearchJobORM.finished_at.desc())
        .limit(1)
    )
    return row.scalars().first()


async def stock_view(db: AsyncSession, symbol: str, bars: int = 60) -> dict:
    hist = await ms.load_history(db, symbol)
    if hist.empty:
        return {"symbol": symbol, "bars": [], "snapshot": None}
    snap = rs.snapshot_from_history(symbol, hist)
    tail = hist.tail(bars)
    return {
        "symbol": symbol,
        "bars": [
            {
                "date": str(i.date()),
                "open": float(r.open),
                "high": float(r.high),
                "low": float(r.low),
                "close": float(r.close),
                "volume": float(r.volume),
            }
            for i, r in tail.iterrows()
        ],
        "atr14": rs.atr14(hist),
        "rsi14": rs.rsi14(hist["close"]),
        "snapshot": snap.__dict__ if snap else None,
    }


async def target_tracker(
    db: AsyncSession, portfolio_id: uuid.UUID, starting_capital: float, days: int = 60
) -> dict:
    from app.infra.db.agentic_paper_models import PaperTradeORM

    since = datetime.combine(date.today() - timedelta(days=days), datetime.min.time())
    rows = (
        (
            await db.execute(
                select(PaperTradeORM).where(
                    PaperTradeORM.portfolio_id == portfolio_id, PaperTradeORM.closed_at >= since
                )
            )
        )
        .scalars()
        .all()
    )
    by_day: dict[str, float] = {}
    for t in rows:
        key = t.closed_at.date().isoformat()
        by_day[key] = by_day.get(key, 0.0) + float(t.net_pnl)
    series: list[dict[str, Any]] = [
        {"date": k, "net_pnl": round(v, 2), "return_pct": round(v / starting_capital * 100, 3)}
        for k, v in sorted(by_day.items())
    ]
    in_band = sum(1 for s in series if 1.0 <= s["return_pct"] <= 3.0)
    return {
        "target_band_pct": [1.0, 3.0],
        "days_traded": len(series),
        "days_in_band": in_band,
        "average_daily_return_pct": round(sum(s["return_pct"] for s in series) / len(series), 3)
        if series
        else None,
        "series": series,
        "note": "A target to measure against, not a guarantee. Realized paper P&L only.",
    }


_LTP_CACHE: dict[str, tuple[float, dict]] = {}
LTP_TTL_SECONDS = 60
LTP_CONCURRENCY = 3  # NSE throttles bursts, so refresh a few symbols at a time


async def live_ltp(symbols: list[str]) -> dict[str, dict]:
    """Last traded prices from NSE's quote server, served from cache at once.

    Stale or missing symbols are refreshed in the background, so the request never waits on
    NSE. A price can be a minute or two old on first load; its `as_of` says when NSE last
    traded it. Failed quotes are omitted, never filled in.
    """
    now = time.monotonic()
    out: dict[str, dict] = {}
    stale: list[str] = []
    for sym in symbols:
        hit = _LTP_CACHE.get(sym)
        if hit:
            out[sym] = hit[1]
        if hit is None or now - hit[0] >= LTP_TTL_SECONDS:
            stale.append(sym)
    if stale:
        task = asyncio.create_task(_refresh_ltp(stale))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
    return out


async def _refresh_ltp(symbols: list[str]) -> None:
    from app.infra.nse_mcp.client import cmmkt_client

    sem = asyncio.Semaphore(LTP_CONCURRENCY)

    async def one(sym: str) -> None:
        async with sem:
            try:
                q = await cmmkt_client.call_tool("cm_get_stock_quote", {"symbol": sym})
                stock = q.get("stock") or {}
                ltp = stock.get("lastTradedPrice")
                if ltp is None:
                    return
                _LTP_CACHE[sym] = (
                    time.monotonic(),
                    {
                        "ltp": float(ltp),
                        "pct_change": float(stock["perChange"])
                        if stock.get("perChange") is not None
                        else None,
                        "as_of": stock.get("latestTimestamp"),
                    },
                )
            except Exception as exc:  # one failed quote never blocks the others
                log.warning("research_ltp_failed", symbol=sym, error=str(exc)[:120])

    await asyncio.gather(*(one(s) for s in symbols))
