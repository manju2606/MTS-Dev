from datetime import datetime, timedelta
from uuid import uuid4

from app.domain.models.ai_signal import AISignal
from app.domain.services.trade_gate import MIN_AI_CONFIDENCE, check_order_gate

NOW = datetime(2026, 12, 28, 10, 0)


def _ai(signal="BUY", confidence=0.8, age=timedelta(minutes=10)):
    return AISignal(
        user_id=uuid4(),
        symbol="DRREDDY.NS",
        signal=signal,
        confidence=confidence,
        entry_price=1359.3,
        stop_loss=1330.0,
        target=1400.0,
        risk_reward_ratio=1.4,
        holding_period="intraday",
        explanation="test",
        engine="test",
        created_at=NOW - age,
    )


def _gate(latest, **kw):
    args = dict(
        signal="BUY",
        price=1359.3,
        stop_loss=1330.0,
        target=1400.0,
        latest_ai=latest,
        now=NOW,
        override=False,
    )
    args.update(kw)
    return check_order_gate(**args)


def test_good_trade_passes():
    assert _gate(_ai()).passed


def test_missing_stop_or_target_or_price_is_blocked():
    assert not _gate(_ai(), stop_loss=None).passed
    assert not _gate(_ai(), target=None).passed
    assert not _gate(_ai(), price=None).passed


def test_no_ai_signal_is_blocked():
    result = _gate(None)
    assert not result.passed
    assert any("No AI signal" in r for r in result.reasons)


def test_opposite_direction_is_blocked():
    result = _gate(_ai(signal="SELL"))
    assert not result.passed
    assert any("AI signal is SELL" in r for r in result.reasons)


def test_low_confidence_is_blocked():
    result = _gate(_ai(confidence=MIN_AI_CONFIDENCE - 0.01))
    assert not result.passed
    assert any("confidence" in r for r in result.reasons)


def test_stale_signal_is_blocked():
    result = _gate(_ai(age=timedelta(hours=3)))
    assert not result.passed
    assert any("old" in r for r in result.reasons)


def test_override_skips_ai_checks_only():
    # No AI signal at all, but an override is given: the AI checks are skipped.
    assert _gate(None, override=True).passed
    # Levels are still required even with an override.
    assert not _gate(None, override=True, stop_loss=None).passed


def test_reasons_accumulate():
    result = _gate(_ai(signal="SELL", confidence=0.1, age=timedelta(hours=5)))
    assert not result.passed
    assert len(result.reasons) == 3
