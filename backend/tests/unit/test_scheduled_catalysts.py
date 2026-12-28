from datetime import date

from app.domain.services.intelligence import catalysts as C

TODAY = date(2026, 12, 23)


def test_classify_known_actions():
    assert C.classify_action("DIVIDEND", "Dividend - Rs 8") == "DIVIDEND"
    assert C.classify_action("OTHER", "Demerger") == "DEMERGER"
    assert C.classify_action("OTHER", "Something else") == "OTHER"


def test_window_keeps_recent_and_upcoming_only():
    actions = {
        "RELIANCE": [
            {"exDate": "2026-12-20", "actionType": "DIVIDEND", "purpose": "Dividend"},
            {"exDate": "2026-12-01", "actionType": "BONUS", "purpose": "Bonus"},
            {"exDate": "2027-03-01", "actionType": "SPLIT", "purpose": "Split"},
        ]
    }
    out = C.scheduled_events(actions, TODAY)
    assert [e["ex_date"] for e in out] == ["2026-12-20"]
    assert out[0]["timing"] == "RECENT"


def test_upcoming_is_labelled_and_never_authorizes_a_trade():
    out = C.scheduled_events({"TCS": [{"exDate": "2026-12-28", "actionType": "BONUS"}]}, TODAY)
    assert out[0]["timing"] == "UPCOMING" and out[0]["authorizes_trade"] is False


def test_bad_dates_are_skipped():
    assert C.scheduled_events({"X": [{"exDate": "not-a-date"}]}, TODAY) == []
