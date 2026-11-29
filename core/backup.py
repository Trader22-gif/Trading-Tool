"""Sicherung und Wiederherstellung aller Daten (Konto, Positionen, Analysen) als JSON.

Wichtig für Online-Hosting (z.B. Streamlit Cloud), wo die Datenbank bei
Neustarts gelöscht werden kann.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime

TABLES = ["account", "positions", "analyses", "watchlist"]
VERSION = 1


def export_json(con: sqlite3.Connection) -> str:
    data = {"format": "trading-tool-backup", "version": VERSION,
            "created_at": datetime.now().isoformat(timespec="seconds")}
    for t in TABLES:
        data[t] = [dict(r) for r in con.execute(f"SELECT * FROM {t}").fetchall()]
    return json.dumps(data, ensure_ascii=False, indent=1)


def import_json(con: sqlite3.Connection, text: str | bytes) -> dict[str, int]:
    """Ersetzt alle Daten durch den Inhalt der Sicherung. Gibt Anzahl je Tabelle zurück."""
    data = json.loads(text)
    if data.get("format") != "trading-tool-backup":
        raise ValueError("Das ist keine Sicherungsdatei dieses Tools.")
    if data.get("version", 0) > VERSION:
        raise ValueError("Die Sicherung stammt aus einer neueren Version des Tools.")
    counts = {}
    with con:  # alles oder nichts
        for t in TABLES:
            if t not in data:  # ältere Sicherung ohne diese Tabelle: aktuellen Stand behalten
                continue
            cols = [r[1] for r in con.execute(f"PRAGMA table_info({t})")]
            rows = data[t]
            con.execute(f"DELETE FROM {t}")
            for row in rows:
                keys = [k for k in row if k in cols]
                con.execute(f"INSERT INTO {t} ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
                            [row[k] for k in keys])
            counts[t] = len(rows)
    return counts
