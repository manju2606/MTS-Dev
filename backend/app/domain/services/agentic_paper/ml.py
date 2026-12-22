"""Prediction features, targets, walk-forward splits and models. Pure computation, no I/O.

Leakage rules:
- Every feature at bar t uses only bars <= t (rolling windows, never centred or future shifts).
- Targets look forward by the horizon length and are never used as features.
- Train and test are chronological. A purge gap equal to the horizon separates them, so no
  training label overlaps a test-period price.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

HORIZONS = {"daily": 1, "weekly": 5, "monthly": 20}
# Move beyond which a bar counts as UP or DOWN rather than NEUTRAL, scaled by horizon length.
NEUTRAL_BAND_PCT = {"daily": 0.5, "weekly": 1.5, "monthly": 4.0}
# Longest feature window is the 200-bar EMA; forecasts need at least that much history.
WARMUP_BARS = 200
FEATURES = [
    "ret1",
    "ret5",
    "ret20",
    "rsi14",
    "macd_hist",
    "close_ema10",
    "close_ema20",
    "close_ema50",
    "close_ema200",
    "atr14_pct",
    "bb_pos",
    "vol_rel20",
    "obv_slope20",
    "breakout20",
    "dist_support20",
]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """df columns: open, high, low, close, volume, indexed by date ascending."""
    close, high, low, vol = df["close"], df["high"], df["low"], df["volume"].astype(float)
    feats = pd.DataFrame(index=df.index)
    feats["ret1"] = close.pct_change(1)
    feats["ret5"] = close.pct_change(5)
    feats["ret20"] = close.pct_change(20)

    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    feats["rsi14"] = 100 - 100 / (1 + rs)

    ema12, ema26 = close.ewm(span=12, adjust=False).mean(), close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    feats["macd_hist"] = (macd - macd.ewm(span=9, adjust=False).mean()) / close

    for span in (10, 20, 50, 200):
        feats[f"close_ema{span}"] = close / close.ewm(span=span, adjust=False).mean() - 1

    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(
        axis=1
    )
    feats["atr14_pct"] = tr.rolling(14).mean() / close

    mid = close.rolling(20).mean()
    sd = close.rolling(20).std()
    feats["bb_pos"] = (close - mid) / (2 * sd.replace(0, np.nan))

    feats["vol_rel20"] = vol / vol.rolling(20).mean().replace(0, np.nan)
    obv = (np.sign(delta.fillna(0)) * vol).cumsum()
    feats["obv_slope20"] = (obv - obv.shift(20)) / (vol.rolling(20).mean().replace(0, np.nan) * 20)

    prior_high = high.rolling(20).max().shift(1)
    feats["breakout20"] = (close > prior_high).astype(float)
    prior_low = low.rolling(20).min().shift(1)
    feats["dist_support20"] = (close - prior_low) / close
    return feats[FEATURES]


def build_targets(close: pd.Series, horizon: str) -> pd.DataFrame:
    h = HORIZONS[horizon]
    fwd = close.shift(-h) / close - 1
    band = NEUTRAL_BAND_PCT[horizon] / 100
    label = pd.Series(1, index=close.index)  # 1 = NEUTRAL
    label[fwd > band] = 2  # UP
    label[fwd < -band] = 0  # DOWN
    label[fwd.isna()] = np.nan
    return pd.DataFrame({"fwd_return": fwd, "label": label})


@dataclass(frozen=True)
class Split:
    train: np.ndarray
    test: np.ndarray


def walk_forward_splits(n: int, *, horizon: str, min_train: int, test_size: int) -> list[Split]:
    """Expanding-window splits with a purge gap of `horizon` bars between train and test."""
    gap = HORIZONS[horizon]
    splits: list[Split] = []
    start = min_train
    while start + gap + test_size <= n:
        train = np.arange(0, start)
        test = np.arange(start + gap, start + gap + test_size)
        splits.append(Split(train, test))
        start += test_size
    return splits


@dataclass
class TrainedBundle:
    horizon: str
    algorithm: str
    classifier: object
    regressor: object
    feature_names: list[str]
    residual_q05: float
    residual_q95: float
    metrics: dict = field(default_factory=dict)


def _fit_classifier(algorithm: str, x: np.ndarray, y: np.ndarray):
    if algorithm == "xgboost":
        from xgboost import XGBClassifier

        model = XGBClassifier(
            n_estimators=200,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            objective="multi:softprob",
            num_class=3,
            eval_metric="mlogloss",
            random_state=42,
        )
    elif algorithm == "lightgbm":
        from lightgbm import LGBMClassifier

        model = LGBMClassifier(
            n_estimators=200,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=42,
            verbose=-1,
        )
    else:
        raise ValueError(f"unknown algorithm {algorithm!r}")
    model.fit(x, y)
    return model


def _fit_regressor(algorithm: str, x: np.ndarray, y: np.ndarray):
    if algorithm == "xgboost":
        from xgboost import XGBRegressor

        model = XGBRegressor(n_estimators=200, max_depth=3, learning_rate=0.05, random_state=42)
    else:
        from lightgbm import LGBMRegressor

        model = LGBMRegressor(
            n_estimators=200, max_depth=3, learning_rate=0.05, random_state=42, verbose=-1
        )
    model.fit(x, y)
    return model


def _brier_up(proba_up: np.ndarray, y_true_up: np.ndarray) -> float:
    return float(np.mean((proba_up - y_true_up) ** 2))


def train_bundle(
    feats: pd.DataFrame,
    targets: pd.DataFrame,
    *,
    horizon: str,
    algorithm: str = "xgboost",
    min_train: int = 250,
    test_size: int = 60,
    max_splits: int = 12,
) -> TrainedBundle:
    """Walk-forward evaluation, then a final fit on all labelled rows."""
    # Align by position: pooled multi-symbol frames repeat dates, so a date-index join would
    # multiply rows (each date paired with every symbol's copy).
    data = feats.reset_index(drop=True).join(targets.reset_index(drop=True)).dropna()
    x_all = data[FEATURES].to_numpy(dtype=float)
    y_cls = data["label"].to_numpy(dtype=int)
    y_reg = data["fwd_return"].to_numpy(dtype=float)
    splits = walk_forward_splits(
        len(data), horizon=horizon, min_train=min_train, test_size=test_size
    )
    # Evaluate only the most recent splits: cost grows with history, and recent folds matter most.
    if max_splits and len(splits) > max_splits:
        splits = splits[-max_splits:]
    if not splits:
        raise ValueError(f"not enough history: {len(data)} labelled rows for {horizon}")

    correct = total = 0
    briers: list[float] = []
    abs_err: list[float] = []
    sq_err: list[float] = []
    tp = fp = fn = 0
    for sp in splits:
        clf = _fit_classifier(algorithm, x_all[sp.train], y_cls[sp.train])
        proba = clf.predict_proba(x_all[sp.test])
        pred = np.argmax(proba, axis=1)
        truth = y_cls[sp.test]
        correct += int(np.sum(pred == truth))
        total += len(truth)
        briers.append(_brier_up(proba[:, 2], (truth == 2).astype(float)))
        tp += int(np.sum((pred == 2) & (truth == 2)))
        fp += int(np.sum((pred == 2) & (truth != 2)))
        fn += int(np.sum((pred != 2) & (truth == 2)))
        reg = _fit_regressor(algorithm, x_all[sp.train], y_reg[sp.train])
        err = reg.predict(x_all[sp.test]) - y_reg[sp.test]
        abs_err.extend(np.abs(err).tolist())
        sq_err.extend((err**2).tolist())

    clf = _fit_classifier(algorithm, x_all, y_cls)
    reg = _fit_regressor(algorithm, x_all, y_reg)
    in_sample_resid = reg.predict(x_all) - y_reg
    metrics = {
        "splits": len(splits),
        "test_rows": total,
        "directional_accuracy": round(correct / total, 4) if total else None,
        "precision_up": round(tp / (tp + fp), 4) if (tp + fp) else None,
        "recall_up": round(tp / (tp + fn), 4) if (tp + fn) else None,
        "brier_up": round(float(np.mean(briers)), 4) if briers else None,
        "mae_return": round(float(np.mean(abs_err)), 6) if abs_err else None,
        "rmse_return": round(float(np.sqrt(np.mean(sq_err))), 6) if sq_err else None,
        "algorithm": algorithm,
    }
    return TrainedBundle(
        horizon=horizon,
        algorithm=algorithm,
        classifier=clf,
        regressor=reg,
        feature_names=FEATURES,
        residual_q05=float(np.quantile(in_sample_resid, 0.05)),
        residual_q95=float(np.quantile(in_sample_resid, 0.95)),
        metrics=metrics,
    )


@dataclass(frozen=True)
class Forecast:
    prob_up: float
    prob_down: float
    prob_neutral: float
    expected_return_pct: float
    interval_low_pct: float
    interval_high_pct: float


def predict_latest(bundle: TrainedBundle, feats: pd.DataFrame) -> Forecast | None:
    if len(feats) < WARMUP_BARS:
        return None  # EMA200 is not meaningful yet: no forecast rather than a guess
    row = feats.iloc[[-1]][FEATURES]
    if row.isna().any(axis=None):
        return None  # not enough history for every feature: no forecast rather than a guess
    x = row.to_numpy(dtype=float)
    proba = bundle.classifier.predict_proba(x)[0]
    exp_ret = float(bundle.regressor.predict(x)[0])
    return Forecast(
        prob_up=float(proba[2]),
        prob_down=float(proba[0]),
        prob_neutral=float(proba[1]),
        expected_return_pct=exp_ret * 100,
        interval_low_pct=(exp_ret + bundle.residual_q05) * 100,
        interval_high_pct=(exp_ret + bundle.residual_q95) * 100,
    )
