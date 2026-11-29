"""Sperre gegen echten Handel – absolutes Projekt-Verbot.

Dieses Tool darf NIEMALS echte Orders ausführen. Diese Datei:
  * listet bekannte Broker-/Börsen-Handelsbibliotheken,
  * verhindert den App-Start, wenn eine davon installiert ist.
Der Test tests/test_no_live_trading.py prüft zusätzlich den gesamten Quellcode.
"""
from __future__ import annotations

import importlib.util

# Python-Modulnamen von Bibliotheken, mit denen man echte Orders senden kann
BANNED_MODULES = [
    "alpaca", "alpaca_trade_api", "ib_insync", "ib_async", "ibapi", "ccxt",
    "oandapyV20", "tradier", "robin_stocks", "td", "tda", "schwab", "etrade",
    "degiro", "degiroapi", "tastytrade", "tastyworks", "binance", "kraken",
    "coinbase", "MetaTrader5", "fxcmpy", "saxo_openapi", "trading212",
    "ig_trading", "trading_ig", "lemon", "lemon_markets", "zipline_live",
    "freqtrade", "backtrader_ib", "webull", "kiteconnect", "upstox",
]

# Paketnamen, die nie in requirements.txt stehen dürfen
BANNED_PACKAGES = [
    "alpaca-py", "alpaca-trade-api", "ib-insync", "ib_insync", "ib-async", "ibapi", "ccxt",
    "oandapyv20", "robin-stocks", "tda-api", "schwab-py", "degiro-connector",
    "tastytrade", "python-binance", "binance-connector", "krakenex", "coinbase",
    "coinbase-advanced-py", "metatrader5", "fxcmpy", "saxo-openapi", "trading-ig",
    "lemon", "freqtrade", "webull", "kiteconnect", "upstox-python-sdk",
]


class LiveTradingForbidden(RuntimeError):
    pass


def installed_banned_modules() -> list[str]:
    found = []
    for m in BANNED_MODULES:
        try:
            if importlib.util.find_spec(m) is not None:
                found.append(m)
        except (ImportError, ValueError):
            pass
    return found


def assert_no_live_trading() -> None:
    found = installed_banned_modules()
    if found:
        raise LiveTradingForbidden(
            "Echter Handel ist in diesem Tool verboten. Folgende Broker-Bibliotheken sind "
            f"installiert und müssen entfernt werden: {', '.join(found)}")
