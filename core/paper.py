"""Papertrading: simuliertes Konto mit virtuellem Geld.

Alles hier passiert ausschließlich in der lokalen SQLite-Datei.
Es gibt KEINE Netzwerkverbindung und KEINE Anbindung an einen Broker.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime

DEFAULT_CASH = 10_000.0


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class PaperAccount:
    def __init__(self, con: sqlite3.Connection, start_cash: float = DEFAULT_CASH):
        self.con = con
        if con.execute("SELECT 1 FROM account WHERE id=1").fetchone() is None:
            con.execute("INSERT INTO account VALUES (1, ?, ?)", (start_cash, start_cash))
            con.commit()

    # --- Konto -----------------------------------------------------------
    @property
    def cash(self) -> float:
        return self.con.execute("SELECT cash FROM account WHERE id=1").fetchone()[0]

    @property
    def start_cash(self) -> float:
        return self.con.execute("SELECT start_cash FROM account WHERE id=1").fetchone()[0]

    def reset(self, start_cash: float = DEFAULT_CASH) -> None:
        self.con.execute("DELETE FROM positions")
        self.con.execute("UPDATE account SET start_cash=?, cash=? WHERE id=1",
                         (start_cash, start_cash))
        self.con.commit()

    # --- Positionen ------------------------------------------------------
    def open(self, symbol: str, side: str, qty: float, price: float,
             stop: float | None = None, target: float | None = None, note: str = "") -> int:
        side = side.upper()
        if side not in ("LONG", "SHORT"):
            raise ValueError("side muss LONG oder SHORT sein")
        if qty <= 0 or price <= 0:
            raise ValueError("Menge und Preis müssen positiv sein")
        cost = qty * price  # Long: Kaufpreis, Short: hinterlegte Sicherheit
        if cost > self.cash + 1e-9:
            raise ValueError(f"Nicht genug virtuelles Guthaben ({self.cash:.2f} verfügbar)")
        cur = self.con.execute(
            "INSERT INTO positions (symbol, side, qty, entry, stop, target, opened_at, note) "
            "VALUES (?,?,?,?,?,?,?,?)", (symbol, side, qty, price, stop, target, _now(), note))
        self.con.execute("UPDATE account SET cash = cash - ? WHERE id=1", (cost,))
        self.con.commit()
        return cur.lastrowid

    @staticmethod
    def pnl(side: str, qty: float, entry: float, price: float) -> float:
        return (price - entry) * qty if side == "LONG" else (entry - price) * qty

    def close(self, pos_id: int, price: float, reason: str = "manuell") -> float:
        p = self.con.execute("SELECT * FROM positions WHERE id=? AND closed_at IS NULL",
                             (pos_id,)).fetchone()
        if p is None:
            raise ValueError(f"Offene Position {pos_id} nicht gefunden")
        pnl = self.pnl(p["side"], p["qty"], p["entry"], price)
        self.con.execute(
            "UPDATE positions SET closed_at=?, exit=?, pnl=?, close_reason=? WHERE id=?",
            (_now(), price, pnl, reason, pos_id))
        self.con.execute("UPDATE account SET cash = cash + ? WHERE id=1",
                         (p["qty"] * p["entry"] + pnl,))
        self.con.commit()
        return pnl

    def open_positions(self) -> list[sqlite3.Row]:
        return self.con.execute(
            "SELECT * FROM positions WHERE closed_at IS NULL ORDER BY id").fetchall()

    def closed_positions(self) -> list[sqlite3.Row]:
        return self.con.execute(
            "SELECT * FROM positions WHERE closed_at IS NOT NULL ORDER BY closed_at DESC").fetchall()

    def check_stops(self, prices: dict[str, float]) -> list[tuple[int, str, float]]:
        """Schließt Positionen, deren Stop-Loss oder Ziel erreicht ist (simuliert)."""
        done = []
        for p in self.open_positions():
            price = prices.get(p["symbol"])
            if price is None:
                continue
            long = p["side"] == "LONG"
            if p["stop"] and (price <= p["stop"] if long else price >= p["stop"]):
                done.append((p["id"], "Stop-Loss", self.close(p["id"], price, "Stop-Loss")))
            elif p["target"] and (price >= p["target"] if long else price <= p["target"]):
                done.append((p["id"], "Ziel", self.close(p["id"], price, "Ziel erreicht")))
        return done

    def equity(self, prices: dict[str, float]) -> float:
        total = self.cash
        for p in self.open_positions():
            price = prices.get(p["symbol"], p["entry"])
            total += p["qty"] * p["entry"] + self.pnl(p["side"], p["qty"], p["entry"], price)
        return total
