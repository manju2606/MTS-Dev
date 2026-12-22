import numpy as np
import pandas as pd
import pytest

from app.domain.services.agentic_paper import ml


def test_signal_stats_long_short_and_skips_neutral():
    pred = np.array([2, 0, 1, 2])
    fwd = np.array(
        [0.01, -0.02, 0.5, -0.01]
    )  # up predicted and up; down predicted and fell; neutral skipped
    s = ml.signal_stats(pred, fwd)
    assert s["signals"] == 3
    assert s["expectancy_pct"] == pytest.approx((1.0 + 2.0 - 1.0) / 3, abs=1e-3)
    assert s["profit_factor"] == pytest.approx(3.0 / 1.0, abs=1e-3)


def test_signal_stats_drawdown_is_negative_and_no_trades_gives_none():
    s = ml.signal_stats(np.array([2, 2, 2]), np.array([-0.01, -0.02, 0.005]))
    assert s["max_drawdown_pct"] < 0
    empty = ml.signal_stats(np.array([1, 1]), np.array([0.01, 0.02]))
    assert empty["signals"] == 0 and empty["expectancy_pct"] is None


def test_classification_extras_perfect_prediction_has_low_log_loss():
    truth = np.array([0, 1, 2, 2, 0, 1])
    proba = np.eye(3)[truth] * 0.98 + 0.01
    pred = truth.copy()
    out = ml.classification_extras(proba, truth, pred)
    assert out["f1_up"] == 1.0
    assert out["log_loss"] < 0.05
    assert 0 <= out["calibration_ece_up"] <= 1


def test_full_proba_fills_classes_a_model_never_saw():
    from sklearn.linear_model import LogisticRegression

    x = np.array([[0.0], [1.0], [2.0], [3.0]])
    y = np.array([0, 0, 2, 2])  # neutral never seen
    model = LogisticRegression().fit(x, y)
    p = ml.full_proba(model, x)
    assert p.shape == (4, 3)
    assert np.all(p[:, 1] == 0.0)
    assert np.allclose(p.sum(axis=1), 1.0)


def test_psi_is_near_zero_for_same_distribution_and_large_for_a_shift():
    rng = np.random.default_rng(0)
    train = rng.normal(0, 1, 5000)
    edges = [float(v) for v in np.quantile(train, np.linspace(0.1, 0.9, 9))]
    same = ml.psi(edges, rng.normal(0, 1, 5000))
    shifted = ml.psi(edges, rng.normal(3, 1, 5000))
    assert same < 0.05
    assert shifted > 0.25


@pytest.mark.parametrize("algorithm", list(ml.ALGORITHMS))
def test_every_algorithm_trains_and_reports_the_same_metric_set(algorithm):
    rng = np.random.default_rng(1)
    n = 420
    feats = pd.DataFrame(rng.normal(size=(n, len(ml.FEATURES))), columns=ml.FEATURES)
    fwd = rng.normal(0, 0.01, n)
    targets = pd.DataFrame(
        {
            "fwd_return": fwd,
            "label": np.where(fwd > 0.005, 2, np.where(fwd < -0.005, 0, 1)),
        }
    )
    bundle = ml.train_bundle(
        feats, targets, horizon="daily", algorithm=algorithm, min_train=200, test_size=40
    )
    m = bundle.metrics
    for key in (
        "directional_accuracy",
        "brier_up",
        "f1_up",
        "log_loss",
        "calibration_ece_up",
        "signal",
        "base_rate",
        "feature_edges",
        "feature_importance",
        "reliability",
    ):
        assert key in m
    assert m["algorithm"] == algorithm
    assert len(m["feature_edges"]) == len(ml.FEATURES)


def test_unknown_algorithm_is_rejected():
    with pytest.raises(ValueError):
        ml.train_bundle(pd.DataFrame(), pd.DataFrame(), horizon="daily", algorithm="svm")
