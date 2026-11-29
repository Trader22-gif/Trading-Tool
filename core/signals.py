"""Regelwerk: leitet aus Indikatoren Long-/Short-/Neutral-Signale ab.

Jede Regel liefert pro Handelstag +1 (spricht für steigende Kurse),
-1 (spricht für fallende Kurse) oder 0. Gewichtet summiert ergibt das
den Score; Schwellen aus der Konfiguration machen daraus das Signal.
"""
from __future__ import annotations

import operator
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

LONG, SHORT, NEUTRAL = "LONG", "SHORT", "NEUTRAL"


@dataclass(frozen=True)
class Rule:
    key: str
    name: str
    weight: float


BUILTIN_RULES = [
    Rule("trend200", "Kurs vs. 200-Tage-Linie", 1.0),
    Rule("ma_alignment", "Ausrichtung der Durchschnitte (20/50/200)", 1.0),
    Rule("cross50_200", "Golden Cross / Death Cross", 2.0),
    Rule("rsi", "RSI überkauft/überverkauft", 1.0),
    Rule("macd_cross", "MACD-Kreuzung", 1.5),
    Rule("bollinger", "Bollinger-Bänder", 1.0),
    Rule("breakout", "Ausbruch aus 20-Tage-Spanne", 1.5),
]


def _crossed(a: pd.Series, b: pd.Series, lookback: int) -> pd.Series:
    """+1 wenn a in den letzten `lookback` Tagen über b gekreuzt ist, -1 bei Kreuzung nach unten."""
    diff = np.sign(a - b)
    change = diff.diff()
    up = (change > 0).astype(int).rolling(lookback, min_periods=1).max()
    down = (change < 0).astype(int).rolling(lookback, min_periods=1).max()
    out = up - down
    # gilt nur, solange die Kreuzung noch Bestand hat
    return out.where(np.sign(out) == diff, 0).fillna(0)


def builtin_rule_votes(ind: pd.DataFrame) -> pd.DataFrame:
    c = ind["close"]
    v = pd.DataFrame(index=ind.index)
    v["trend200"] = np.sign(c - ind["sma200"]).fillna(0)
    up_align = (ind["sma20"] > ind["sma50"]) & (ind["sma50"] > ind["sma200"])
    dn_align = (ind["sma20"] < ind["sma50"]) & (ind["sma50"] < ind["sma200"])
    v["ma_alignment"] = up_align.astype(int) - dn_align.astype(int)
    v["cross50_200"] = _crossed(ind["sma50"], ind["sma200"], 10)
    v["rsi"] = (ind["rsi"] < 30).astype(int) - (ind["rsi"] > 70).astype(int)
    v["macd_cross"] = _crossed(ind["macd"], ind["macd_signal"], 3)
    v["bollinger"] = (c < ind["bb_lower"]).astype(int) - (c > ind["bb_upper"]).astype(int)
    v["breakout"] = (c > ind["high20"]).astype(int) - (c < ind["low20"]).astype(int)
    return v.fillna(0).astype(float)


_OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}


def strategy_votes(ind: pd.DataFrame, strategies: list[dict]) -> tuple[pd.DataFrame, list[Rule]]:
    """Wertet eigene Strategien aus der Konfiguration aus (keine freie Code-Ausführung)."""
    v = pd.DataFrame(index=ind.index)
    rules: list[Rule] = []
    for i, s in enumerate(strategies):
        key = f"strategy_{i}"
        mask = pd.Series(True, index=ind.index)
        for left, op, right in s.get("conditions", []):
            if op not in _OPS:
                raise ValueError(f"Unbekannter Operator '{op}' in Strategie '{s.get('name')}'")
            if left not in ind.columns:
                raise ValueError(f"Unbekannter Wert '{left}' in Strategie '{s.get('name')}'")
            rhs = ind[right] if isinstance(right, str) else float(right)
            if isinstance(right, str) and right not in ind.columns:
                raise ValueError(f"Unbekannter Wert '{right}' in Strategie '{s.get('name')}'")
            mask &= _OPS[op](ind[left], rhs).fillna(False)
        sign = 1 if s.get("direction", "long").lower() == "long" else -1
        v[key] = mask.astype(float) * sign
        rules.append(Rule(key, s.get("name", key), float(s.get("weight", 1))))
    return v, rules


@dataclass
class Analysis:
    symbol: str
    date: pd.Timestamp
    close: float
    signal: str
    score: float
    max_score: float
    hits: list[tuple[Rule, int]]  # (Regel, Richtung) der aktiven Regeln
    values: dict = field(default_factory=dict)

    @property
    def strength(self) -> float:
        return abs(self.score) / self.max_score if self.max_score else 0.0

    @property
    def bull_points(self) -> float:
        return sum(r.weight for r, d in self.hits if d > 0)

    @property
    def bear_points(self) -> float:
        return sum(r.weight for r, d in self.hits if d < 0)

    @property
    def conflicting(self) -> bool:
        return self.bull_points >= 1.5 and self.bear_points >= 1.5


def score_series(ind: pd.DataFrame, cfg: dict):
    votes = builtin_rule_votes(ind)
    sv, srules = strategy_votes(ind, cfg.get("strategies", []))
    votes = pd.concat([votes, sv], axis=1)
    rules = BUILTIN_RULES + srules
    weights = pd.Series({r.key: r.weight for r in rules})
    score = (votes[weights.index] * weights).sum(axis=1)
    # Ohne 200-Tage-Linie ist die Analyse zu dünn
    score[ind["sma200"].isna()] = np.nan
    return votes, score, rules


def classify(score: float, cfg: dict) -> str:
    sig = cfg.get("signal", {})
    if score >= sig.get("long_threshold", 2.5):
        return LONG
    if score <= sig.get("short_threshold", -2.5):
        return SHORT
    return NEUTRAL


def signal_series(score: pd.Series, cfg: dict) -> pd.Series:
    return score.map(lambda s: classify(s, cfg) if pd.notna(s) else None)


def analyze(symbol: str, ind: pd.DataFrame, cfg: dict) -> Analysis:
    votes, score, rules = score_series(ind, cfg)
    valid = score.dropna()
    if valid.empty:
        raise ValueError("Zu wenig Kurshistorie (mindestens 200 Handelstage nötig).")
    date = valid.index[-1]
    s = float(valid.iloc[-1])
    row = votes.loc[date]
    hits = [(r, int(row[r.key])) for r in rules if row[r.key] != 0]
    keys = ["close", "sma20", "sma50", "sma200", "rsi", "macd", "macd_signal",
            "bb_upper", "bb_lower", "atr", "high20", "low20", "support", "resistance"]
    values = {k: float(ind.loc[date, k]) for k in keys if pd.notna(ind.loc[date, k])}
    return Analysis(
        symbol=symbol, date=date, close=values["close"], signal=classify(s, cfg), score=s,
        max_score=sum(r.weight for r in rules), hits=hits, values=values,
    )
