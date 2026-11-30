"""Tagesbericht: neue Kauf-, Short- und Verkaufssignale der Watchlist."""
from __future__ import annotations

from dataclasses import dataclass, field

from .explain import trade_plan
from .signals import LONG, SHORT, Analysis

WINDOW = 5  # Handelstage, in denen ein Signal als „neu“ gilt

KAUF_LONG = "KAUF_LONG"
EINSTIEG_SHORT = "EINSTIEG_SHORT"
VERKAUF_LONG = "VERKAUF_LONG"
SHORT_EINDECKEN = "SHORT_EINDECKEN"


@dataclass
class Event:
    kind: str
    symbol: str
    name: str
    date: object
    days_ago: int
    price_then: float | None
    price_now: float
    score: float
    reasons: list[str]
    stop: float | None = None
    target: float | None = None

    @property
    def when(self) -> str:
        if self.days_ago == 0:
            return "heute"
        if self.days_ago == 1:
            return "vor 1 Handelstag"
        return f"vor {self.days_ago} Handelstagen"

    @property
    def change_pct(self) -> float | None:
        if not self.price_then:
            return None
        return (self.price_now / self.price_then - 1) * 100


@dataclass
class Alert:
    position_id: int
    symbol: str
    side: str
    text: str


@dataclass
class Report:
    kauf_long: list[Event] = field(default_factory=list)
    einstieg_short: list[Event] = field(default_factory=list)
    verkauf: list[Event] = field(default_factory=list)
    alerts: list[Alert] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.kauf_long or self.einstieg_short or self.verkauf or self.alerts)


def _reasons(a: Analysis, direction: int) -> list[str]:
    hits = sorted((h for h in a.hits if h[1] == direction), key=lambda h: -h[0].weight)
    return [r.name for r, _ in hits]


def events_for(a: Analysis, name: str, window: int = WINDOW) -> list[Event]:
    ev = a.events
    out: list[Event] = []
    if ev is None:
        return out
    if ev.is_new_entry(window):
        kind = KAUF_LONG if ev.current == LONG else EINSTIEG_SHORT
        plan = trade_plan(a, ev.current)
        out.append(Event(kind, a.symbol, name, ev.since, ev.days_since, ev.entry_price, a.close,
                         a.score, _reasons(a, 1 if ev.current == LONG else -1),
                         plan.stop, plan.target))
    if ev.is_recent_exit(window):
        kind = VERKAUF_LONG if ev.ended == LONG else SHORT_EINDECKEN
        # Gründe: was spricht inzwischen gegen die alte Richtung
        out.append(Event(kind, a.symbol, name, ev.ended_on, ev.ended_days, ev.ended_entry_price,
                         a.close, a.score, _reasons(a, -1 if ev.ended == LONG else 1)))
    return out


def position_alerts(positions, analyses: dict[str, Analysis]) -> list[Alert]:
    """Offene Papertrading-Positionen, deren Wert ein Ausstiegs- oder Gegensignal zeigt."""
    alerts = []
    for p in positions:
        a = analyses.get(p["symbol"])
        if a is None or a.events is None:
            continue
        side = p["side"]
        opposite = SHORT if side == LONG else LONG
        if a.signal == opposite:
            alerts.append(Alert(p["id"], p["symbol"], side,
                                f"Gegensignal: Der Wert steht jetzt auf {opposite}. "
                                f"Schließen der {side}-Position prüfen."))
        elif a.signal != side:
            alerts.append(Alert(p["id"], p["symbol"], side,
                                f"Kein {side}-Signal mehr. Ausstieg prüfen bzw. Gewinne sichern."))
    return alerts


def build_report(items: list[tuple[Analysis, str]], positions=(), window: int = WINDOW) -> Report:
    r = Report()
    for a, name in items:
        for e in events_for(a, name, window):
            {KAUF_LONG: r.kauf_long, EINSTIEG_SHORT: r.einstieg_short}.get(e.kind, r.verkauf).append(e)
    for lst in (r.kauf_long, r.einstieg_short, r.verkauf):
        lst.sort(key=lambda e: (e.days_ago, -abs(e.score)))
    r.alerts = position_alerts(positions, {a.symbol: a for a, _ in items})
    return r
