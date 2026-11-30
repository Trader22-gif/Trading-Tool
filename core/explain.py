"""Regelbasierte Erklärungen in Klartext (ohne KI, ohne API-Schlüssel).

Die Schnittstelle `explain(analysis) -> Explanation` ist so gehalten, dass
später ein KI-Modul (z.B. Claude) als Alternative eingesetzt werden kann.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .signals import LONG, NEUTRAL, SHORT, Analysis

DISCLAIMER = (
    "Hinweis: Dies ist eine automatische, technische Auswertung vergangener Kurse – "
    "keine Anlageberatung. Kurse lassen sich nicht sicher vorhersagen; "
    "jede Position kann Verluste bringen."
)


def _f(x: float, nd: int = 2, sign: bool = False) -> str:
    out = f"{x:{'+' if sign else ''},.{nd}f}"
    return out.replace(",", "X").replace(".", ",").replace("X", ".")


# Textbausteine: key -> {+1: Text für steigend, -1: Text für fallend}
TEXTS = {
    "trend200": {
        1: ("Der Kurs ({close}) liegt über der 200-Tage-Linie ({sma200}). Sie zeigt den "
            "langfristigen Trend: Darüber gilt ein Wert als im Aufwärtstrend, Käufer sind "
            "langfristig in der Überzahl."),
        -1: ("Der Kurs ({close}) liegt unter der 200-Tage-Linie ({sma200}). Langfristig "
             "überwiegen die Verkäufer; viele Anleger meiden Werte unterhalb dieser Linie."),
    },
    "ma_alignment": {
        1: ("Die Durchschnitte sind steigend sortiert (20 > 50 > 200 Tage). Kurz-, mittel- "
            "und langfristiger Trend zeigen in dieselbe Richtung – ein stabiler Aufwärtstrend."),
        -1: ("Die Durchschnitte sind fallend sortiert (20 < 50 < 200 Tage). Alle Zeitebenen "
             "zeigen nach unten – ein stabiler Abwärtstrend."),
    },
    "cross50_200": {
        1: ("Golden Cross: Die 50-Tage-Linie hat kürzlich die 200-Tage-Linie von unten "
            "gekreuzt. Das gilt als eines der stärksten Signale für einen beginnenden, "
            "längeren Aufwärtstrend."),
        -1: ("Death Cross: Die 50-Tage-Linie hat kürzlich die 200-Tage-Linie von oben "
             "gekreuzt. Das deutet häufig auf eine längere Schwächephase hin."),
    },
    "rsi": {
        1: ("Der RSI steht bei {rsi} (unter 30 = überverkauft). Der Kurs ist in kurzer Zeit "
            "stark gefallen; oft folgt eine Gegenbewegung nach oben. Achtung: In starken "
            "Abwärtstrends kann ein Wert lange überverkauft bleiben."),
        -1: ("Der RSI steht bei {rsi} (über 70 = überkauft). Der Kurs ist schnell gestiegen; "
             "Gewinnmitnahmen und ein Rücksetzer werden wahrscheinlicher. In starken "
             "Aufwärtstrends kann der RSI aber länger hoch bleiben."),
    },
    "macd_cross": {
        1: ("Der MACD ({macd}) hat seine Signallinie ({macd_signal}) nach oben gekreuzt. "
            "Das Momentum dreht ins Positive – die Kursdynamik nimmt nach oben zu."),
        -1: ("Der MACD ({macd}) hat seine Signallinie ({macd_signal}) nach unten gekreuzt. "
             "Das Momentum dreht ins Negative – die Dynamik nach unten nimmt zu."),
    },
    "bollinger": {
        1: ("Der Kurs liegt unter dem unteren Bollinger-Band ({bb_lower}). Er ist "
            "ungewöhnlich weit vom Durchschnitt nach unten abgewichen; statistisch kehrt "
            "er oft Richtung Mitte zurück."),
        -1: ("Der Kurs liegt über dem oberen Bollinger-Band ({bb_upper}). Die Abweichung "
             "nach oben ist ungewöhnlich groß; häufig folgt eine Beruhigung Richtung Mitte."),
    },
    "breakout": {
        1: ("Ausbruch nach oben: Der Kurs schließt über dem Hoch der letzten 20 Tage "
            "({high20}). Ein überwundener Widerstand zeigt neue Kaufbereitschaft."),
        -1: ("Ausbruch nach unten: Der Kurs schließt unter dem Tief der letzten 20 Tage "
             "({low20}). Eine gebrochene Unterstützung zeigt zunehmenden Verkaufsdruck."),
    },
}


@dataclass
class TradePlan:
    side: str
    entry: float
    stop: float
    target: float

    @property
    def risk(self) -> float:
        return abs(self.entry - self.stop)

    @property
    def reward(self) -> float:
        return abs(self.target - self.entry)

    @property
    def crv(self) -> float:
        return self.reward / self.risk if self.risk else 0.0


@dataclass
class Explanation:
    headline: str
    summary: str
    reasons_up: list[str] = field(default_factory=list)
    reasons_down: list[str] = field(default_factory=list)
    behaviour: list[str] = field(default_factory=list)
    plan: TradePlan | None = None
    disclaimer: str = DISCLAIMER
    hints: list[str] = field(default_factory=list)  # Zusatzinfos (Analysten, Termine …)
    isin: str | None = None

    def as_text(self) -> str:
        parts = [self.headline] + ([f"ISIN: {self.isin}"] if self.isin else []) + ["", self.summary]
        if self.reasons_up:
            parts += ["", "Spricht für steigende Kurse:"] + [f"• {r}" for r in self.reasons_up]
        if self.reasons_down:
            parts += ["", "Spricht für fallende Kurse:"] + [f"• {r}" for r in self.reasons_down]
        parts += ["", "Wie verhalten?"] + [f"• {b}" for b in self.behaviour]
        if self.hints:
            parts += ["", "Weitere Hinweise (Quelle: Yahoo Finance):"] + [f"• {h}" for h in self.hints]
        parts += ["", self.disclaimer]
        return "\n".join(parts)


def _wann(days: int) -> str:
    return "heute" if days == 0 else ("vor 1 Handelstag" if days == 1 else f"vor {days} Handelstagen")


def trade_plan(a: Analysis, side: str, atr_mult: float = 2.0) -> TradePlan:
    v, c = a.values, a.close
    atr = v.get("atr", c * 0.02)
    if side == LONG:
        stop = c - atr_mult * atr
        res = v.get("resistance", c)
        target = res if res > c + atr else c + 3 * atr
    else:
        stop = c + atr_mult * atr
        sup = v.get("support", c)
        target = sup if sup < c - atr else c - 3 * atr
    return TradePlan(side, c, stop, target)


def _rule_text(a: Analysis, key: str, direction: int, name: str) -> str:
    fmt = {k: _f(val) for k, val in a.values.items()}
    if key in TEXTS:
        return TEXTS[key][direction].format(**fmt)
    richtung = "steigende" if direction > 0 else "fallende"
    return f"Eigene Strategie „{name}“ ist erfüllt und spricht für {richtung} Kurse."


def explain(a: Analysis) -> Explanation:
    up = [_rule_text(a, r.key, d, r.name) for r, d in a.hits if d > 0]
    down = [_rule_text(a, r.key, d, r.name) for r, d in a.hits if d < 0]
    pct = round(a.strength * 100)
    v = a.values
    behaviour: list[str] = []
    plan = None

    if a.signal == LONG:
        plan = trade_plan(a, LONG)
        headline = f"{a.symbol}: LONG-Signal – steigende Kurse wahrscheinlicher (Stärke {pct} %)"
        summary = (f"Die Indikatoren sprechen überwiegend für steigende Kurse "
                   f"(Score {_f(a.score, 1, True)}; {_f(a.bull_points, 1)} Punkte dafür, "
                   f"{_f(a.bear_points, 1)} dagegen).")
        behaviour = [
            f"Möglicher Einstieg nahe {_f(plan.entry)}. Wer vorsichtig ist, wartet auf einen "
            "Tagesschluss über dem letzten Hoch als Bestätigung.",
            f"Stop-Loss bei etwa {_f(plan.stop)} (2 × durchschnittliche Tagesschwankung). "
            "Wird er erreicht, ist die Analyse widerlegt – dann aussteigen statt hoffen.",
            f"Kursziel um {_f(plan.target)} (nächster Widerstand). Chance-Risiko-Verhältnis "
            f"≈ {_f(plan.crv, 1)} : 1" + (" – günstig." if plan.crv >= 2 else
                                         " – eher knapp, Position klein halten."),
            "Positionsgröße so wählen, dass ein Stop-Loss höchstens 1–2 % des Depots kostet.",
        ]
    elif a.signal == SHORT:
        plan = trade_plan(a, SHORT)
        headline = f"{a.symbol}: SHORT-Signal – fallende Kurse wahrscheinlicher (Stärke {pct} %)"
        summary = (f"Die Indikatoren sprechen überwiegend für fallende Kurse "
                   f"(Score {_f(a.score, 1, True)}; {_f(a.bear_points, 1)} Punkte dafür, "
                   f"{_f(a.bull_points, 1)} dagegen).")
        behaviour = [
            "Bestehende Long-Positionen absichern oder Gewinne teilweise mitnehmen.",
            f"Für eine Short-Position (im Papertrading): Einstieg nahe {_f(plan.entry)}, "
            f"Stop-Loss bei etwa {_f(plan.stop)}, Ziel um {_f(plan.target)} "
            f"(Chance-Risiko ≈ {_f(plan.crv, 1)} : 1).",
            "Short-Positionen haben theoretisch unbegrenztes Verlustrisiko – Stop-Loss ist Pflicht.",
            "Positionsgröße so wählen, dass ein Stop-Loss höchstens 1–2 % des Depots kostet.",
        ]
    else:
        headline = f"{a.symbol}: NEUTRAL – keine klare Richtung"
        ev0 = a.events
        if ev0 is not None and ev0.ended and ev0.ended_days is not None and ev0.ended_days < 5:
            headline = (f"{a.symbol}: ✕ VERKAUFSSIGNAL – Long beenden" if ev0.ended == LONG
                        else f"{a.symbol}: ✕ SHORT EINDECKEN – Short beenden")
        summary = (f"Die Signale reichen nicht für eine klare Einschätzung "
                   f"(Score {_f(a.score, 1, True)}; {_f(a.bull_points, 1)} Punkte für steigende, "
                   f"{_f(a.bear_points, 1)} für fallende Kurse).")
        behaviour = ["Abwarten: Ohne klare Richtung ist das Risiko einer Fehlentscheidung hoch."]
        if "high20" in v and "low20" in v:
            behaviour.append(
                f"Beobachten: Ein Schluss über {_f(v['high20'])} wäre ein Long-Hinweis, "
                f"ein Schluss unter {_f(v['low20'])} ein Short-Hinweis.")

    ev = a.events
    if ev is not None:
        if ev.ended == LONG and ev.ended_days is not None and ev.ended_days < 5:
            behaviour.insert(0, f"Verkaufssignal ({_wann(ev.ended_days)}): Das LONG-Signal ist beendet, "
                                "weil der Score deutlich gefallen ist. Long-Positionen verkaufen bzw. "
                                "Gewinne sichern.")
        elif ev.ended == SHORT and ev.ended_days is not None and ev.ended_days < 5:
            behaviour.insert(0, f"Short eindecken ({_wann(ev.ended_days)}): Das SHORT-Signal ist beendet, "
                                "weil der Score deutlich gestiegen ist. Short-Positionen schließen.")
        if ev.current in (LONG, SHORT):
            art = "Kaufsignal Long" if ev.current == LONG else "Einstiegssignal Short"
            behaviour.insert(0, f"{art} seit {ev.since:%d.%m.%Y} ({_wann(ev.days_since)}), "
                                f"Kurs damals {_f(ev.entry_price)}.")
            if a.raw_signal == NEUTRAL:
                behaviour.append("Das Signal ist noch aktiv, aber schwächer geworden. Ein Verkaufssignal "
                                 "kommt erst, wenn der Score deutlich weiter zurückgeht.")

    if a.conflicting:
        behaviour.insert(0, "Achtung, widersprüchliche Signale: Kurzfristige und langfristige "
                            "Indikatoren zeigen in verschiedene Richtungen. Lieber kleinere "
                            "Position oder auf Bestätigung warten.")
    if a.signal != NEUTRAL and not (up if a.signal == LONG else down):
        behaviour.insert(0, "Das Signal stammt nur aus eigenen Strategien.")

    return Explanation(headline, summary, up, down, behaviour, plan)
