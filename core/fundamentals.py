"""Zusatzinformationen aus Yahoo Finance: Analysten, Termine, Kennzahlen, Nachrichten.

Nur lesend. Die Daten ergänzen das technische Signal um Hinweise und Warnungen;
das Signal selbst wird dadurch nicht verändert.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from .signals import LONG, SHORT

RATING_DE = {
    "strong_buy": "Starker Kauf", "buy": "Kaufen", "hold": "Halten",
    "underperform": "Untergewichten", "sell": "Verkaufen", "strong_sell": "Starker Verkauf",
}
SOON_DAYS = 7


@dataclass
class News:
    title: str
    source: str
    published: datetime | None
    link: str | None


@dataclass
class Info:
    symbol: str
    kind: str | None = None             # EQUITY, ETF, FUTURE ...
    currency: str | None = None
    rating_key: str | None = None
    rating_mean: float | None = None    # 1 = Starker Kauf … 5 = Verkaufen
    analysts: int | None = None
    target_mean: float | None = None
    target_low: float | None = None
    target_high: float | None = None
    pe: float | None = None
    forward_pe: float | None = None
    revenue_growth: float | None = None
    earnings_growth: float | None = None
    debt_to_equity: float | None = None
    dividend_rate: float | None = None   # Dividende je Anteil (Jahr)
    market_cap: float | None = None
    fund_size: float | None = None
    expense_pct: float | None = None     # laufende Kosten in Prozent (z.B. 0,22)
    earnings_date: date | None = None
    ex_dividend_date: date | None = None
    news: list[News] = field(default_factory=list)
    error: str | None = None

    @property
    def rating_de(self) -> str | None:
        return RATING_DE.get((self.rating_key or "").lower()) if self.rating_key else None

    @property
    def is_etf(self) -> bool:
        return (self.kind or "").upper() in ("ETF", "MUTUALFUND")

    @property
    def has_analysts(self) -> bool:
        return bool(self.analysts) and (self.rating_mean is not None or self.target_mean is not None)


@dataclass
class Hinweis:
    level: str   # "warnung" oder "info"
    text: str

    @property
    def icon(self) -> str:
        return "⚠️" if self.level == "warnung" else "ℹ️"


def _num(d: dict, *keys) -> float | None:
    for k in keys:
        v = d.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v:
            return float(v)
    return None


def _to_date(v) -> date | None:
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        dates = [d for d in (_to_date(x) for x in v) if d]
        return min(dates) if dates else None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if hasattr(v, "date") and callable(v.date):  # pandas.Timestamp
        try:
            return v.date()
        except Exception:  # noqa: BLE001
            return None
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v, tz=timezone.utc).date()
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v.replace("Z", "+00:00")).date()
        except ValueError:
            return None
    return None


def _calendar_dict(cal) -> dict:
    if cal is None:
        return {}
    if isinstance(cal, dict):
        return cal
    try:  # ältere yfinance-Versionen: DataFrame
        if hasattr(cal, "to_dict"):
            d = cal.to_dict()
            if "Value" in d:
                return d["Value"]
            return {k: list(v.values()) for k, v in d.items()}
    except Exception:  # noqa: BLE001
        pass
    return {}


def _parse_news_item(n: dict) -> News | None:
    c = n.get("content") if isinstance(n.get("content"), dict) else None
    if c:  # neues Format
        title = c.get("title")
        prov = c.get("provider") or {}
        source = prov.get("displayName") if isinstance(prov, dict) else None
        published = c.get("pubDate") or c.get("displayTime")
        url = (c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url")
    else:  # altes Format
        title, source = n.get("title"), n.get("publisher")
        published, url = n.get("providerPublishTime"), n.get("link")
    if not title:
        return None
    pub = None
    if isinstance(published, (int, float)):
        pub = datetime.fromtimestamp(published, tz=timezone.utc)
    elif isinstance(published, str):
        try:
            pub = datetime.fromisoformat(published.replace("Z", "+00:00"))
        except ValueError:
            pub = None
    if not (isinstance(url, str) and url.startswith("https://")):
        url = None
    return News(str(title), str(source or "unbekannte Quelle"), pub, url)


def parse(symbol: str, info: dict | None, calendar=None, news=None, max_news: int = 8) -> Info:
    info = info or {}
    out = Info(
        symbol=symbol, kind=info.get("quoteType"), currency=info.get("currency"),
        rating_key=info.get("recommendationKey") if info.get("recommendationKey") not in (None, "none") else None,
        rating_mean=_num(info, "recommendationMean"),
        analysts=int(_num(info, "numberOfAnalystOpinions") or 0) or None,
        target_mean=_num(info, "targetMeanPrice"), target_low=_num(info, "targetLowPrice"),
        target_high=_num(info, "targetHighPrice"),
        pe=_num(info, "trailingPE"), forward_pe=_num(info, "forwardPE"),
        revenue_growth=_num(info, "revenueGrowth"), earnings_growth=_num(info, "earningsGrowth"),
        debt_to_equity=_num(info, "debtToEquity"), dividend_rate=_num(info, "dividendRate"),
        market_cap=_num(info, "marketCap"), fund_size=_num(info, "totalAssets", "netAssets"),
    )
    # netExpenseRatio kommt in Prozent, annualReportExpenseRatio als Anteil
    if _num(info, "netExpenseRatio") is not None:
        out.expense_pct = _num(info, "netExpenseRatio")
    elif _num(info, "annualReportExpenseRatio") is not None:
        out.expense_pct = _num(info, "annualReportExpenseRatio") * 100
    cal = _calendar_dict(calendar)
    today = date.today()
    ed = _to_date(cal.get("Earnings Date"))
    out.earnings_date = ed if ed and ed >= today else None
    xd = _to_date(cal.get("Ex-Dividend Date")) or _to_date(info.get("exDividendDate"))
    out.ex_dividend_date = xd if xd and xd >= today else None
    items = [_parse_news_item(n) for n in (news or []) if isinstance(n, dict)]
    items = [n for n in items if n]
    items.sort(key=lambda n: n.published or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    out.news = items[:max_news]
    return out


def fetch(symbol: str) -> Info:
    """Holt alle Zusatzdaten. Fehlt etwas oder ist Yahoo nicht erreichbar, bleibt das Feld leer."""
    try:
        import yfinance as yf
        t = yf.Ticker(symbol)
    except Exception as e:  # noqa: BLE001
        return Info(symbol, error=str(e))
    parts, errors = {}, []
    for name in ("info", "calendar", "news"):
        try:
            parts[name] = getattr(t, name)
        except Exception as e:  # noqa: BLE001
            parts[name] = None
            errors.append(f"{name}: {e}")
    out = parse(symbol, parts["info"] if isinstance(parts["info"], dict) else {},
                parts["calendar"], parts["news"] if isinstance(parts["news"], list) else [])
    if errors and not (out.kind or out.news):
        out.error = "; ".join(errors)
    return out


def _de(x: float, nd: int = 2) -> str:
    return f"{x:,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def upside(info: Info, price: float) -> float | None:
    if info.target_mean and price:
        return (info.target_mean / price - 1) * 100
    return None


def checks(info: Info, signal: str, price: float, today: date | None = None) -> list[Hinweis]:
    today = today or date.today()
    out: list[Hinweis] = []
    m = info.rating_mean
    if m is not None and info.analysts:
        if signal == LONG and m >= 3.5:
            out.append(Hinweis("warnung", f"Kaufsignal, aber die Analysten raten mehrheitlich zu "
                                          f"„{info.rating_de or 'Verkaufen'}“ ({info.analysts} Analysten)."))
        if signal == SHORT and m <= 2.0:
            out.append(Hinweis("warnung", f"Short-Signal, aber die Analysten empfehlen mehrheitlich "
                                          f"„{info.rating_de or 'Kaufen'}“ ({info.analysts} Analysten)."))
        if info.analysts < 5:
            out.append(Hinweis("info", f"Nur {info.analysts} Analysten – die Konsensmeinung ist wenig aussagekräftig."))
    up = upside(info, price)
    if up is not None:
        if signal == LONG and up < 0:
            out.append(Hinweis("warnung", f"Das mittlere Kursziel der Analysten ({_de(info.target_mean)}) "
                                          f"liegt {_de(-up, 1)} % unter dem aktuellen Kurs."))
        if signal == SHORT and up > 15:
            out.append(Hinweis("warnung", f"Die Analysten sehen im Mittel {_de(up, 1)} % Kurspotenzial "
                                          f"(Kursziel {_de(info.target_mean)}) – das spricht gegen Short."))
    if info.earnings_date:
        days = (info.earnings_date - today).days
        if 0 <= days <= SOON_DAYS:
            wann = "heute" if days == 0 else f"in {days} Tag{'en' if days != 1 else ''}"
            out.append(Hinweis("warnung", f"Quartalszahlen {wann} ({info.earnings_date:%d.%m.%Y}) – "
                                          "starke Kurssprünge in beide Richtungen möglich."))
    if info.ex_dividend_date:
        days = (info.ex_dividend_date - today).days
        if 0 <= days <= SOON_DAYS:
            out.append(Hinweis("info", f"Ex-Dividenden-Tag am {info.ex_dividend_date:%d.%m.%Y}: Der Kurs "
                                       "fällt an diesem Tag üblicherweise um die Dividende."))
    if info.pe is not None and info.pe > 50:
        out.append(Hinweis("info", f"Hoch bewertet: KGV {_de(info.pe, 1)} (Gewinn × {_de(info.pe, 0)} = Börsenwert). "
                                   "Enttäuschungen können starke Rückschläge auslösen."))
    if info.earnings_growth is not None and info.earnings_growth < -0.2:
        out.append(Hinweis("info", f"Gewinn zuletzt deutlich gesunken ({_de(info.earnings_growth * 100, 0)} % "
                                   "zum Vorjahr)."))
    if info.debt_to_equity is not None and info.debt_to_equity > 200:
        out.append(Hinweis("info", f"Hohe Verschuldung: Schulden betragen {_de(info.debt_to_equity, 0)} % "
                                   "des Eigenkapitals."))
    return out


def short_line(info: Info, price: float) -> str | None:
    """Kurzzeile für die Karten auf der Startseite."""
    parts = []
    if info.rating_de and info.analysts:
        parts.append(f"Analysten: {info.rating_de} ({info.analysts})")
    up = upside(info, price)
    if up is not None:
        parts.append(f"Kursziel {_de(info.target_mean)} ({'+' if up >= 0 else ''}{_de(up, 1)} %)")
    if info.earnings_date:
        parts.append(f"Zahlen am {info.earnings_date:%d.%m.}")
    return " · ".join(parts) or None
