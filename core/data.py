"""Kursdaten: Yahoo Finance (nur lesend) mit Demo-Daten als Rückfall.

Dieses Modul ruft ausschließlich historische Kurse ab. Es gibt keine
Verbindung zu einem Broker und keine Möglichkeit, Orders zu senden.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np
import pandas as pd

COLUMNS = ["Open", "High", "Low", "Close", "Volume"]


@dataclass
class PriceData:
    symbol: str
    df: pd.DataFrame
    source: str  # "yahoo" oder "demo"

    @property
    def is_demo(self) -> bool:
        return self.source == "demo"


def fetch_yahoo(symbol: str, period: str = "2y", interval: str = "1d") -> pd.DataFrame:
    import yfinance as yf

    df = yf.Ticker(symbol).history(period=period, interval=interval, auto_adjust=False)
    if df is None or df.empty:
        raise ValueError(f"Keine Daten von Yahoo Finance für {symbol}")
    df = df[COLUMNS].dropna(subset=["Close"])
    if getattr(df.index, "tz", None) is not None:
        df.index = df.index.tz_localize(None)
    return df


def demo_data(symbol: str, days: int = 500, start_price: float | None = None) -> pd.DataFrame:
    """Reproduzierbarer Zufallsverlauf, damit das Tool auch offline testbar ist."""
    seed = int(hashlib.sha256(symbol.encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    price = start_price or float(rng.uniform(50, 400))
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    drift = rng.normal(0.0003, 0.0004)
    rets = rng.normal(drift, 0.017, days)
    # ein paar Trendphasen, damit Signale entstehen
    rets += np.sin(np.linspace(0, rng.uniform(3, 8), days)) * 0.002
    close = price * np.exp(np.cumsum(rets))
    open_ = np.concatenate([[close[0]], close[:-1]]) * (1 + rng.normal(0, 0.003, days))
    spread = np.abs(rng.normal(0, 0.01, days)) * close
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    vol = rng.integers(1_000_000, 10_000_000, days)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx
    )


def load_prices(symbol: str, period: str = "2y", allow_demo: bool = True) -> PriceData:
    try:
        return PriceData(symbol, fetch_yahoo(symbol, period), "yahoo")
    except Exception:
        if not allow_demo:
            raise
        days = {"6mo": 130, "1y": 260, "2y": 500, "5y": 1260}.get(period, 500)
        return PriceData(symbol, demo_data(symbol, days), "demo")
