import numpy as np
import pandas as pd

from core.data import demo_data
from core.indicators import add_indicators, rsi, sma


def test_sma_simple():
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    assert sma(s, 3).tolist()[2:] == [2.0, 3.0, 4.0]


def test_rsi_bounds_and_extremes():
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert rsi(up).dropna().iloc[-1] == 100.0
    down = pd.Series(np.arange(60, 1, -1, dtype=float))
    assert rsi(down).dropna().iloc[-1] < 1
    r = rsi(demo_data("X")["Close"]).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_add_indicators_columns():
    ind = add_indicators(demo_data("AAPL"))
    for col in ["sma20", "sma50", "sma200", "rsi", "macd", "macd_signal", "bb_upper",
                "bb_lower", "atr", "high20", "low20", "support", "resistance"]:
        assert col in ind
    assert ind["sma200"].notna().sum() > 200
    assert (ind["atr"].dropna() > 0).all()


def test_demo_data_reproducible():
    a, b = demo_data("SPY"), demo_data("SPY")
    assert np.allclose(a["Close"].values, b["Close"].values)
    assert (a["High"] >= a[["Open", "Close"]].max(axis=1)).all()
