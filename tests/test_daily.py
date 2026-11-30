import numpy as np
import pandas as pd

from core import daily
from core.signals import LONG, NEUTRAL, SHORT, position_state, state_events

CFG = {"signal": {"long_threshold": 2.5, "short_threshold": -2.5, "long_exit": 0.5, "short_exit": -0.5}}


def states(values):
    idx = pd.bdate_range("2026-01-05", periods=len(values))
    return position_state(pd.Series(values, index=idx, dtype=float), CFG)


def test_hysteresis_holds_long_until_exit_level():
    s = states([0, 3, 2, 1, 1, 0.5, 0]).tolist()
    assert s == [NEUTRAL, LONG, LONG, LONG, LONG, NEUTRAL, NEUTRAL]


def test_no_flicker_short():
    s = states([-3, -2, -2.6, -1, -2.4, 0]).tolist()
    assert s == [SHORT, SHORT, SHORT, SHORT, SHORT, NEUTRAL]


def test_direct_switch_long_to_short():
    assert states([3, 1, -3]).tolist() == [LONG, LONG, SHORT]


def test_nan_resets():
    assert states([np.nan, 3]).tolist() == [None, LONG]


def ev(values):
    st = states(values)
    close = pd.Series(np.arange(100, 100 + len(values), dtype=float), index=st.index)
    return state_events(st, close, window=5)


def test_new_long_entry_today():
    e = ev([0, 0, 0, 3])
    assert e.current == LONG and e.days_since == 0 and e.is_new_entry(5)
    assert e.entry_price == 103 and e.ended is None


def test_old_long_not_new():
    e = ev([3] * 10)
    assert not e.is_new_entry(5)


def test_exit_long_two_days_ago():
    e = ev([0, 3, 3, 3, 0, 0, 0])
    assert e.current == NEUTRAL and e.ended == LONG and e.ended_days == 2
    assert e.ended_entry_price == 101 and e.is_recent_exit(5)


def test_exit_too_old():
    assert not ev([3, 3, 0, 0, 0, 0, 0, 0]).is_recent_exit(5)


def test_switch_gives_entry_and_exit():
    e = ev([0, 3, 3, -3])
    assert e.current == SHORT and e.is_new_entry(5) and e.ended == LONG


class FakeAnalysis:
    def __init__(self, symbol, signal, events, score=0.0):
        self.symbol, self.signal, self.events, self.score = symbol, signal, events, score
        self.hits, self.close, self.values = [], 110.0, {"atr": 2.0, "resistance": 120, "support": 90}
        self.raw_signal = signal


def test_report_sorting_and_alerts():
    a1 = FakeAnalysis("A", LONG, ev([0, 0, 3]), 3)        # neuer Long
    a2 = FakeAnalysis("B", NEUTRAL, ev([0, 3, 3, 0]), 0)  # Verkaufssignal
    a3 = FakeAnalysis("C", SHORT, ev([0, -3]), -3)        # neuer Short
    a4 = FakeAnalysis("D", LONG, ev([3] * 8), 3)          # alter Long: nichts
    positions = [{"id": 1, "symbol": "B", "side": "LONG"}, {"id": 2, "symbol": "D", "side": "LONG"},
                 {"id": 3, "symbol": "A", "side": "SHORT"}]
    r = daily.build_report([(a1, "A"), (a2, "B"), (a3, "C"), (a4, "D")], positions)
    assert [e.symbol for e in r.kauf_long] == ["A"]
    assert [e.symbol for e in r.einstieg_short] == ["C"]
    assert [(e.symbol, e.kind) for e in r.verkauf] == [("B", daily.VERKAUF_LONG)]
    assert {x.position_id for x in r.alerts} == {1, 3}
    assert r.kauf_long[0].stop < 110 < r.kauf_long[0].target
