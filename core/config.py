"""Lädt die Watchlist- und Strategie-Konfiguration."""
from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config" / "watchlist.yaml"
DATA_DIR = ROOT / "data"


def load_config(path: Path = CONFIG_FILE) -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    cfg.setdefault("symbols", [])
    cfg.setdefault("signal", {})
    cfg["signal"].setdefault("long_threshold", 2.5)
    cfg["signal"].setdefault("short_threshold", -2.5)
    cfg["signal"].setdefault("long_exit", 0.0)
    cfg["signal"].setdefault("short_exit", 0.0)
    cfg.setdefault("strategies", [])
    return cfg
