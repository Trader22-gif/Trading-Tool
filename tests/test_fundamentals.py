from datetime import date, datetime, timedelta, timezone

from core import fundamentals as f
from core.signals import LONG, NEUTRAL, SHORT

TODAY = date.today()

STOCK = {
    "quoteType": "EQUITY", "currency": "EUR", "recommendationKey": "sell", "recommendationMean": 3.8,
    "numberOfAnalystOpinions": 12, "targetMeanPrice": 90.0, "targetLowPrice": 70.0,
    "targetHighPrice": 120.0, "trailingPE": 64.2, "forwardPE": 40.0, "revenueGrowth": 0.05,
    "earningsGrowth": -0.35, "debtToEquity": 250.0, "dividendRate": 2.1, "marketCap": 1e11,
}
CAL = {"Earnings Date": [TODAY + timedelta(days=3), TODAY + timedelta(days=4)],
       "Ex-Dividend Date": TODAY + timedelta(days=2)}
NEWS_NEW = [{"id": "1", "content": {"title": "Neue Schlagzeile", "pubDate": "2026-11-29T10:00:00Z",
                                    "provider": {"displayName": "Reuters"},
                                    "canonicalUrl": {"url": "https://example.com/a"}}}]
NEWS_OLD = [{"title": "Alte Schlagzeile", "publisher": "Handelsblatt",
             "providerPublishTime": 1764300000, "link": "https://example.com/b"},
            {"title": "Unsicherer Link", "publisher": "X", "link": "javascript:alert(1)"}]


def test_parse_stock_complete():
    i = f.parse("ABC", STOCK, CAL, NEWS_NEW + NEWS_OLD)
    assert i.rating_de == "Verkaufen" and i.analysts == 12 and i.target_mean == 90
    assert i.earnings_date == TODAY + timedelta(days=3)
    assert i.ex_dividend_date == TODAY + timedelta(days=2)
    assert [n.source for n in i.news][:2] == ["Reuters", "Handelsblatt"]
    assert i.news[0].published == datetime(2026, 11, 29, 10, tzinfo=timezone.utc)
    assert i.news[-1].link is None  # kein https -> kein Link
    assert not i.is_etf and i.has_analysts


def test_parse_etf_and_empty():
    etf = f.parse("VWCE.DE", {"quoteType": "ETF", "totalAssets": 2.5e10, "netExpenseRatio": 0.22})
    assert etf.is_etf and etf.fund_size == 2.5e10 and etf.expense_pct == 0.22 and not etf.has_analysts
    etf2 = f.parse("X", {"quoteType": "ETF", "annualReportExpenseRatio": 0.0012})
    assert abs(etf2.expense_pct - 0.12) < 1e-9
    empty = f.parse("Y", None, None, None)
    assert empty.news == [] and f.checks(empty, LONG, 100) == []


def test_past_dates_ignored_and_dataframe_calendar():
    import pandas as pd
    cal = pd.DataFrame({"Value": {"Earnings Date": pd.Timestamp(TODAY - timedelta(days=5))}})
    assert f.parse("A", {}, cal).earnings_date is None


def test_checks_long_against_consensus():
    i = f.parse("ABC", STOCK, CAL)
    texts = [h.text for h in f.checks(i, LONG, 100.0, TODAY)]
    joined = " ".join(texts)
    assert "Analysten raten mehrheitlich" in joined
    assert "unter dem aktuellen Kurs" in joined
    assert "Quartalszahlen in 3 Tagen" in joined
    assert "Ex-Dividenden-Tag" in joined
    assert "KGV 64,2" in joined and "Hohe Verschuldung" in joined and "Gewinn zuletzt" in joined
    levels = {h.level for h in f.checks(i, LONG, 100.0, TODAY)}
    assert levels == {"warnung", "info"}


def test_checks_short_against_buy_consensus():
    i = f.parse("B", {"recommendationKey": "strong_buy", "recommendationMean": 1.6,
                      "numberOfAnalystOpinions": 3, "targetMeanPrice": 130.0})
    texts = " ".join(h.text for h in f.checks(i, SHORT, 100.0, TODAY))
    assert "Starker Kauf" in texts and "30,0 % Kurspotenzial" in texts and "Nur 3 Analysten" in texts
    assert not any(h.level == "warnung" for h in f.checks(i, NEUTRAL, 100.0, TODAY))


def test_short_line():
    i = f.parse("ABC", STOCK, CAL)
    line = f.short_line(i, 100.0)
    assert "Analysten: Verkaufen (12)" in line and "Kursziel 90,00 (-10,0 %)" in line and "Zahlen am" in line


def test_fetch_never_raises(monkeypatch):
    import yfinance

    class Broken:
        def __init__(self, *a, **k):
            pass

        @property
        def info(self):
            raise ConnectionError("gesperrt")
        calendar = info
        news = info
    monkeypatch.setattr(yfinance, "Ticker", Broken)
    i = f.fetch("AAPL")
    assert i.error and i.news == []
