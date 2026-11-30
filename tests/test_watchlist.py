import pytest

from core import watchlist
from core.config import load_config
from core.db import connect


@pytest.fixture
def con(tmp_path):
    return connect(tmp_path / "w.sqlite")


def test_seed_once_from_config(con):
    cfg = load_config()
    n = watchlist.seed_from_config(con, cfg)
    assert n == len(cfg["symbols"]) >= 50
    assert watchlist.seed_from_config(con, cfg) == 0  # zweiter Start: nichts doppelt
    syms = [w["symbol"] for w in watchlist.load(con)]
    for wanted in ["VWCE.DE", "VGLA.DE", "2B76.DE", "EUNK.DE", "SAP.DE", "TSLA", "GC=F"]:
        assert wanted in syms
    assert all(w["grp"] in watchlist.GROUPS for w in watchlist.load(con))


def test_add_remove_order_and_duplicates(con):
    watchlist.add(con, " tsla ", "Tesla", "Aktien US")
    watchlist.add(con, "sie.de", "", "Aktien DE")
    assert [w["symbol"] for w in watchlist.load(con)] == ["TSLA", "SIE.DE"]
    assert watchlist.load(con)[1]["name"] == "SIE.DE"
    with pytest.raises(ValueError):
        watchlist.add(con, "TSLA")
    with pytest.raises(ValueError):
        watchlist.add(con, "  ")
    watchlist.remove(con, "tsla")
    assert [w["symbol"] for w in watchlist.load(con)] == ["SIE.DE"]


def test_unknown_group_becomes_sonstige(con):
    watchlist.add(con, "XYZ", grp="Quatsch")
    assert watchlist.load(con)[0]["grp"] == "Sonstige"


def test_isin_checksum():
    for good in ["DE0007164600", "US0378331005", "IE00BK5BQT80", "IE000VAHT5T0", "NL0000235190"]:
        assert watchlist.is_valid_isin(good)
    for bad in ["DE0007164601", "US037833100", "XX", "", "1E00BK5BQT80"]:
        assert not watchlist.is_valid_isin(bad)


def test_all_config_isins_valid():
    for s in load_config()["symbols"]:
        if s.get("isin"):
            assert watchlist.is_valid_isin(s["isin"]), s


def test_add_and_set_isin(con):
    watchlist.add(con, "TSLA", "Tesla", "Aktien US", " us88160r1014 ")
    assert watchlist.load(con)[0]["isin"] == "US88160R1014"
    with pytest.raises(ValueError):
        watchlist.set_isin(con, "TSLA", "US88160R1015")
    watchlist.set_isin(con, "TSLA", "")
    assert watchlist.load(con)[0]["isin"] is None
    with pytest.raises(ValueError):
        watchlist.add(con, "X", isin="FALSCH")


def test_migration_and_fill_keeps_user_isin(tmp_path):
    import sqlite3
    path = tmp_path / "old.sqlite"
    old = sqlite3.connect(path)
    old.executescript("CREATE TABLE watchlist (symbol TEXT PRIMARY KEY, name TEXT NOT NULL, "
                      "grp TEXT NOT NULL, pos INTEGER NOT NULL);"
                      "INSERT INTO watchlist VALUES ('SAP.DE','SAP','Aktien DE',1);"
                      "INSERT INTO watchlist VALUES ('TSLA','Tesla','Aktien US',2);")
    old.commit()
    old.close()
    con = connect(path)  # migriert
    watchlist.set_isin(con, "TSLA", "US88160R1014")
    cfg = {"symbols": [{"symbol": "SAP.DE", "isin": "DE0007164600"},
                       {"symbol": "TSLA", "isin": "US0378331005"}]}  # absichtlich andere ISIN
    assert watchlist.fill_isins_from_config(con, cfg) == 1
    isins = {w["symbol"]: w["isin"] for w in watchlist.load(con)}
    assert isins == {"SAP.DE": "DE0007164600", "TSLA": "US88160R1014"}


def test_order_notes():
    assert "Future" in watchlist.order_note({"symbol": "GC=F"})
    assert "IE00B5BMR087" in watchlist.order_note({"symbol": "SPY", "isin": "US78462F1030", "grp": "ETFs"})
    assert watchlist.order_note({"symbol": "SAP.DE", "isin": "DE0007164600", "grp": "Aktien DE"}) is None
    assert "Keine ISIN" in watchlist.order_note({"symbol": "XYZ"})
