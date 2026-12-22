"""Model tests on deterministic synthetic series. No real market data is used or fabricated."""

import numpy as np
import pandas as pd
import pytest

from app.domain.services.agentic_paper.ml import (
    FEATURES,
    build_features,
    build_targets,
    predict_latest,
    train_bundle,
    walk_forward_splits,
)


def _series(n: int, drift: float, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rets = drift + rng.normal(0, 0.01, n)
    close = 100 * np.exp(np.cumsum(rets))
    high = close * (1 + np.abs(rng.normal(0, 0.005, n)))
    low = close * (1 - np.abs(rng.normal(0, 0.005, n)))
    vol = rng.integers(800_000, 1_200_000, n).astype(float)
    idx = pd.bdate_range("2024-01-01", periods=n)
    return pd.DataFrame(
        {"open": close, "high": high, "low": low, "close": close, "volume": vol}, index=idx
    )


def test_features_at_t_do_not_depend_on_future_bars():
    df = _series(400, 0.0)
    full = build_features(df)
    cut = 300
    partial = build_features(df.iloc[:cut])
    pd.testing.assert_frame_equal(
        full.iloc[:cut].dropna(), partial.dropna(), check_exact=False, rtol=1e-9
    )


def test_targets_use_forward_returns_only_for_labels():
    df = _series(120, 0.0)
    t = build_targets(df["close"], "weekly")
    assert t["label"].iloc[-5:].isna().all()  # no forward data at the end
    assert set(t["label"].dropna().unique()) <= {0, 1, 2}
    assert FEATURES and "label" not in FEATURES and "fwd_return" not in FEATURES


def test_walk_forward_is_chronological_and_purged():
    splits = walk_forward_splits(600, horizon="monthly", min_train=250, test_size=60)
    assert splits
    for sp in splits:
        assert sp.train.max() < sp.test.min()
        gap = sp.test.min() - sp.train.max() - 1
        assert gap >= 20  # monthly horizon purge
    assert all(not np.array_equal(a.test, b.test) for a, b in zip(splits, splits[1:], strict=False))


@pytest.mark.parametrize(
    "drift,label", [(0.003, "bullish"), (-0.003, "bearish"), (0.0, "sideways")]
)
def test_scenarios_train_and_produce_valid_probabilities(drift, label):
    df = _series(520, drift, seed=11)
    feats = build_features(df)
    targets = build_targets(df["close"], "daily")
    bundle = train_bundle(
        feats, targets, horizon="daily", algorithm="xgboost", min_train=200, test_size=60
    )
    m = bundle.metrics
    assert m["splits"] >= 1
    assert 0.0 <= m["directional_accuracy"] <= 1.0
    assert 0.0 <= m["brier_up"] <= 1.0
    fc = predict_latest(bundle, feats)
    assert fc is not None
    assert abs(fc.prob_up + fc.prob_down + fc.prob_neutral - 1.0) < 1e-4
    assert fc.interval_low_pct <= fc.expected_return_pct <= fc.interval_high_pct


def test_lightgbm_comparison_also_runs():
    df = _series(420, 0.002, seed=3)
    bundle = train_bundle(
        build_features(df),
        build_targets(df["close"], "daily"),
        horizon="daily",
        algorithm="lightgbm",
        min_train=200,
        test_size=60,
    )
    assert bundle.metrics["algorithm"] == "lightgbm"


def test_insufficient_history_raises_instead_of_guessing():
    df = _series(120, 0.0)
    with pytest.raises(ValueError):
        train_bundle(
            build_features(df),
            build_targets(df["close"], "daily"),
            horizon="daily",
            min_train=250,
            test_size=60,
        )


def test_latest_forecast_is_none_without_enough_history():
    df = _series(30, 0.0)
    feats = build_features(df)
    bundle_like = type("B", (), {})()  # predict_latest returns None before touching the model
    assert predict_latest(bundle_like, feats) is None  # warm-up not reached


def test_pooled_frames_with_repeated_dates_are_not_multiplied():
    a = _series(300, 0.001, seed=1)
    b = _series(300, -0.001, seed=2)
    b.index = a.index  # same dates for both symbols, as in a pooled multi-symbol frame
    feats = pd.concat([build_features(a), build_features(b)]).sort_index()
    targets = pd.concat(
        [build_targets(a["close"], "daily"), build_targets(b["close"], "daily")]
    ).sort_index()
    bundle = train_bundle(
        feats, targets, horizon="daily", algorithm="xgboost", min_train=120, test_size=40
    )
    # rows must equal the pooled length, not a date-by-date cartesian product
    assert bundle.metrics["test_rows"] <= len(feats)
