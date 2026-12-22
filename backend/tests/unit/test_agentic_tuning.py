from decimal import Decimal

from app.domain.services.agentic_paper import tuning
from app.domain.services.agentic_paper.config import AgentConfig

CFG = AgentConfig()


def test_overrides_change_only_the_named_settings_and_keep_guards():
    out = tuning.apply_overrides(
        CFG, {"scan_min_ai_score": "80", "max_risk_per_trade_pct": "0.25"}
    )
    assert out.scan_min_ai_score == 80
    assert out.limits.max_risk_per_trade_pct == Decimal("0.25")
    assert out.btst_min_ai_score == CFG.btst_min_ai_score
    assert out.paper_mode_only is True
    assert out.fees == CFG.fees


def test_values_are_clamped_to_bounds_and_unknown_keys_are_ignored():
    out = tuning.apply_overrides(
        CFG, {"scan_min_ai_score": 5, "btst_min_probability_up": "0.99", "fees": 1}
    )
    assert out.scan_min_ai_score == 60
    assert out.btst_min_probability_up == Decimal("0.90")
    assert out.fees == CFG.fees


def test_no_overrides_returns_the_defaults():
    assert tuning.apply_overrides(CFG, {}) == CFG


def test_no_suggestion_below_minimum_sample():
    stats = {
        "scan_75_79": {"n": 19, "hit": 0.2},
        "scan_80_plus": {"n": 40, "hit": 0.6},
        "btst_mid": {"n": 19, "hit": 0.1},
        "closed": {"n": 19, "win_rate": 0.1, "avg_win": 100.0, "avg_loss": 500.0},
    }
    assert tuning.suggest(CFG, stats) == []


def test_suggests_raising_score_cutoff_when_80_plus_hits_clearly_more():
    stats = {
        "scan_75_79": {"n": 30, "hit": 0.40},
        "scan_80_plus": {"n": 30, "hit": 0.55},
    }
    (s,) = tuning.suggest(CFG, stats)
    assert (s.key, s.suggested) == ("scan_min_ai_score", 80)
    assert "55%" in s.reason


def test_no_score_suggestion_when_difference_is_small():
    stats = {
        "scan_75_79": {"n": 30, "hit": 0.50},
        "scan_80_plus": {"n": 30, "hit": 0.55},
    }
    assert tuning.suggest(CFG, stats) == []


def test_suggests_lower_risk_when_losses_are_large_and_win_rate_low():
    stats = {"closed": {"n": 25, "win_rate": 0.35, "avg_win": 300.0, "avg_loss": 600.0}}
    (s,) = tuning.suggest(CFG, stats)
    assert (s.key, s.suggested) == ("max_risk_per_trade_pct", 0.25)


def test_no_risk_suggestion_when_already_at_or_below_quarter_percent():
    cfg = tuning.apply_overrides(CFG, {"max_risk_per_trade_pct": "0.25"})
    stats = {"closed": {"n": 25, "win_rate": 0.2, "avg_win": 100.0, "avg_loss": 900.0}}
    assert tuning.suggest(cfg, stats) == []
