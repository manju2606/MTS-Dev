from datetime import date

from app.domain.services.agentic_paper.calendar import is_trading_day
from app.services.agentic_notifications import BANNER, render_report, render_trade_email


def test_trade_email_has_banner_and_every_spec_field():
    body = render_trade_email({"Stock": "TCS", "Direction": "BUY", "Entry": 2500})
    assert BANNER in body
    for label in [
        "Stock",
        "Direction",
        "AI Score",
        "Probability UP",
        "Probability DOWN",
        "Expected Upside",
        "Expected Downside",
        "Entry",
        "Stop Loss",
        "Target 1",
        "Target 2",
        "Quantity",
        "Investment",
        "Risk",
        "Capital Remaining",
        "Prediction Horizon",
        "Timestamp",
        "Model Version",
    ]:
        assert label in body


def test_missing_fields_are_dashes_not_invented_numbers():
    body = render_trade_email({"Stock": "TCS"})
    assert "Probability UP" in body and "—" in body


def test_escapes_html_in_fields():
    body = render_trade_email({"Stock": "<script>x</script>"})
    assert "<script>" not in body and "&lt;script&gt;" in body


def test_report_is_labelled_realized_only():
    subject, body = render_report("daily", {"period": "2026-12-22 to 2026-12-22", "net_pnl": 120.0})
    assert "Daily" in subject or "daily" in subject
    assert BANNER in body and "Realized P&amp;L only" in body


def test_nse_calendar_skips_weekends_and_holidays():
    assert not is_trading_day(date(2026, 12, 26))  # Saturday
    assert not is_trading_day(date(2026, 12, 25))  # Christmas
    assert is_trading_day(date(2026, 12, 22))  # Tuesday
