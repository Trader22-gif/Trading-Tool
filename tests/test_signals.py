import numpy as np
import pandas as pd

from core.config import load_config
from core.data import demo_data
from core.explain import explain
from core.indicators import add_indicators
from core.signals import LONG, SHORT, analyze, score_series, signal_series, strategy_votes

CFG = {"signal": {"long_threshold": 2.5, "short_threshold": -2.5}, "strategies": []}


def trend(direction: int, days: int = 400) -> pd.DataFrame:
    idx = pd.bdate_range("2023-01-02", periods=days)
    close = 100 * np.exp(np.cumsum(np.full(days, 0.004 * direction)))
    close = close * (1 + 0.05 * np.sin(np.arange(days) / 4))
    return pd.DataFrame({"Open": close, "High": close * 1.01, "Low": close * 0.99,
                         "Close": close, "Volume": 1}, index=idx)


def signals(direction):
    _, score, _ = score_series(add_indicators(trend(direction)), CFG)
    return signal_series(score, CFG).dropna()


def test_uptrend_gives_long_never_short():
    s = signals(+1)
    assert (s == LONG).sum() > 20 and (s == SHORT).sum() == 0


def test_downtrend_gives_short_never_long():
    s = signals(-1)
    assert (s == SHORT).sum() > 20 and (s == LONG).sum() == 0


def last_with(direction, sig):
    ind = add_indicators(trend(direction))
    _, score, _ = score_series(ind, CFG)
    day = signal_series(score, CFG)[lambda x: x == sig].index[-1]
    return analyze("T", ind.loc[:day], CFG)


def test_explanation_contains_plan_and_disclaimer():
    a = last_with(+1, LONG)
    assert a.signal == LONG and {"trend200", "ma_alignment"} <= {r.key for r, d in a.hits if d > 0}
    ex = explain(a)
    assert ex.plan and ex.plan.stop < ex.plan.entry
    assert "keine Anlageberatung" in ex.as_text()
    s = explain(last_with(-1, SHORT))
    assert s.plan.stop > s.plan.entry and s.plan.target < s.plan.entry


def test_custom_strategy_from_config():
    ind = add_indicators(demo_data("AAPL"))
    cfg = load_config()
    votes, rules = strategy_votes(ind, cfg["strategies"])
    assert len(rules) == len(cfg["strategies"])
    assert set(np.unique(votes.values)) <= {-1.0, 0.0, 1.0}


def test_invalid_strategy_rejected():
    ind = add_indicators(demo_data("AAPL"))
    bad = [{"name": "x", "conditions": [["__import__", ">", 1]]}]
    try:
        strategy_votes(ind, bad)
    except ValueError:
        return
    raise AssertionError("ungültige Strategie wurde akzeptiert")


def test_all_watchlist_symbols_analyse_on_demo_data():
    cfg = load_config()
    for s in cfg["symbols"]:
        a = analyze(s["symbol"], add_indicators(demo_data(s["symbol"])), cfg)
        assert explain(a).headline
