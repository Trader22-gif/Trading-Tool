"""Protokoll aller Analysen: wann, welcher Kurs, welches Signal, warum."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime

import pandas as pd

from .explain import Explanation
from .signals import Analysis


def log_analysis(con: sqlite3.Connection, a: Analysis, ex: Explanation, source: str) -> int:
    reasons = [{"regel": r.name, "richtung": "steigend" if d > 0 else "fallend",
                "gewicht": r.weight} for r, d in a.hits]
    cur = con.execute(
        "INSERT INTO analyses (created_at, symbol, data_date, source, close, signal, score, "
        "reasons, explanation) VALUES (?,?,?,?,?,?,?,?,?)",
        (datetime.now().isoformat(timespec="seconds"), a.symbol, str(a.date.date()), source,
         a.close, a.signal, a.score, json.dumps(reasons, ensure_ascii=False), ex.as_text()))
    con.commit()
    return cur.lastrowid


def entries(con: sqlite3.Connection, symbol: str | None = None) -> pd.DataFrame:
    q, args = "SELECT * FROM analyses", ()
    if symbol:
        q, args = q + " WHERE symbol=?", (symbol,)
    return pd.read_sql_query(q + " ORDER BY id DESC", con, params=args)


def evaluate(df: pd.DataFrame, current: dict[str, float]) -> pd.DataFrame:
    """Vergleicht protokollierte Signale mit der Kursentwicklung seitdem."""
    if df.empty:
        return df
    out = df.copy()
    out["kurs_jetzt"] = out["symbol"].map(current)
    out["veraenderung_%"] = (out["kurs_jetzt"] / out["close"] - 1) * 100

    def hit(row):
        if pd.isna(row["kurs_jetzt"]) or row["signal"] == "NEUTRAL":
            return None
        up = row["kurs_jetzt"] > row["close"]
        return up if row["signal"] == "LONG" else not up

    out["richtig"] = out.apply(hit, axis=1)
    return out
