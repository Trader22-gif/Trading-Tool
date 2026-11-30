"""Watchlist in der Datenbank – in der App bearbeitbar, Teil der Sicherung."""
from __future__ import annotations

import sqlite3

GROUPS = ["Aktien DE", "Aktien US", "ETFs", "Gold & Rohstoffe", "Sonstige"]


def normalize(symbol: str) -> str:
    return symbol.strip().upper()


def is_valid_isin(isin: str) -> bool:
    """Prüft Aufbau und Prüfziffer einer ISIN (ISO 6166)."""
    isin = (isin or "").strip().upper()
    if len(isin) != 12 or not isin[:2].isalpha() or not isin[2:11].isalnum() or not isin[11].isdigit():
        return False
    digits = "".join(str(int(c, 36)) for c in isin[:11])
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 0:  # von rechts jede zweite Ziffer verdoppeln (beginnend bei der ersten)
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return (10 - total % 10) % 10 == int(isin[11])


def clean_isin(isin: str | None) -> str | None:
    """Leere Eingabe -> None; ungültige ISIN -> ValueError."""
    isin = (isin or "").strip().upper().replace(" ", "")
    if not isin:
        return None
    if not is_valid_isin(isin):
        raise ValueError(f"„{isin}“ ist keine gültige ISIN (12 Zeichen, Prüfziffer stimmt nicht).")
    return isin


def load(con: sqlite3.Connection) -> list[dict]:
    rows = con.execute("SELECT symbol, name, grp, isin FROM watchlist ORDER BY pos, symbol").fetchall()
    return [dict(r) for r in rows]


def contains(con: sqlite3.Connection, symbol: str) -> bool:
    return con.execute("SELECT 1 FROM watchlist WHERE symbol=?", (normalize(symbol),)).fetchone() is not None


def add(con: sqlite3.Connection, symbol: str, name: str = "", grp: str = "Sonstige",
        isin: str | None = None) -> None:
    sym = normalize(symbol)
    isin = clean_isin(isin)
    if not sym:
        raise ValueError("Bitte ein Symbol angeben.")
    if contains(con, sym):
        raise ValueError(f"„{sym}“ ist schon in der Watchlist.")
    if grp not in GROUPS:
        grp = "Sonstige"
    pos = con.execute("SELECT COALESCE(MAX(pos), 0) + 1 FROM watchlist").fetchone()[0]
    con.execute("INSERT INTO watchlist (symbol, name, grp, pos, isin) VALUES (?,?,?,?,?)",
                (sym, name.strip() or sym, grp, pos, isin))
    con.commit()


def set_isin(con: sqlite3.Connection, symbol: str, isin: str | None) -> None:
    con.execute("UPDATE watchlist SET isin=? WHERE symbol=?", (clean_isin(isin), normalize(symbol)))
    con.commit()


def fill_isins_from_config(con: sqlite3.Connection, cfg: dict) -> int:
    """Ergänzt fehlende ISINs aus der Konfiguration; vorhandene ISINs bleiben unangetastet."""
    n = 0
    for s in cfg.get("symbols", []):
        isin = s.get("isin")
        if isin and is_valid_isin(isin):
            cur = con.execute("UPDATE watchlist SET isin=? WHERE symbol=? AND (isin IS NULL OR isin='')",
                              (isin.upper(), normalize(s["symbol"])))
            n += cur.rowcount
    con.commit()
    return n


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
            add(con, s["symbol"], s.get("name", ""), s.get("group", "Sonstige"), s.get("isin"))
            n += 1
        except ValueError:
            pass
    return n


def order_note(entry: dict) -> str | None:
    """Hinweis, falls der Wert so nicht direkt bei einer deutschen Bank zu kaufen ist."""
    sym = entry.get("symbol", "")
    isin = entry.get("isin") or ""
    if sym.endswith("=F"):
        return ("Das ist ein Terminkontrakt (Future) ohne ISIN – für Privatanleger nicht direkt kaufbar. "
                "Zum Kaufen z.B. ein ETC nutzen (Gold: Xetra-Gold, ISIN DE000A0S9GB0).")
    if isin.startswith("US") and entry.get("grp") == "ETFs":
        return ("US-ETF: für Privatanleger in der EU meist nicht kaufbar (kein Basisinformationsblatt). "
                "Alternative z.B. iShares Core S&P 500 UCITS ETF, ISIN IE00B5BMR087.")
    if not isin:
        return "Keine ISIN hinterlegt – bitte auf der Seite „Watchlist“ ergänzen."
    return None
