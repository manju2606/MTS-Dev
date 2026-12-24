from app.services import agentic_readiness_service as ready


def test_email_names_each_failing_check_when_not_ready():
    checks = [
        ready._check("database", "Database", True, "answering in 4 ms"),
        ready._check("scanner", "Scanner", False, "no run recorded"),
        ready._check("yahoo", "Yahoo price bars", False, "TimeoutError"),
    ]
    failing = [c for c in checks if not c["ok"]]
    html = ready._html({"at": "2026-12-24T10:15", "checks": checks}, failing)

    assert "Not ready for trading" in html
    assert "Scanner, Yahoo price bars" in html
    assert "answering in 4 ms" in html


def test_email_says_ready_when_every_check_passes():
    checks = [ready._check("database", "Database", True, "answering in 4 ms")]
    html = ready._html({"at": "2026-12-24T09:00", "checks": checks}, [])

    assert "Ready for trading" in html
    assert "Not ready" not in html
