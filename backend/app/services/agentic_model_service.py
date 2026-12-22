"""Data loading, model training, forecast recording and outcome tracking for the paper agent.

Data sources: Zerodha historical candles (requires a connected session) or a CSV file. Missing
data is reported, never filled. A symbol with gaps or duplicates is flagged in the health table.
"""

from __future__ import annotations

import io
import pickle
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.services.agentic_paper import ml
from app.domain.services.agentic_paper.config import AgentConfig
from app.domain.services.agentic_paper.scoring import decide
from app.infra.db.agentic_paper_models import (
    AIPredictionORM,
    MarketDailyOHLCVORM,
    MarketDataHealthORM,
    ModelArtifactORM,
    ModelDriftEventORM,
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
    broker_any: Any = broker
    instruments = await broker_any.get_instruments("NSE")
    token = next(
        (i["instrument_token"] for i in instruments if i.get("tradingsymbol") == symbol.upper()),
        None,
    )
    if token is None:
        raise ValueError(f"instrument token not found for {symbol}")
    end = datetime.now(IST).date()
    start = end - timedelta(days=days)
    candles = await broker_any.get_historical_candles(
        token, "day", start.isoformat(), end.isoformat()
    )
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
    """Train a model and register it. It becomes a challenger; it never replaces the champion.

    The first model for a horizon becomes champion, because there is nothing to challenge.
    """
    if algorithm not in ml.ALGORITHMS:
        raise ValueError(f"unknown algorithm {algorithm!r}")
    frames = []
    used: list[str] = []
    for sym in symbols:
        hist = await load_history(db, sym)
        if len(hist) < ml.WARMUP_BARS:
            continue
        feats = ml.build_features(hist)
        targets = ml.build_targets(hist["close"], horizon)
        joined = feats.join(targets).dropna()
        joined["symbol"] = sym
        frames.append(joined)
        used.append(sym)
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
    metrics = {**bundle.metrics, "symbols": used, "train_rows": len(pooled)}
    champ = await db.scalar(
        select(ModelVersionORM).where(
            ModelVersionORM.horizon == horizon, ModelVersionORM.status == "champion"
        )
    )
    # A champion with no stored artifact cannot serve forecasts (models trained before artifacts
    # were stored). Replace it, so the horizon is not left without a model.
    servable = champ is not None and await db.get(ModelArtifactORM, champ.id) is not None
    status = "challenger" if servable else "champion"
    if champ is not None and servable:
        metrics["vs_champion"] = _compare(metrics, champ.metrics)
    elif champ is not None:
        champ.status = "retired"
        champ.is_active = False
    version = f"{horizon}-{algorithm}-{_now():%Y%m%d%H%M%S}"
    row = ModelVersionORM(
        id=uuid.uuid4(),
        horizon=horizon,
        version=version,
        algorithm=algorithm,
        trained_at=_now(),
        train_rows=len(pooled),
        metrics=metrics,
        feature_names=ml.FEATURES,
        artifact_path=None,
        is_active=status == "champion",
        status=status,
    )
    db.add(row)
    await db.flush()
    db.add(ModelArtifactORM(version_id=row.id, payload=pickle.dumps(bundle)))
    await db.flush()
    if status == "champion":
        _ACTIVE[horizon] = (version, bundle)
    else:
        _CHALLENGERS[version] = bundle
    return {
        "version": version,
        "status": status,
        "rows": len(pooled),
        "symbols": len(used),
        "metrics": metrics,
    }


def _compare(challenger: dict, champion: dict) -> dict:
    """How a challenger compares with the current champion on the same kind of test folds."""
    cb, pb = challenger.get("brier_up"), champion.get("brier_up")
    ca, pa = challenger.get("directional_accuracy"), champion.get("directional_accuracy")
    cl, pl = challenger.get("log_loss"), champion.get("log_loss")
    return {
        "brier_up_delta": None if cb is None or pb is None else round(cb - pb, 4),
        "directional_accuracy_delta": None if ca is None or pa is None else round(ca - pa, 4),
        "log_loss_delta": None if cl is None or pl is None else round(cl - pl, 4),
        "promotion_gates": _gates(challenger, champion),
    }


MIN_PROMOTION_TEST_ROWS = 200


def _gates(challenger: dict, champion: dict) -> dict:
    """Each gate must pass before a challenger can be promoted. A human still has to approve."""
    rows = challenger.get("test_rows") or 0
    cb, pb = challenger.get("brier_up"), champion.get("brier_up")
    ca, pa = challenger.get("directional_accuracy"), champion.get("directional_accuracy")
    cl, pl = challenger.get("log_loss"), champion.get("log_loss")
    return {
        "enough_test_rows": rows >= MIN_PROMOTION_TEST_ROWS,
        "brier_no_worse": cb is not None and pb is not None and cb <= pb,
        "direction_no_worse": ca is not None and pa is not None and ca >= pa,
        "log_loss_no_worse": cl is not None and pl is not None and cl <= pl,
    }


async def champion(db: AsyncSession, horizon: str) -> tuple[str, ml.TrainedBundle] | None:
    """The champion for a horizon. Reloaded from storage after a restart, so forecasts continue."""
    if horizon in _ACTIVE:
        return _ACTIVE[horizon]
    row = await db.scalar(
        select(ModelVersionORM).where(
            ModelVersionORM.horizon == horizon, ModelVersionORM.status == "champion"
        )
    )
    if row is None:
        return None
    art = await db.get(ModelArtifactORM, row.id)
    if art is None:
        return None
    bundle = pickle.loads(art.payload)  # noqa: S301 - artifacts are written only by train_horizon
    _ACTIVE[horizon] = (row.version, bundle)
    return _ACTIVE[horizon]


async def promote(db: AsyncSession, version_id: uuid.UUID, approver: str, note: str) -> dict:
    """Make a challenger the champion. Only an explicit admin call does this, never a schedule."""
    row = await db.get(ModelVersionORM, version_id)
    if row is None:
        raise ValueError("model version not found")
    if row.status == "champion":
        raise ValueError("this version is already the champion")
    if row.status == "retired":
        raise ValueError("a retired version cannot be promoted; train a new challenger")
    old = await db.scalar(
        select(ModelVersionORM).where(
            ModelVersionORM.horizon == row.horizon, ModelVersionORM.status == "champion"
        )
    )
    if old is not None:
        gates = _gates(row.metrics, old.metrics)
        failed = [k for k, ok in gates.items() if not ok]
        if failed:
            raise ValueError("promotion gates not met: " + ", ".join(failed))
    art = await db.get(ModelArtifactORM, row.id)
    if art is None:
        raise ValueError("no stored artifact for this version; train it again")
    bundle = pickle.loads(art.payload)  # noqa: S301 - artifacts are written only by train_horizon
    now = _now()
    if old is not None:
        old.status = "retired"
        old.is_active = False
    row.status = "champion"
    row.is_active = True
    row.promoted_at = now
    row.promoted_by = approver
    row.approval_note = note
    await db.flush()
    _ACTIVE[row.horizon] = (row.version, bundle)
    _CHALLENGERS.pop(row.version, None)
    return {
        "version": row.version,
        "horizon": row.horizon,
        "replaced": old.version if old else None,
    }


async def leaderboard(db: AsyncSession, horizon: str, limit: int = 30) -> list[dict]:
    rows = (
        (
            await db.execute(
                select(ModelVersionORM)
                .where(ModelVersionORM.horizon == horizon)
                .order_by(ModelVersionORM.trained_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    keep = (
        "algorithm",
        "test_rows",
        "directional_accuracy",
        "brier_up",
        "log_loss",
        "f1_up",
        "calibration_ece_up",
        "mae_return",
        "rmse_return",
        "signal",
        "vs_champion",
    )
    return [
        {
            "version_id": str(r.id),
            "version": r.version,
            "algorithm": r.algorithm,
            "status": r.status,
            "trained_at": r.trained_at.isoformat(timespec="minutes"),
            "promoted_by": r.promoted_by,
            "promoted_at": r.promoted_at.isoformat(timespec="minutes") if r.promoted_at else None,
            "train_rows": r.train_rows,
            "metrics": {k: r.metrics.get(k) for k in keep},
            "top_features": (r.metrics.get("feature_importance") or [])[:5],
        }
        for r in rows
    ]


async def drift(db: AsyncSession, horizon: str, *, days: int = 60) -> dict:
    """Data, prediction and performance drift of the champion over the most recent bars.

    Checks that are not OK are stored as drift events. OK checks are only returned.
    """
    got = await champion(db, horizon)
    if got is None:
        raise ValueError(f"no champion for {horizon}; promote a model first")
    version, bundle = got
    row = await db.scalar(select(ModelVersionORM).where(ModelVersionORM.version == version))
    if row is None:
        raise ValueError(f"model version {version} not found")
    m = row.metrics
    symbols = m.get("symbols") or []
    recent = []
    for sym in symbols:
        hist = await load_history(db, sym)
        if len(hist) < ml.WARMUP_BARS:
            continue
        f = ml.build_features(hist)
        f = f.dropna(subset=ml.FEATURES)
        recent.append(f[ml.FEATURES].tail(days))
    checks: list[dict] = []
    events: list[dict] = []

    def record(kind: str, metric: str, value: float | None, watch: float, alert: float) -> None:
        if value is None:
            return
        status = "ALERT" if value >= alert else "WATCH" if value >= watch else "OK"
        checks.append(
            {
                "kind": kind,
                "metric": metric,
                "value": round(value, 4),
                "status": status,
                "watch": watch,
                "alert": alert,
            }
        )
        if status != "OK":
            events.append(
                {
                    "kind": kind,
                    "metric": metric,
                    "value": value,
                    "threshold": alert if status == "ALERT" else watch,
                    "status": status,
                }
            )

    if recent:
        pooled = pd.concat(recent)
        edges = m.get("feature_edges") or {}
        psis = {}
        for name in ml.FEATURES:
            if name in edges:
                v = ml.psi(edges[name], pooled[name].to_numpy(dtype=float))
                if v is not None:
                    psis[name] = v
        if psis:
            worst = max(psis, key=lambda k: psis[k])
            record("data", f"worst PSI ({worst})", psis[worst], 0.10, 0.25)
        proba = ml.full_proba(bundle.classifier, pooled.to_numpy(dtype=float))
        pred = np.argmax(proba, axis=1)
        base = m.get("base_rate") or {}
        share_up = float(np.mean(pred == 2))
        record(
            "prediction",
            "share of up predictions shift",
            abs(share_up - float(base.get("up", 0.33))),
            0.10,
            0.20,
        )

    outcomes = (
        (
            await db.execute(
                select(PredictionOutcomeORM.direction_correct)
                .join(AIPredictionORM, AIPredictionORM.id == PredictionOutcomeORM.prediction_id)
                .where(
                    AIPredictionORM.model_version == version,
                    PredictionOutcomeORM.evaluated_at >= _now() - timedelta(days=days),
                )
            )
        )
        .scalars()
        .all()
    )
    base_acc = m.get("directional_accuracy")
    if len(outcomes) >= 30 and base_acc is not None:
        live_acc = sum(1 for x in outcomes if x) / len(outcomes)
        drop = float(base_acc) - live_acc
        record("performance", f"accuracy drop vs training (n={len(outcomes)})", drop, 0.05, 0.10)

    for ev in events:
        db.add(
            ModelDriftEventORM(
                horizon=horizon,
                version=version,
                kind=ev["kind"],
                metric=ev["metric"][:80],
                value=Decimal(str(round(ev["value"], 6))),
                threshold=Decimal(str(round(ev["threshold"], 6))),
                status=ev["status"],
                detected_at=_now(),
            )
        )
    if events:
        await db.flush()
    return {
        "horizon": horizon,
        "version": version,
        "checks": checks,
        "overall": "ALERT"
        if any(c["status"] == "ALERT" for c in checks)
        else "WATCH"
        if any(c["status"] == "WATCH" for c in checks)
        else "OK",
        "note": "Drift never changes the champion; a person decides on retraining or promotion.",
    }


# In-process cache of champions, reloaded from storage when missing. Challengers wait here.
# Retraining runs on the scheduler; a restart reloads
# the active version's metrics from the database and retrains before the next forecast.
_ACTIVE: dict[str, tuple[str, ml.TrainedBundle]] = {}
_CHALLENGERS: dict[str, ml.TrainedBundle] = {}


async def record_forecasts(
    db: AsyncSession, horizon: str, symbols: list[str], *, trend_lookback: int = 50
) -> list[dict]:
    got = await champion(db, horizon)
    if got is None:
        raise RuntimeError(f"no champion {horizon} model; train and promote one first")
    version, bundle = got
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
        predicted = max(probs, key=lambda k: probs[k]) if any(probs.values()) else "NEUTRAL"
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
    total = int(await db.scalar(select(func.count(PredictionOutcomeORM.id))) or 0)
    correct = await db.scalar(
        select(func.count(PredictionOutcomeORM.id)).where(
            PredictionOutcomeORM.direction_correct.is_(True)
        )
    )
    mae = await db.scalar(select(func.avg(PredictionOutcomeORM.abs_error_pct)))
    return {
        "evaluated": int(total or 0),
        "directional_accuracy": round(int(correct or 0) / total, 4) if total else None,
        "mae_return_pct": round(float(mae), 4) if mae is not None else None,
        "horizon": horizon,
    }
