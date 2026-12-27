"""Prüfung der Datenbankdatei: echte, mutwillig beschädigte SQLite-Dateien."""
import json
from pathlib import Path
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


def _nur_index_kaputt(pfad: str) -> None:
    con = sqlite3.connect(pfad)
    con.execute("PRAGMA writable_schema = 1")
    con.execute("UPDATE sqlite_master SET sql = 'CREATE INDEX ix ON statistics (text)' WHERE name = 'ix'")
    con.commit()
    con.close()


def test_nur_die_vollpruefung_findet_reinen_indexschaden(tmp_path: Path) -> None:
    db = _db(tmp_path / "a.db", 50)
    _nur_index_kaputt(db)
    assert _befund(db) is None and "index" in _befund(db, voll=True)


def test_jeder_aufruf_prueft_neu(tmp_path: Path) -> None:
    db, merker = _db(tmp_path / "a.db"), str(tmp_path / "m.json")
    db_pruefung.pruefe(db, merker, True)
    _beschaedige(db)
    with pytest.raises(db_pruefung.DbSchaden, match="beschädigt"):
        db_pruefung.pruefe(db, merker, False)


def test_schaden_bleibt_bis_zur_guten_vollpruefung(tmp_path: Path) -> None:
    db, merker = _db(tmp_path / "a.db"), str(tmp_path / "m.json")
    _beschaedige(db)
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe(db, merker, True)
    heil = _db(tmp_path / "b.db")
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe(heil, merker, False)
    assert db_pruefung.schaden(merker)
    db_pruefung.pruefe(heil, merker, True)
    assert db_pruefung.schaden(merker) is None


@pytest.mark.parametrize(("inhalt", "seit"), [
    pytest.param('{"schaden": {"text": "x", "zeit": 2, "seit": 1}}', 1, id="mit_erstem_fund"),
    pytest.param('{"schaden": {"text": "x", "zeit": 2}}', 2, id="merker_einer_aelteren_version"),
])
def test_erster_fund_bleibt_bei_erneuter_pruefung(tmp_path: Path, inhalt: str, seit: float) -> None:
    db, merker = _db(tmp_path / "a.db"), tmp_path / "m.json"
    merker.write_text(inhalt, encoding="utf-8")
    _beschaedige(db)
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe(db, str(merker), True)
    s = db_pruefung.schaden(str(merker))
    assert s["seit"] == seit < s["zeit"]


def test_erster_fund_ist_keine_wiederholung(tmp_path: Path) -> None:
    db, merker = _db(tmp_path / "a.db"), str(tmp_path / "m.json")
    _beschaedige(db)
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe(db, merker, True)
    s = db_pruefung.schaden(merker)
    assert s["seit"] == s["zeit"]


def test_schaden_kommt_auch_ohne_merker_an(tmp_path: Path) -> None:
    db = _db(tmp_path / "a.db")
    _beschaedige(db)
    (tmp_path / "ordner").write_text("Datei statt Ordner", encoding="utf-8")
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe(db, str(tmp_path / "ordner" / "m.json"), True)


