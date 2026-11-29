"""Watchlist in der Datenbank – in der App bearbeitbar, Teil der Sicherung."""
from __future__ import annotations

import sqlite3

GROUPS = ["Aktien DE", "Aktien US", "ETFs", "Gold & Rohstoffe", "Sonstige"]


def normalize(symbol: str) -> str:
    return symbol.strip().upper()


def load(con: sqlite3.Connection) -> list[dict]:
    rows = con.execute("SELECT symbol, name, grp FROM watchlist ORDER BY pos, symbol").fetchall()
    return [dict(r) for r in rows]


def contains(con: sqlite3.Connection, symbol: str) -> bool:
    return con.execute("SELECT 1 FROM watchlist WHERE symbol=?", (normalize(symbol),)).fetchone() is not None


def add(con: sqlite3.Connection, symbol: str, name: str = "", grp: str = "Sonstige") -> None:
    sym = normalize(symbol)
    if not sym:
        raise ValueError("Bitte ein Symbol angeben.")
    if contains(con, sym):
        raise ValueError(f"„{sym}“ ist schon in der Watchlist.")
    if grp not in GROUPS:
        grp = "Sonstige"
    pos = con.execute("SELECT COALESCE(MAX(pos), 0) + 1 FROM watchlist").fetchone()[0]
    con.execute("INSERT INTO watchlist VALUES (?,?,?,?)", (sym, name.strip() or sym, grp, pos))
    con.commit()


def remove(con: sqlite3.Connection, symbol: str) -> None:
    con.execute("DELETE FROM watchlist WHERE symbol=?", (normalize(symbol),))
    con.commit()


def seed_from_config(con: sqlite3.Connection, cfg: dict) -> int:
    """Befüllt die Watchlist beim allerersten Start aus config/watchlist.yaml."""
    if con.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0]:
        return 0
    n = 0
    for s in cfg.get("symbols", []):
        try:
            add(con, s["symbol"], s.get("name", ""), s.get("group", "Sonstige"))
            n += 1
        except ValueError:
            pass
    return n
