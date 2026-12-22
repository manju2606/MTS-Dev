"""Data loading, model training, forecast recording and outcome tracking for the paper agent.

Data sources: Zerodha historical candles (requires a connected session) or a CSV file. Missing
data is reported, never filled. A symbol with gaps or duplicates is flagged in the health table.
"""

from __future__ import annotations

import io
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pandas as pd
import structlog
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper import ml
from app.domain.services.agentic_paper.config import AgentConfig
from app.domain.services.agentic_paper.scoring import decide
from app.infra.db.agentic_paper_models import (
    AIPredictionORM,
    MarketDailyOHLCVORM,
    MarketDataHealthORM,
    ModelVersionORM,
    PredictionOutcomeORM,
)

log = structlog.get_logger()
IST = ZoneInfo("Asia/Kolkata")
D = Decimal
CFG = AgentConfig()
REQUIRED_COLUMNS = ["date", "open", "high", "low", "close", "volume"]


def _now() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


def _nth_session_after(day: date, n: int) -> date:
    """Calendar approximation of the nth trading session: n business days after `day`.

    NSE holidays are not applied here; the outcome step uses the first real close on or after
    the target date, so a holiday only shifts when the prediction is scored.
    """
    return pd.bdate_range(start=day, periods=n + 1)[-1].date()


