"""Prüfung der Datenbankdatei: echte, mutwillig beschädigte SQLite-Dateien."""
import sqlite3

import pytest

import db_pruefung
import loeschen


def _db(pfad, zeilen=20000):
    con = sqlite3.connect(pfad)
    con.executescript("CREATE TABLE statistics (id INTEGER PRIMARY KEY, wert INT, text TEXT); CREATE INDEX ix ON statistics (wert);"
                      "CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY);")
    con.executemany("INSERT INTO statistics (wert, text) VALUES (?, ?)", ((i, "x" * 50) for i in range(zeilen)))
    con.commit()
    con.close()
    return str(pfad)


def _beschaedige(pfad):
    with open(pfad, "r+b") as f:
        f.seek(4096 * 40)
        f.write(b"\xff" * 4096 * 5)


def _befund(pfad, *args, **kw):
    con = sqlite3.connect(pfad)
    try:
        return db_pruefung.befund(con, *args, **kw)
    finally:
        con.close()


def test_heile_datei(tmp_path):
    db = _db(tmp_path / "a.db")
    assert _befund(db) is None and _befund(db, ("statistics_meta", "statistics")) is None


def test_beschaedigte_seiten(tmp_path):
    db = _db(tmp_path / "a.db")
    _beschaedige(db)
    assert _befund(db) and _befund(db, ("statistics",))


def test_kopf_zerstoert(tmp_path):
    (tmp_path / "a.db").write_bytes(b"\xff" * 8192)
    assert "not a database" in _befund(str(tmp_path / "a.db"))


def test_zeile_fehlt_im_index(tmp_path):
    db = _db(tmp_path / "a.db", 50)
    con = sqlite3.connect(db)
    con.execute("PRAGMA writable_schema = 1")
    con.execute("UPDATE sqlite_master SET sql = 'CREATE INDEX ix ON statistics (text)' WHERE name = 'ix'")
    con.commit()
    con.close()
    assert "index" in _befund(db, ("statistics",))


def test_verletzte_vorgabe_ist_kein_schaden(tmp_path):
    con = sqlite3.connect(tmp_path / "a.db")
    con.execute("CREATE TABLE t (a INT)")
    con.execute("INSERT INTO t VALUES (NULL)")
    con.execute("PRAGMA writable_schema = 1")
    con.execute("UPDATE sqlite_master SET sql = 'CREATE TABLE t (a INT NOT NULL)'")
    con.commit()
    con.close()
    assert _befund(str(tmp_path / "a.db")) is None


def test_abbruch(tmp_path):
    with pytest.raises(db_pruefung.Abgebrochen):
        _befund(_db(tmp_path / "a.db", 200000), abbruch=lambda: True)


def test_gutes_ergebnis_gilt_eine_weile(tmp_path, monkeypatch):
    db, merker, gezaehlt = _db(tmp_path / "a.db"), str(tmp_path / "m.json"), []
    echt = db_pruefung.befund
    monkeypatch.setattr(db_pruefung, "befund", lambda *a, **k: gezaehlt.append(1) or echt(*a, **k))
    db_pruefung.pruefe(db, merker)
    db_pruefung.pruefe(db, merker)
    assert len(gezaehlt) == 1
    jetzt = db_pruefung.time.time()
    monkeypatch.setattr(db_pruefung.time, "time", lambda: jetzt + db_pruefung.GUELTIG_S + 60)
    db_pruefung.pruefe(db, merker)
    assert len(gezaehlt) == 2


def test_schaden_wird_nie_gemerkt_und_neue_datei_neu_geprueft(tmp_path):
    db, merker = _db(tmp_path / "a.db"), str(tmp_path / "m.json")
    db_pruefung.pruefe(db, merker)
    neu = _db(tmp_path / "b.db")
    _beschaedige(neu)
    (tmp_path / "b.db").replace(tmp_path / "a.db")
    for _ in range(2):
        with pytest.raises(db_pruefung.DbSchaden, match="beschädigt"):
            db_pruefung.pruefe(db, merker)


def test_loeschlauf_startet_nicht_bei_schaden(tmp_path):
    def schaden(_abbruch):
        raise db_pruefung.DbSchaden("Datei beschädigt")
    gerufen = []
    plan = {"nur_regel": None, "grenze": 10, "purge_keep_days": 10, "kennung": "k", "summe": {"zeilen": 1, "aufrufe": 1}, "entitaeten": [],
            "gruppen": [{"keep_days": 1, "entitaeten": ["sensor.a"]}]}
    lauf = loeschen.Lauf(plan, _db(tmp_path / "a.db"), str(tmp_path / "laeufe"), "t", "manuell", dienst=lambda *a, **k: gerufen.append(a), db_pruefung=schaden)
    with pytest.raises(db_pruefung.DbSchaden):
        lauf.fuehre_aus()
    assert not gerufen and (lauf.prot["status"], lauf.prot["fehler"]) == ("Fehler", "Datei beschädigt")
