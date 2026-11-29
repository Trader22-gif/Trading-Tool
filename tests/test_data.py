import pytest

from core import data


@pytest.fixture(autouse=True)
def reset_reach():
    data._REACH.update(ok=None, checked=0.0)
    yield
    data._REACH.update(ok=None, checked=0.0)


def test_unknown_symbol_raises_when_yahoo_online(monkeypatch):
    def fake(symbol, period="2y", interval="1d"):
        if symbol == "SPY":
            return data.demo_data("SPY", 10)
        raise ValueError("keine Daten")
    monkeypatch.setattr(data, "fetch_yahoo", fake)
    with pytest.raises(data.SymbolNotFound):
        data.load_prices("TIPPFEHLER")
    assert data.load_prices("SPY").source == "yahoo"


def test_demo_when_yahoo_offline(monkeypatch):
    def offline(*a, **k):
        raise ConnectionError("gesperrt")
    monkeypatch.setattr(data, "fetch_yahoo", offline)
    p = data.load_prices("AAPL", "1y")
    assert p.is_demo and len(p.df) == 260
