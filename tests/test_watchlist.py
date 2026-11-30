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
