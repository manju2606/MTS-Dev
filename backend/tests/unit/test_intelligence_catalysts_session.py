from datetime import UTC, datetime, time, timedelta

from app.domain.services.intelligence import catalysts as C
from app.domain.services.intelligence import session as S

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)


def test_no_feed_claims_nothing():
    out = C.catalyst_view(None, "RELIANCE", NOW)
    assert out["status"] == "no_feed"
    assert out["catalysts"] == []
    assert out["authorizes_trade"] is False


def test_events_are_filtered_by_symbol_and_aged():
    events = [
        C.CorporateEvent("RELIANCE", "RESULTS", NOW - timedelta(hours=2), "exchange", "POSITIVE"),
        C.CorporateEvent("RELIANCE", "DIVIDEND", NOW - timedelta(days=3), "exchange"),
        C.CorporateEvent("TCS", "BONUS", NOW - timedelta(hours=1), "exchange"),
    ]
    out = C.catalyst_view(events, "reliance", NOW)
    kinds = [(r["kind"], r["freshness"]) for r in out["catalysts"]]
    assert kinds == [("RESULTS", "FRESH"), ("DIVIDEND", "STALE")]
    assert out["catalyst_weight"] == 0.8
    assert out["authorizes_trade"] is False


def test_future_dated_event_is_flagged():
    ev = C.CorporateEvent("INFY", "BOARD_MEETING", NOW + timedelta(hours=5), "exchange")
    assert C.freshness(ev, NOW) == "FUTURE"


def test_session_phases_follow_the_windows():
    assert S.session_phase(time(9, 0)) == "PRE_OPEN_ORDER_COLLECTION"
    assert S.session_phase(time(9, 15)) == "OPENING_RANGE"
    assert S.session_phase(time(11, 0)) == "MORNING_SESSION"
    assert S.session_phase(time(15, 20)) == "ENTRY_CUTOFF_TO_CLOSE"
    assert S.session_phase(time(15, 35)) == "CLOSING_SESSION"
    assert S.session_phase(time(20, 0)) == "POST_CLOSE"


def test_gap_classification():
    assert S.opening_gap(100, 100.2)["type"] == "FLAT"
    assert S.opening_gap(100, 101)["type"] == "GAP_UP"
    down = S.opening_gap(100, 97.5)
    assert down["type"] == "GAP_DOWN" and down["large"] is True
    assert S.opening_gap(0, 100)["status"] == "invalid_prev_close"
