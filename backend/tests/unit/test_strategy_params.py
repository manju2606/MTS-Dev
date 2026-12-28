import pytest

from app.domain.services.intraday import signals as S


def _rising(n=40):
    bars, p = [], 100.0
    for i in range(n):
        p *= 1.0005 * (1.0 + 0.001 * (-1) ** i)
        bars.append(S.Bar(p * 0.999, p * 1.001, p * 0.998, p, 1000.0))
    return bars


@pytest.fixture(autouse=True)
def _restore_params():
    saved = dict(S.STRATEGY_PARAMS)
    yield
    S.STRATEGY_PARAMS.clear()
    S.STRATEGY_PARAMS.update(saved)


def test_every_strategy_starts_with_the_default_levels():
    for name in S.STRATEGIES:
        assert S.STRATEGY_PARAMS[name] == S.StrategyParams()


def test_a_changed_strategy_gets_its_own_target():
    bars = _rising()
    base = S._signal("ema_crossover", "BUY", bars, {})
    S.set_strategy_params("ema_crossover", S.StrategyParams(stop_atr=1.0, target_atr=4.0))
    wider = S._signal("ema_crossover", "BUY", bars, {})
    assert base is not None and wider is not None
    assert wider.target > base.target
    assert wider.stop == base.stop  # the other strategies' defaults are untouched


def test_bad_parameters_are_refused():
    with pytest.raises(ValueError):
        S.set_strategy_params("ema_crossover", S.StrategyParams(stop_atr=0))
    with pytest.raises(ValueError):
        S.set_strategy_params("not_a_strategy", S.StrategyParams())
