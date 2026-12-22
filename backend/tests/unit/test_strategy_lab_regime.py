from datetime import date, datetime

from app.domain.models.strategy_lab import TradeRecord
from app.domain.services.strategy_lab.regime_breakdown import UNKNOWN, breakdown_by_regime


def _trade(day: date, pnl: float) -> TradeRecord:
    ts = datetime(day.year, day.month, day.day, 10, 0)
    return TradeRecord(
        entry_time=ts,
        exit_time=ts,
        signal="BUY",
        entry_price=100.0,
        exit_price=100.0,
        quantity=1,
        pnl=pnl,
        pnl_pct=0.0,
        exit_reason="target",
    )


def test_trades_are_grouped_by_the_regime_on_their_entry_day():
    d1, d2, d3 = date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)
    regimes = {d1: "strong_bullish", d2: "sideways", d3: "sideways"}
    trades = [_trade(d1, 100), _trade(d2, -50), _trade(d3, 30)]
    out = breakdown_by_regime(trades, regimes)
    assert out["by_regime"]["strong_bullish"]["net_pnl"] == 100
    assert out["by_regime"]["sideways"]["trades"] == 2
    assert out["by_regime"]["sideways"]["win_rate_pct"] == 50.0
    assert out["by_regime"]["sideways"]["profit_factor"] == 0.6


def test_days_without_a_regime_are_unknown_and_coverage_is_reported():
    d1, d2 = date(2026, 1, 5), date(2026, 1, 6)
    out = breakdown_by_regime([_trade(d1, 10), _trade(d2, -20)], {d1: "uncertain"})
    assert out["by_regime"][UNKNOWN]["trades"] == 1
    assert out["regime_coverage_pct"] == 50.0


def test_profit_factor_is_none_without_losses():
    d1 = date(2026, 1, 5)
    out = breakdown_by_regime([_trade(d1, 10), _trade(d1, 5)], {d1: "weak_bullish"})
    assert out["by_regime"]["weak_bullish"]["profit_factor"] is None
    assert out["by_regime"]["weak_bullish"]["expectancy"] == 7.5


def test_empty_backtest_gives_no_coverage_figure():
    out = breakdown_by_regime([], {})
    assert out["total_trades"] == 0
    assert out["regime_coverage_pct"] is None