def test_gesperrte_datei_aendert_den_merker_nicht(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db, merker = _db(tmp_path / "a.db"), tmp_path / "m.json"
    merker.write_text('{"schaden": {"text": "x", "zeit": 1}}', encoding="utf-8")

    def gesperrt(*_a: object, **_k: object) -> None:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(db_pruefung, "befund", gesperrt)
    with pytest.raises(sqlite3.OperationalError):
        db_pruefung.pruefe(db, str(merker), True)
    assert db_pruefung.schaden(str(merker)) == {"text": "x", "zeit": 1}


@pytest.mark.parametrize(("voll", "lauf", "faellig"), [
    pytest.param(True, True, False, id="vollpruefung_eines_loeschlaufs"),
    pytest.param(True, False, True, id="vollpruefung_ohne_lauf"),
    pytest.param(False, False, True, id="teilpruefung"),
])
def test_nachtpruefung_entfaellt_nur_nach_loeschlauf(tmp_path: Path, voll: bool, lauf: bool, faellig: bool) -> None:
    merker = str(tmp_path / "m.json")
    db_pruefung.pruefe(_db(tmp_path / "a.db"), merker, voll, lauf=lauf)
    assert db_pruefung.frueherkennung_faellig(merker) is faellig


def test_nachtpruefung_nach_einem_tag_und_bei_schaden_faellig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    merker = tmp_path / "m.json"
    db_pruefung.pruefe(_db(tmp_path / "a.db"), str(merker), True, lauf=True)
    jetzt = db_pruefung.time.time()
    monkeypatch.setattr(db_pruefung.time, "time", lambda: jetzt + db_pruefung.FRUEHERKENNUNG_S + 60)
    assert db_pruefung.frueherkennung_faellig(str(merker))
    monkeypatch.undo()
    merker.write_text(f'{{"lauf_voll": {jetzt}, "schaden": {{"text": "x", "zeit": 1}}}}', encoding="utf-8")
    assert db_pruefung.frueherkennung_faellig(str(merker))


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


def test_loeschlauf_meldet_die_pruefung(tmp_path: Path) -> None:
    gesehen: list[bool] = []
    plan = {"nur_regel": None, "grenze": 10, "purge_keep_days": 10, "kennung": "k", "summe": {"zeilen": 0, "aufrufe": 0}, "entitaeten": [], "gruppen": []}
    lauf = loeschen.Lauf(plan, _db(tmp_path / "a.db"), str(tmp_path / "laeufe"), "t", "manuell", dienst=lambda *a, **k: None,
                         db_pruefung=lambda _abbruch: gesehen.append(lauf.fortschritt["prueft"]))
    lauf.fuehre_aus()
    assert gesehen == [True]
    assert (lauf.fortschritt["prueft"], lauf.prot["status"]) == (False, "fertig")


def _ha_start(pfad: str, run_id: int) -> None:
    con = sqlite3.connect(pfad)
    con.execute("CREATE TABLE IF NOT EXISTS recorder_runs (run_id INTEGER PRIMARY KEY, start TEXT)")
    con.execute("INSERT INTO recorder_runs VALUES (?, ?)", (run_id, f"2026-12-27 {run_id:02d}:00:00"))
    con.commit()
    con.close()


@pytest.fixture
def geprueft(tmp_path: Path) -> tuple[str, str]:
    """Datenbank, deren letzte Prüfung vor einer Übernahme gut war und die seitdem beschädigt ist."""
    db, merker = _db(tmp_path / "a.db"), str(tmp_path / "m.json")
    _ha_start(db, 1)
    db_pruefung.pruefe_uebernahme(db, merker)
    _beschaedige(db)
    return db, merker


def test_gute_pruefung_gilt_fuer_weitere_uebernahmen(geprueft: tuple[str, str]) -> None:
    db_pruefung.pruefe_uebernahme(*geprueft)


def test_loeschlauf_prueft_trotzdem(geprueft: tuple[str, str]) -> None:
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe(*geprueft, False)


def test_uebernahme_prueft_nach_neustart_von_ha(geprueft: tuple[str, str]) -> None:
    _ha_start(geprueft[0], 2)
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe_uebernahme(*geprueft)


def test_uebernahme_prueft_ausgetauschte_datei(geprueft: tuple[str, str]) -> None:
    db = Path(geprueft[0])
    neu = db.with_name("neu.db")
    neu.write_bytes(db.read_bytes())
    neu.replace(db)
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe_uebernahme(*geprueft)


def test_uebernahme_prueft_nach_ablauf(geprueft: tuple[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db_pruefung, "GUT_S", 0)
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe_uebernahme(*geprueft)


def test_uebernahme_prueft_nach_anderer_pruefung(tmp_path: Path) -> None:
    db, merker = _db(tmp_path / "a.db"), str(tmp_path / "m.json")
    _ha_start(db, 1)
    db_pruefung.pruefe_uebernahme(db, merker)
    db_pruefung.pruefe(db, merker, False)
    _beschaedige(db)
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe_uebernahme(db, merker)


def test_gemeldeter_schaden_sperrt_die_uebernahme(tmp_path: Path) -> None:
    db, merker = _db(tmp_path / "a.db"), tmp_path / "m.json"
    _ha_start(db, 1)
    db_pruefung.pruefe_uebernahme(db, str(merker))
    merker.write_text(json.dumps({"schaden": {"text": "x", "zeit": 1, "seit": 1}}), encoding="utf-8")
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe_uebernahme(db, str(merker))


def test_ohne_kennung_wird_immer_geprueft(tmp_path: Path) -> None:
    db, merker = _db(tmp_path / "a.db"), str(tmp_path / "m.json")
    db_pruefung.pruefe_uebernahme(db, merker)
    _beschaedige(db)
    with pytest.raises(db_pruefung.DbSchaden):
        db_pruefung.pruefe_uebernahme(db, merker)
