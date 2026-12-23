"""Market regime service: fetch index bars, classify each day, store the history.

Index data comes from the same yfinance source the dashboard uses (^NSEI, ^NSEBANK, ^INDIAVIX).
Each day's regime is computed from bars up to that day only, so there is no look-ahead.
"""

from __future__ import annotations

import asyncio
import math
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper import regime as R
from app.infra.db.agentic_paper_models import MarketRegimeORM

log = structlog.get_logger(__name__)
IST = ZoneInfo("Asia/Kolkata")
NIFTY, BANK, VIX = "^NSEI", "^NSEBANK", "^INDIAVIX"
MIN_HISTORY = 60  # bars before the first regime is written


def _fetch_sync(symbol: str, period: str) -> list[tuple[date, float, float, float]]:
    import yfinance as yf

    df = yf.Ticker(symbol).history(period=period, auto_adjust=False)
    rows = []
    for ts, r in df.iterrows():
        values = (float(r["High"]), float(r["Low"]), float(r["Close"]))
        if not all(math.isfinite(x) for x in values):
            continue  # a missing bar from the provider is skipped, never stored as NaN
        rows.append((ts.date(), values[0], values[1], values[2]))
    return rows


async def fetch_series(period: str = "2y") -> dict[str, list[tuple[date, float, float, float]]]:
    out = {}
    for sym in (NIFTY, BANK, VIX):
        try:
            out[sym] = await asyncio.to_thread(_fetch_sync, sym, period)
        except Exception as exc:
            log.warning("regime_fetch_failed", symbol=sym, error=str(exc)[:160])
            out[sym] = []
    return out


def _aligned(
    series: dict,
) -> tuple[
    list[date],
    R.IndexBars,
    list[tuple[float | None, float | None, float | None]],
    list[float | None],
]:
    """Nifty trading days. Bank Nifty and VIX match by date; a missing day keeps the last value."""
    nifty_rows = series.get(NIFTY) or []
    if not nifty_rows:
        raise ValueError("no Nifty history available")
    dates = [r[0] for r in nifty_rows]
    nifty = R.IndexBars(
        highs=[r[1] for r in nifty_rows],
        lows=[r[2] for r in nifty_rows],
        closes=[r[3] for r in nifty_rows],
    )

    def carry(rows: list, pick) -> list[float | None]:
        by_day = {r[0]: pick(r) for r in rows}
        last: float | None = None
        out: list[float | None] = []
        for d in dates:
            if d in by_day:
                last = by_day[d]
            out.append(last)
        return out

    bank_rows = series.get(BANK) or []
    bank_c = carry(bank_rows, lambda r: r[3])
    bank_h = carry(bank_rows, lambda r: r[1])
    bank_l = carry(bank_rows, lambda r: r[2])
    vix_rows = series.get(VIX) or []
    vix = carry(vix_rows, lambda r: r[3])
    bank_aligned: list[tuple[float | None, float | None, float | None]] = list(
        zip(bank_h, bank_l, bank_c, strict=True)
    )
    return dates, nifty, bank_aligned, vix


def history(series: dict, *, min_history: int = MIN_HISTORY) -> list[tuple[date, R.RegimeResult]]:
    """Classify every day using only the bars up to that day (no look-ahead)."""
    dates, nifty, bank_aligned, vix = _aligned(series)
    out: list[tuple[date, R.RegimeResult]] = []
    for i in range(min_history, len(dates)):
        n_slice = R.IndexBars(nifty.highs[: i + 1], nifty.lows[: i + 1], nifty.closes[: i + 1])
        b = bank_aligned[: i + 1]
        b_slice = None
        if b and all(x is not None for t in b for x in t):
            b_slice = R.IndexBars(
                highs=[float(t[0]) for t in b if t[0] is not None],
                lows=[float(t[1]) for t in b if t[1] is not None],
                closes=[float(t[2]) for t in b if t[2] is not None],
            )
        v_now = vix[i] if vix and i < len(vix) else None
        v_slice = [v_now] if v_now is not None else None
        out.append((dates[i], R.classify(n_slice, b_slice, v_slice)))
    return out


def _finite(obj: Any) -> Any:
    """Replace NaN and infinity with None so the evidence is valid JSON for Postgres."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _finite(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_finite(v) for v in obj]
    return obj


async def store_history(db: AsyncSession, series: dict) -> int:
    rows = history(series)
    now = datetime.now(IST).replace(tzinfo=None)
    for day, res in rows:
        stmt = insert(MarketRegimeORM).values(
            as_of=day,
            trend=res.trend,
            volatility=res.volatility,
            confidence=res.confidence,
            evidence=_finite(res.evidence),
            computed_at=now,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[MarketRegimeORM.as_of],
            set_={
                "trend": stmt.excluded.trend,
                "volatility": stmt.excluded.volatility,
                "confidence": stmt.excluded.confidence,
                "evidence": stmt.excluded.evidence,
                "computed_at": stmt.excluded.computed_at,
            },
        )
        await db.execute(stmt)
    return len(rows)


async def refresh(db: AsyncSession) -> dict[str, Any]:
    series = await fetch_series("2y")
    count = await store_history(db, series)
    latest = await current(db)
    return {"days_stored": count, "latest": latest}


async def current(db: AsyncSession) -> dict[str, Any] | None:
    row = (
        await db.execute(select(MarketRegimeORM).order_by(MarketRegimeORM.as_of.desc()).limit(1))
    ).scalar_one_or_none()
    return _to_dict(row) if row else None


async def recent(db: AsyncSession, days: int = 60) -> list[dict[str, Any]]:
    rows = (
        (
            await db.execute(
                select(MarketRegimeORM).order_by(MarketRegimeORM.as_of.desc()).limit(days)
            )
        )
        .scalars()
        .all()
    )
    return [_to_dict(r) for r in rows]


def _to_dict(row: MarketRegimeORM) -> dict[str, Any]:
    return {
        "as_of": row.as_of.isoformat(),
        "trend": row.trend,
        "volatility": row.volatility,
        "confidence": row.confidence,
        "strategy_hints": list(R.STRATEGY_HINTS.get(row.trend, [])),
        "volatility_note": R.VOLATILITY_NOTES.get(row.volatility, ""),
        "evidence": row.evidence,
        "computed_at": row.computed_at.isoformat(timespec="minutes"),
        "source": "yfinance daily bars (^NSEI, ^NSEBANK, ^INDIAVIX); observed, not a forecast",
    }
