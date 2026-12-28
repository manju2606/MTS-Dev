from datetime import datetime

from app.domain.services.analytics.winrate import (
    MIN_RELIABLE,
    ClosedTrade,
    time_bucket,
    win_rate_report,
)


def _t(strategy, pnl, reason="target", when=datetime(2026, 12, 23, 10, 0)):
    return ClosedTrade(strategy, pnl, reason, when)


def test_win_rate_expectancy_and_profit_factor():
    trades = [_t("INTRADAY", 100), _t("INTRADAY", -50), _t("INTRADAY", 100), _t("INTRADAY", -50)]
    o = win_rate_report(trades)["overall"]
    assert o["trades"] == 4 and o["wins"] == 2
    assert o["win_rate_pct"] == 50.0
    assert o["expectancy"] == 25.0
    assert o["profit_factor"] == 2.0


def test_small_groups_are_flagged_as_not_reliable():
    out = win_rate_report([_t("INTRADAY", 10)] * 3)
    assert out["by_strategy"]["INTRADAY"]["reliable"] is False
    many = win_rate_report([_t("SWING", 10)] * MIN_RELIABLE)
    assert many["by_strategy"]["SWING"]["reliable"] is True


def test_groups_by_strategy_exit_and_time_of_day():
    trades = [
        _t("INTRADAY", 100, "target", datetime(2026, 12, 23, 9, 20)),
        _t("SWING", -40, "stop", datetime(2026, 12, 23, 13, 0)),
    ]
    out = win_rate_report(trades)
    assert set(out["by_strategy"]) == {"INTRADAY", "SWING"}
    assert set(out["by_exit_reason"]) == {"target", "stop"}
    assert "open (09:15-09:30)" in out["by_time_of_day"]
    assert "midday (11:30-14:00)" in out["by_time_of_day"]


def test_no_trades_gives_no_rates():
    out = win_rate_report([])
    assert out["overall"]["win_rate_pct"] is None
    assert out["overall"]["expectancy"] is None


def test_time_bucket_boundaries():
    assert time_bucket(datetime(2026, 12, 23, 9, 29)) == "open (09:15-09:30)"
    assert time_bucket(datetime(2026, 12, 23, 9, 30)) == "morning (09:30-11:30)"
    assert time_bucket(None) == "unknown"
