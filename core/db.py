"""Lokale SQLite-Datenbank (eine Datei im Ordner data/)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .config import DATA_DIR

DB_FILE = DATA_DIR / "trading_tool.sqlite"

SCHEMA = """
CREATE TABLE IF NOT EXISTS account (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    start_cash REAL NOT NULL,
    cash REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('LONG','SHORT')),
    qty REAL NOT NULL CHECK (qty > 0),
    entry REAL NOT NULL,
    stop REAL,
    target REAL,
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    exit REAL,
    pnl REAL,
    close_reason TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS watchlist (
    symbol TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    grp TEXT NOT NULL,
    pos INTEGER NOT NULL,
    isin TEXT
);
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    symbol TEXT NOT NULL,
    data_date TEXT NOT NULL,
    source TEXT NOT NULL,
    close REAL NOT NULL,
    signal TEXT NOT NULL,
    score REAL NOT NULL,
    reasons TEXT NOT NULL,
    explanation TEXT NOT NULL
);
"""


def connect(path: Path | str = DB_FILE) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    _migrate(con)
    return con


def _migrate(con: sqlite3.Connection) -> None:
    """Ältere Datenbanken (z.B. in der Online-App) auf den aktuellen Stand bringen."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(watchlist)")}
    if "isin" not in cols:
        con.execute("ALTER TABLE watchlist ADD COLUMN isin TEXT")
        con.commit()