def _validate_ohlcv(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Sort, drop exact duplicates, reject impossible bars, and report gaps. Never fills data."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    out = df[REQUIRED_COLUMNS].copy()
    out["date"] = pd.to_datetime(out["date"]).dt.normalize()
    for col in ("open", "high", "low", "close", "volume"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    before = len(out)
    out = out.dropna()
    dropped_bad = before - len(out)
    dup = int(out.duplicated(subset=["date"]).sum())
    out = (
        out.drop_duplicates(subset=["date"], keep="last").sort_values("date").reset_index(drop=True)
    )
    bad_bars = int(((out["high"] < out["low"]) | (out["close"] <= 0)).sum())
    if bad_bars:
        out = out[~((out["high"] < out["low"]) | (out["close"] <= 0))].reset_index(drop=True)
    gaps = out["date"].diff().dt.days.fillna(1)
    report = {
        "rows": len(out),
        "dropped_invalid": dropped_bad + bad_bars,
        "duplicates_removed": dup,
        "gaps_over_5_days": int((gaps > 5).sum()),
    }
    return out, report


async def import_csv_history(db: AsyncSession, symbol: str, csv_text: str) -> dict:
    df = pd.read_csv(io.StringIO(csv_text))
    clean, report = _validate_ohlcv(df)
    if clean.empty:
        raise ValueError("no valid rows in CSV")
    await _store(db, symbol.upper(), clean, source="csv")
    report["symbol"] = symbol.upper()
    return report


async def _store(db: AsyncSession, symbol: str, df: pd.DataFrame, source: str) -> None:
    existing = {
        d
        for (d,) in (
            await db.execute(
                select(MarketDailyOHLCVORM.trade_date).where(MarketDailyOHLCVORM.symbol == symbol)
            )
        ).all()
    }
    for row in df.itertuples(index=False):
        day = row.date.date()
        if day in existing:
            continue
        db.add(
            MarketDailyOHLCVORM(
                symbol=symbol,
                trade_date=day,
                open=D(str(row.open)),
                high=D(str(row.high)),
                low=D(str(row.low)),
                close=D(str(row.close)),
                volume=int(row.volume),
                source=source,
            )
        )
    await db.flush()


async def fetch_zerodha_history(db: AsyncSession, symbol: str, days: int = 400) -> dict:
    """Daily candles from Zerodha. Requires a connected market-data session."""
    from app.infra.brokers.session_store import get_market_data_broker

    broker = await get_market_data_broker()
    if broker is None:
        db.add(
            MarketDataHealthORM(
                checked_at=_now(), provider="zerodha", ok=False, detail="no connected session"
            )
        )
        await db.flush()
        raise RuntimeError("Zerodha session not connected: historical data unavailable")
    instruments = await broker.get_instruments("NSE")
    token = next(
        (i["instrument_token"] for i in instruments if i.get("tradingsymbol") == symbol.upper()),
        None,
    )
    if token is None:
        raise ValueError(f"instrument token not found for {symbol}")
    end = datetime.now(IST).date()
    start = end - timedelta(days=days)
    candles = await broker.get_historical_candles(token, "day", start.isoformat(), end.isoformat())
    df = pd.DataFrame(candles).rename(columns={"date": "date"})
    clean, report = _validate_ohlcv(df)
    await _store(db, symbol.upper(), clean, source="zerodha")
    report["symbol"] = symbol.upper()
    return report


async def load_history(db: AsyncSession, symbol: str) -> pd.DataFrame:
    rows = await db.execute(
        select(MarketDailyOHLCVORM)
        .where(MarketDailyOHLCVORM.symbol == symbol.upper())
        .order_by(MarketDailyOHLCVORM.trade_date)
    )
    recs = rows.scalars().all()
    if not recs:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    df = pd.DataFrame(
        [
            {
                "date": pd.Timestamp(r.trade_date),
                "open": float(r.open),
                "high": float(r.high),
                "low": float(r.low),
                "close": float(r.close),
                "volume": float(r.volume),
            }
            for r in recs
        ]
    ).set_index("date")
    return df


async def train_horizon(
    db: AsyncSession,
    horizon: str,
    symbols: list[str],
    *,
    algorithm: str = "xgboost",
    min_train: int = 250,
    test_size: int = 60,
) -> dict:
    frames = []
    for sym in symbols:
        hist = await load_history(db, sym)
        if len(hist) < ml.WARMUP_BARS:
            continue
        feats = ml.build_features(hist)
        targets = ml.build_targets(hist["close"], horizon)
        joined = feats.join(targets).dropna()
        joined["symbol"] = sym
        frames.append(joined)
    if not frames:
        raise ValueError("no symbol has enough history to train")
    pooled = pd.concat(frames).sort_index()
    feat_part = pooled[ml.FEATURES]
    target_part = pooled[["fwd_return", "label"]]
    bundle = ml.train_bundle(
        feat_part,
        target_part,
        horizon=horizon,
        algorithm=algorithm,
        min_train=min_train,
        test_size=test_size,
    )
    version = f"{horizon}-{algorithm}-{_now():%Y%m%d%H%M%S}"
    await db.execute(
        update(ModelVersionORM).where(ModelVersionORM.horizon == horizon).values(is_active=False)
    )
    db.add(
        ModelVersionORM(
            id=uuid.uuid4(),
            horizon=horizon,
            version=version,
            algorithm=algorithm,
            trained_at=_now(),
            train_rows=len(pooled),
            metrics=bundle.metrics,
            feature_names=ml.FEATURES,
            artifact_path=None,
            is_active=True,
        )
    )
    await db.flush()
    _ACTIVE[horizon] = (version, bundle)
    return {
        "version": version,
        "rows": len(pooled),
        "symbols": len(frames),
        "metrics": bundle.metrics,
    }


# In-process registry of fitted bundles. Retraining runs on the scheduler; a restart reloads
# the active version's metrics from the database and retrains before the next forecast.
_ACTIVE: dict[str, tuple[str, ml.TrainedBundle]] = {}


async def record_forecasts(
    db: AsyncSession, horizon: str, symbols: list[str], *, trend_lookback: int = 50
) -> list[dict]:
    if horizon not in _ACTIVE:
        raise RuntimeError(f"no trained {horizon} model in this process; train first")
    version, bundle = _ACTIVE[horizon]
    out: list[dict] = []
    bars_ahead = ml.HORIZONS[horizon]
    for sym in symbols:
        hist = await load_history(db, sym)
        if hist.empty:
            out.append({"symbol": sym, "status": "NO_DATA"})
            continue
        feats = ml.build_features(hist)
        fc = ml.predict_latest(bundle, feats)
        if fc is None:
            out.append({"symbol": sym, "status": "INSUFFICIENT_HISTORY"})
            continue
        ref = float(hist["close"].iloc[-1])
        ma = float(hist["close"].rolling(trend_lookback).mean().iloc[-1])
        trend_up = ref > ma
        decision = decide(
            score=0,
            prob_up=D(str(round(fc.prob_up, 4))),
            prob_down=D(str(round(fc.prob_down, 4))),
            min_score=0,
            min_probability=D("0.65"),
            trend_up=trend_up,
        ).action
        target = _nth_session_after(datetime.now(IST).date(), bars_ahead)
        rec = AIPredictionORM(
            id=uuid.uuid4(),
            symbol=sym,
            horizon=horizon,
            predicted_at=_now(),
            target_date=target,
            reference_price=D(str(round(ref, 2))),
            predicted_price=D(str(round(ref * (1 + fc.expected_return_pct / 100), 2))),
            expected_return_pct=D(str(round(fc.expected_return_pct, 4))),
            prob_up=D(str(round(fc.prob_up, 4))),
            prob_down=D(str(round(fc.prob_down, 4))),
            prob_neutral=D(str(round(fc.prob_neutral, 4))),
            ai_score=0,
            decision=decision,
            model_version=version,
            feature_snapshot={
                "interval_pct": [round(fc.interval_low_pct, 3), round(fc.interval_high_pct, 3)]
            },
            explanation=(
                f"P(up) {fc.prob_up:.2f}, P(down) {fc.prob_down:.2f}; "
                f"expected {fc.expected_return_pct:.2f}% "
                f"over {bars_ahead} session(s); interval {fc.interval_low_pct:.2f}% to "
                f"{fc.interval_high_pct:.2f}%; trend {'up' if trend_up else 'down'}."
            ),
        )
        db.add(rec)
        out.append(
            {
                "symbol": sym,
                "status": "OK",
                "decision": decision,
                "prob_up": fc.prob_up,
                "expected_return_pct": fc.expected_return_pct,
            }
        )
    await db.flush()
    return out


async def evaluate_outcomes(db: AsyncSession, *, as_of: date | None = None) -> dict:
    """Score predictions whose target date has passed. Uses only prices after the prediction."""
    today = as_of or datetime.now(IST).date()
    done = select(PredictionOutcomeORM.prediction_id)
    rows = await db.execute(
        select(AIPredictionORM)
        .where(AIPredictionORM.target_date <= today, AIPredictionORM.id.not_in(done))
        .limit(500)
    )
    evaluated = skipped = 0
    for pred in rows.scalars().all():
        hist = await load_history(db, pred.symbol)
        after = hist[hist.index.date >= pred.target_date] if not hist.empty else hist
        if after.empty:
            skipped += 1
            continue
        actual = float(after["close"].iloc[0])
        ref = float(pred.reference_price)
        actual_ret = (actual / ref - 1) * 100
        band = ml.NEUTRAL_BAND_PCT[pred.horizon]
        truth = "UP" if actual_ret > band else "DOWN" if actual_ret < -band else "NEUTRAL"
        probs = {
            "UP": float(pred.prob_up or 0),
            "DOWN": float(pred.prob_down or 0),
            "NEUTRAL": float(pred.prob_neutral or 0),
        }
        predicted = max(probs, key=probs.get) if any(probs.values()) else "NEUTRAL"
        expected = float(pred.expected_return_pct or 0)
        db.add(
            PredictionOutcomeORM(
                id=uuid.uuid4(),
                prediction_id=pred.id,
                evaluated_at=_now(),
                actual_price=D(str(round(actual, 2))),
                actual_return_pct=D(str(round(actual_ret, 4))),
                direction_correct=predicted == truth,
                abs_error_pct=D(str(round(abs(expected - actual_ret), 4))),
            )
        )
        evaluated += 1
    await db.flush()
    return {"evaluated": evaluated, "skipped_no_price": skipped}


async def accuracy_summary(db: AsyncSession, horizon: str | None = None) -> dict:
    total = await db.scalar(select(func.count(PredictionOutcomeORM.id)))
    correct = await db.scalar(
        select(func.count(PredictionOutcomeORM.id)).where(
            PredictionOutcomeORM.direction_correct.is_(True)
        )
    )
    mae = await db.scalar(select(func.avg(PredictionOutcomeORM.abs_error_pct)))
    return {
        "evaluated": int(total or 0),
        "directional_accuracy": round(correct / total, 4) if total else None,
        "mae_return_pct": round(float(mae), 4) if mae is not None else None,
        "horizon": horizon,
    }
