import pytest

from core import backup, watchlist
from core.db import connect
from core.paper import PaperAccount


def test_roundtrip(tmp_path):
    con = connect(tmp_path / "a.sqlite")
    acc = PaperAccount(con, 5_000)
    pid = acc.open("AAPL", "LONG", 2, 100, stop=90)
    acc.close(pid, 110)
    acc.open("SPY", "SHORT", 1, 400)
    con.execute("INSERT INTO analyses (created_at, symbol, data_date, source, close, signal, score,"
                " reasons, explanation) VALUES ('t','AAPL','d','demo',1,'LONG',3,'[]','x')")
    con.commit()
    watchlist.add(con, "TSLA", "Tesla", "Aktien US")
    dump = backup.export_json(con)

    con2 = connect(tmp_path / "b.sqlite")
    PaperAccount(con2)  # anderes Startkonto, wird überschrieben
    counts = backup.import_json(con2, dump)
    assert counts == {"account": 1, "positions": 2, "analyses": 1, "watchlist": 1}
    assert watchlist.load(con2)[0]["symbol"] == "TSLA"
    acc2 = PaperAccount(con2)
    assert acc2.cash == acc.cash and acc2.start_cash == 5_000
    assert len(acc2.open_positions()) == 1 and acc2.closed_positions()[0]["pnl"] == 20


def test_rejects_foreign_file(tmp_path):
    con = connect(tmp_path / "c.sqlite")
    with pytest.raises(ValueError):
        backup.import_json(con, '{"hallo": 1}')


def test_old_backup_keeps_watchlist(tmp_path):
    con = connect(tmp_path / "d.sqlite")
    PaperAccount(con)
    watchlist.add(con, "SAP.DE", "SAP", "Aktien DE")
    old = '{"format": "trading-tool-backup", "version": 1, "account": [], "positions": [], "analyses": []}'
    backup.import_json(con, old)
    assert [w["symbol"] for w in watchlist.load(con)] == ["SAP.DE"]
