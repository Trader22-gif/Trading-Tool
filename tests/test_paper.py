import pytest

from core.db import connect
from core.paper import PaperAccount


@pytest.fixture
def acc(tmp_path):
    return PaperAccount(connect(tmp_path / "t.sqlite"), start_cash=10_000)


def test_long_profit(acc):
    pid = acc.open("AAPL", "LONG", 10, 100)
    assert acc.cash == 9_000
    assert acc.close(pid, 110) == 100
    assert acc.cash == 10_100


def test_short_profit_and_loss(acc):
    pid = acc.open("SPY", "SHORT", 10, 100)
    assert acc.equity({"SPY": 90}) == 10_100
    assert acc.close(pid, 120) == -200
    assert acc.cash == 9_800


def test_stops_and_targets(acc):
    acc.open("A", "LONG", 1, 100, stop=95, target=120)
    acc.open("B", "SHORT", 1, 100, stop=105, target=80)
    done = acc.check_stops({"A": 94, "B": 79})
    assert {d[1] for d in done} == {"Stop-Loss", "Ziel"}
    assert acc.open_positions() == []


def test_insufficient_cash(acc):
    with pytest.raises(ValueError):
        acc.open("A", "LONG", 1000, 100)
