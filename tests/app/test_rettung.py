"""Langzeitstatistik aus beschädigten Dateien: kleine Recorder-Datenbanken bauen, gezielt zerstören, Ergebnis mit dem Original vergleichen."""
from __future__ import annotations

import contextlib
from pathlib import Path
import sqlite3
import struct
from typing import Any, Callable

import pytest

import backupquelle
import main
import rettung
import wiederherstellung as wh

T0 = 1_760_000_400 // 3600 * 3600
STUNDEN = 1500
IDS = {1: "sensor.temperatur", 2: "sensor.zaehler", 3: "sensor.wind", 4: "tibber:energy_consumption"}
SPALTEN = "id INTEGER NOT NULL, created CHAR(0), created_ts FLOAT, metadata_id INTEGER, start CHAR(0), start_ts FLOAT, mean FLOAT, {}min FLOAT, max FLOAT, " \
          "last_reset CHAR(0), last_reset_ts FLOAT, state FLOAT, sum FLOAT{}, PRIMARY KEY (id)"
FELDER = "metadata_id, start_ts, mean, mean_weight, min, max, last_reset_ts, state, sum"


def _baue(pfad: Path, seite: int = 4096, nachgeruestet: bool = False) -> dict[tuple[str, float], tuple[Any, ...]]:
    """Datenbank mit Messwert, Zähler, Winkel und externer Statistik, dazu 5-Minuten-Werte. nachgeruestet: mean_weight kam später als letzte Spalte dazu."""
    aufbau = SPALTEN.format("", "") if nachgeruestet else SPALTEN.format("mean_weight FLOAT, ", "")
    with contextlib.closing(sqlite3.connect(pfad)) as con:
        con.executescript(f"""PRAGMA page_size = {seite}; PRAGMA secure_delete = OFF;
            CREATE TABLE statistics_meta (id INTEGER NOT NULL, statistic_id VARCHAR(255), source VARCHAR(32), unit_of_measurement VARCHAR(255), has_mean BOOLEAN,
                has_sum BOOLEAN, name VARCHAR(255), mean_type SMALLINT NOT NULL, unit_class VARCHAR(255), PRIMARY KEY (id));
            CREATE TABLE statistics ({aufbau});
            CREATE TABLE statistics_short_term ({aufbau});
            CREATE TABLE states (state_id INTEGER PRIMARY KEY, state TEXT, last_updated_ts FLOAT);""")
        for i, sid in IDS.items():
            con.execute("INSERT INTO statistics_meta VALUES (?,?,?,?,NULL,?,NULL,?,NULL)",
                        (i, sid, sid.split(":")[0] if ":" in sid else "recorder", {1: "°C", 3: "°"}.get(i, "kWh"), i in (2, 4), {1: 1, 3: 2}.get(i, 0)))

        def zeile(i: int, t: int, verzug: int, n: int) -> tuple[Any, ...]:
            mittel = {1: (20 + n / 7, None, 19.0, 22), 3: (n * 1.5 % 360, 0.5, None, None)}.get(i, (None,) * 4)
            zaehler = (T0 - 5.5, n * 2, n * 2.25) if i in (2, 4) else (None, None, None)
            return t + verzug, i, t, *mittel, *zaehler
        for n in range(STUNDEN):
            if nachgeruestet and n == STUNDEN // 2:
                con.execute("ALTER TABLE statistics ADD COLUMN mean_weight FLOAT")
                con.execute("ALTER TABLE statistics_short_term ADD COLUMN mean_weight FLOAT")
            felder = FELDER.replace("mean_weight, ", "") if nachgeruestet and n < STUNDEN // 2 else FELDER
            for i in IDS:
                w = zeile(i, T0 + n * 3600, 3610, n)
                w = w if felder == FELDER else w[:4] + w[5:]
                con.execute(f"INSERT INTO statistics (created_ts, {felder}) VALUES ({','.join('?' * len(w))})", w)
                if n >= STUNDEN - 200:
                    for m in range(12):     # nach einer langen Pause trägt HA die 5-Minuten-Werte verspätet nach
                        k = zeile(i, T0 + n * 3600 + m * 300, 9000 if n % 50 < 3 else 310, 7777)
                        con.execute(f"INSERT INTO statistics_short_term (created_ts, {FELDER}) VALUES ({','.join('?' * len(k))})", k)
            con.execute("INSERT INTO states (state, last_updated_ts) VALUES (?, ?)", ("x" * 50, T0 + n * 3600))
        con.executescript("CREATE UNIQUE INDEX ix_statistics_statistic_id_start_ts ON statistics (metadata_id, start_ts); CREATE INDEX ix_statistics_start_ts ON statistics (start_ts);")
        con.commit()
        return _inhalt(con)


def _inhalt(con: sqlite3.Connection) -> dict[tuple[str, float], tuple[Any, ...]]:
    return {(sid, t): tuple(w) for sid, t, *w in con.execute(f"SELECT m.statistic_id, start_ts, {FELDER.split(', ', 2)[2]}, unit_of_measurement, has_sum, mean_type "
                                                             "FROM statistics s JOIN statistics_meta m ON m.id = s.metadata_id")}


def _gerettet(pfad: Path) -> dict[tuple[str, float], tuple[Any, ...]]:
    with contextlib.closing(sqlite3.connect(pfad)) as con:
        assert con.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        return _inhalt(con)


def _seiten(pfad: Path, tabelle: str) -> tuple[int, list[int], list[int]]:
    """(Seitengröße, Verzweigungen, Datenseiten) einer Tabelle"""
    with contextlib.closing(sqlite3.connect(pfad)) as con:
        s = con.execute("PRAGMA page_size").fetchone()[0]
        wurzel = con.execute("SELECT rootpage FROM sqlite_master WHERE name = ?", (tabelle,)).fetchone()[0]
    b = pfad.read_bytes()
    zweige, blaetter, offen = [], [], [wurzel]
    while offen:
        nr = offen.pop()
        seite = b[(nr - 1) * s:nr * s]
        if seite[0] == 5:
            zweige.append(nr)
            offen += rettung._kinder(seite)
        else:
            blaetter.append(nr)
    return s, zweige, sorted(blaetter)


def _ueberschreibe(pfad: Path, ab: int, daten: bytes) -> None:
    with open(pfad, "r+b") as f:
        f.seek(ab)
        f.write(daten)


@pytest.fixture
def ziel(tmp_path: Path) -> Path:
    return tmp_path / "aus" / "quelle.db"


@pytest.mark.parametrize("nachgeruestet", [pytest.param(False, id="heutiger Aufbau"), pytest.param(True, id="Spalte nachgerüstet")])
@pytest.mark.parametrize("seite", [1024, 4096, 16384])
def test_heile_datei_kommt_vollstaendig_heraus(tmp_path: Path, ziel: Path, seite: int, nachgeruestet: bool) -> None:
    quelle = tmp_path / "q.db"
    soll, vorher = _baue(quelle, seite, nachgeruestet), quelle.read_bytes()
    erg = rettung.rette(str(quelle), str(ziel))
    assert _gerettet(ziel) == soll
    assert (erg["entitaeten"], erg["stunden"], erg["von"], erg["bis"]) == (4, 4 * STUNDEN, T0, T0 + (STUNDEN - 1) * 3600)
    assert (erg["ohne_namen"], erg["widerspruch"], erg["unklar"], erg["geloeschte_moeglich"]) == (0, 0, 0, False)
    assert quelle.read_bytes() == vorher and [p.name for p in ziel.parent.iterdir()] == ["quelle.db"]


@pytest.mark.parametrize("seite", [1024, 4096, 16384])
def test_zerstoerter_dateianfang(tmp_path: Path, ziel: Path, seite: int) -> None:
    soll = _baue(tmp_path / "q.db", seite)
    _ueberschreibe(tmp_path / "q.db", 0, bytes(range(100, 200)))
    assert rettung.rette(str(tmp_path / "q.db"), str(ziel))["geloeschte_moeglich"]
    assert _gerettet(ziel) == soll


def test_zerstoerte_datenseite_kostet_nur_ihre_zeilen(tmp_path: Path, ziel: Path) -> None:
    quelle = tmp_path / "q.db"
    soll = _baue(quelle)
    s, _, blaetter = _seiten(quelle, "statistics")
    _ueberschreibe(quelle, (blaetter[5] - 1) * s, bytes(s))
    _ueberschreibe(quelle, (blaetter[9] - 1) * s, bytes(range(256)) * (s // 256))
    ist = _gerettet(ziel) if rettung.rette(str(quelle), str(ziel)) else {}
    assert ist.items() <= soll.items()
    assert 0 < len(soll) - len(ist) < 200


@pytest.mark.parametrize("tabelle", ["statistics", "statistics_short_term"])
def test_zerstoerte_verzweigung(tmp_path: Path, ziel: Path, tabelle: str) -> None:
    """Die Datenseiten hängen dann in der Luft. Verspätet nachgetragene 5-Minuten-Werte dürfen nie als Stundenwert durchgehen."""
    quelle = tmp_path / "q.db"
    soll = _baue(quelle)
    s, zweige, _ = _seiten(quelle, tabelle)
    for z in zweige:
        _ueberschreibe(quelle, (z - 1) * s, bytes(s))
    rettung.rette(str(quelle), str(ziel))
    assert _gerettet(ziel) == soll


def test_beide_verzweigungen_zerstoert(tmp_path: Path, ziel: Path) -> None:
    quelle = tmp_path / "q.db"
    soll = _baue(quelle)
    for tabelle in ("statistics", "statistics_short_term"):
        s, zweige, blaetter = _seiten(quelle, tabelle)
        for z in zweige + (blaetter[-3:] if tabelle == "statistics" else []):
            _ueberschreibe(quelle, (z - 1) * s, bytes(s))
    erg = rettung.rette(str(quelle), str(ziel))
    ist = _gerettet(ziel)
    assert ist.items() <= soll.items() and len(ist) > .9 * len(soll)
    assert erg["stunden"] == len(ist)


def test_abgeschnittene_datei(tmp_path: Path, ziel: Path) -> None:
    quelle = tmp_path / "q.db"
    soll = _baue(quelle)
    quelle.write_bytes(quelle.read_bytes()[:quelle.stat().st_size // 2 + 77])
    rettung.rette(str(quelle), str(ziel))
    ist = _gerettet(ziel)
    assert ist.items() <= soll.items() and ist


def test_quelle_und_ziel_duerfen_gleich_sein(tmp_path: Path) -> None:
    quelle = tmp_path / "q.db"
    soll = _baue(quelle)
    _ueberschreibe(quelle, 0, bytes(100))
    rettung.rette(str(quelle), str(quelle))
    assert _gerettet(quelle) == soll


def test_verlorener_name_wird_gezaehlt_nicht_geraten(tmp_path: Path, ziel: Path) -> None:
    quelle = tmp_path / "q.db"
    soll = _baue(quelle)
    b = quelle.read_bytes()
    quelle.write_bytes(b.replace(b"sensor.wind", b"SENSOR WIND"))
    erg = rettung.rette(str(quelle), str(ziel))
    assert erg["ohne_namen"] == STUNDEN and _gerettet(ziel) == {k: w for k, w in soll.items() if k[0] != "sensor.wind"}


def test_geloeschte_zeilen_kommen_nicht_wieder(tmp_path: Path, ziel: Path) -> None:
    quelle = tmp_path / "q.db"
    _baue(quelle)
    with contextlib.closing(sqlite3.connect(quelle)) as con:
        con.execute("PRAGMA secure_delete = OFF")
        con.execute("DELETE FROM statistics WHERE start_ts < ?", (T0 + 800 * 3600,))
        con.commit()
        soll = _inhalt(con)
    rettung.rette(str(quelle), str(ziel))
    assert _gerettet(ziel) == soll


def test_widerspruechliche_doppelte_stunde_bleibt_weg(tmp_path: Path, ziel: Path) -> None:
    quelle = tmp_path / "q.db"
    soll = _baue(quelle)
    with contextlib.closing(sqlite3.connect(quelle)) as con:
        con.executescript("DROP INDEX ix_statistics_statistic_id_start_ts")
        con.execute("INSERT INTO statistics (created_ts, metadata_id, start_ts, mean) VALUES (?, 1, ?, 99)", (T0 + 3610, T0))
        con.execute(f"INSERT INTO statistics (created_ts, {FELDER}) SELECT created_ts, {FELDER} FROM statistics WHERE metadata_id = 2 AND start_ts = ?", (T0,))
        con.commit()
    erg = rettung.rette(str(quelle), str(ziel))
    del soll["sensor.temperatur", T0]
    assert erg["widerspruch"] == 1 and _gerettet(ziel) == soll


def _fremd(pfad: Path) -> None:
    with contextlib.closing(sqlite3.connect(pfad)) as con:
        con.executescript("CREATE TABLE a (b); INSERT INTO a VALUES ('x');")


def _alt(pfad: Path) -> None:
    with contextlib.closing(sqlite3.connect(pfad)) as con:
        con.executescript("CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY, statistic_id TEXT, source TEXT); CREATE TABLE statistics (id INTEGER PRIMARY KEY, metadata_id INT, start TEXT, mean FLOAT);")


@pytest.mark.parametrize(("baue", "text"), [
    pytest.param(lambda p: p.write_bytes(b"Text" * 5000), "keine SQLite-Datenbank", id="andere Datei"),
    pytest.param(_fremd, "keine Langzeitstatistik von Home Assistant", id="fremde Datenbank"),
    pytest.param(_alt, "zu alten Aufbau", id="alter Aufbau"),
])
def test_nichts_zu_retten(tmp_path: Path, ziel: Path, baue: Callable[[Path], Any], text: str) -> None:
    baue(tmp_path / "q.db")
    with pytest.raises(rettung.NichtRettbar, match=text):
        rettung.rette(str(tmp_path / "q.db"), str(ziel))
    assert not list(ziel.parent.iterdir())


def test_abbruch_und_platz(tmp_path: Path, ziel: Path) -> None:
    _baue(tmp_path / "q.db")
    ziel.parent.mkdir()
    ziel.write_bytes(b"alt")
    with pytest.raises(rettung.Abgebrochen):
        rettung.rette(str(tmp_path / "q.db"), str(ziel), abbruch=lambda: True)

    def voll() -> None:
        raise OSError("voll")
    with pytest.raises(OSError, match="voll"):
        rettung.rette(str(tmp_path / "q.db"), str(ziel), pruefe_platz=voll)
    assert [p.name for p in ziel.parent.iterdir()] == ["quelle.db"] and ziel.read_bytes() == b"alt"


def test_varint_mit_neun_byte() -> None:
    assert rettung._varint(b"\xff" * 9, 0) == (2 ** 64 - 1, 9)
    assert rettung._varint(struct.pack("BB", 0x81, 0x00), 0) == (128, 2)


def test_messwertart_vor_einfuehrung_der_spalte(tmp_path: Path, ziel: Path) -> None:
    """Fehlt mean_type, gilt has_mean, sonst hielte der Import jeden Messwert für eine Statistik ohne Mittelwert."""
    quelle = tmp_path / "q.db"
    _baue(quelle)
    with contextlib.closing(sqlite3.connect(quelle)) as con:
        con.executescript("UPDATE statistics_meta SET has_mean = (mean_type = 1); ALTER TABLE statistics_meta DROP COLUMN mean_type;")
    rettung.rette(str(quelle), str(ziel))
    with contextlib.closing(sqlite3.connect(ziel)) as con:
        assert dict(con.execute("SELECT id, mean_type FROM statistics_meta")) == {1: 1, 2: 0, 3: 0, 4: 0}


def _lies(quelle: Path, monkeypatch: pytest.MonkeyPatch, ziel: Path, platz: int = 10 ** 12) -> dict[str, Any]:
    angaben = backupquelle._angaben_db(str(quelle))
    auftrag = {"status": "liest", "backup": {**angaben, "ordner": str(quelle.parent), "datei": quelle.name}, "start": 0.0, "gelesen": 0,
               "bytes": quelle.stat().st_size, "abbruch": False}
    monkeypatch.setattr(main, "AUSZUG", str(ziel))
    monkeypatch.setattr(main.Z, "auszug", auftrag)
    monkeypatch.setattr(backupquelle, "freier_platz", lambda _ziel: platz)
    main._auszug_lesen(auftrag, str(quelle), None, None)
    return main.Z.auszug


@pytest.mark.parametrize("platz", [pytest.param(10 ** 12, id="mit Kopie"), pytest.param(0, id="direkt")])
@pytest.mark.parametrize("schaden", ["kopf", "seite", "index"])
def test_beschaedigte_quelle_wird_zur_heilen(tmp_path: Path, ziel: Path, monkeypatch: pytest.MonkeyPatch, schaden: str, platz: int) -> None:
    quelle = tmp_path / "home-assistant_v2.db.corrupt.2026"
    soll = _baue(quelle)
    s, _, blaetter = _seiten(quelle, "statistics")
    with contextlib.closing(sqlite3.connect(quelle)) as con:
        index = con.execute("SELECT rootpage FROM sqlite_master WHERE name = 'ix_statistics_statistic_id_start_ts'").fetchone()[0]
    ab, laenge = {"kopf": (0, 100), "seite": ((blaetter[7] - 1) * s, s), "index": ((index - 1) * s, s)}[schaden]
    _ueberschreibe(quelle, ab, bytes(laenge))
    vorher = quelle.read_bytes()
    a = _lies(quelle, monkeypatch, ziel, platz)
    assert a["status"] == "bereit" and not a["direkt"] and a["rettung"]["stunden"] > .9 * len(soll)
    with main._wh_quelle("backup") as con:
        assert _inhalt(con).items() <= soll.items()
        assert wh._meta(con, "sensor.temperatur") == {"id": 1, "einheit": "°C", "zaehler": False, "mittelwertart": 1, "klasse": None, "name": None}
    assert quelle.read_bytes() == vorher and [p.name for p in ziel.parent.iterdir()] == ["quelle.db"]


def test_heile_quelle_braucht_keine_rettung(tmp_path: Path, ziel: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _baue(tmp_path / "q.db")
    a = _lies(tmp_path / "q.db", monkeypatch, ziel)
    assert a["status"] == "bereit" and "rettung" not in a


def test_auswahl_nennt_beschaedigte_dateien(tmp_path: Path) -> None:
    """Beschädigte sind wählbar und stehen hinter den heilen, fremde Dateien bleiben unbrauchbar."""
    for name in ("heil.db", "kaputt.db"):
        _baue(tmp_path / name)
    _ueberschreibe(tmp_path / "kaputt.db", 0, bytes(100))
    (tmp_path / "Thumbs.db").write_bytes(b"\xd0\xcf\x11\xe0" * 5000)
    liste = backupquelle.finde((str(tmp_path),))[str(tmp_path)]
    assert [(b["name"], b.get("beschaedigt"), b.get("grund")) for b in liste] == [
        ("heil.db", None, None), ("kaputt.db", True, None), ("Thumbs.db", None, "keine SQLite-Datenbank")]


def test_wal_datei_macht_beschaedigte_quelle_wieder_heil(tmp_path: Path, ziel: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Absturz beim Zurückschreiben: Die Hauptdatei ist halb überschrieben, die -wal-Datei enthält alle Seiten."""
    vorlage, quelle = tmp_path / "vorlage.db", tmp_path / "q.db"
    soll = _baue(vorlage)
    with contextlib.closing(sqlite3.connect(vorlage)) as con:
        con.execute("PRAGMA journal_mode = WAL")
        con.execute("PRAGMA wal_autocheckpoint = 0")
        con.execute("VACUUM")
        quelle.write_bytes(vorlage.read_bytes())
        (tmp_path / "q.db-wal").write_bytes((tmp_path / "vorlage.db-wal").read_bytes())
    _ueberschreibe(quelle, 100, bytes(8000))
    a = _lies(quelle, monkeypatch, ziel)
    assert a["backup"]["beschaedigt"] and a["status"] == "bereit" and "rettung" not in a
    with main._wh_quelle("backup") as con:
        assert _inhalt(con) == soll


def test_unbrauchbare_wal_datei_wird_genannt(tmp_path: Path, ziel: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    quelle = tmp_path / "q.db"
    soll = _baue(quelle)
    _ueberschreibe(quelle, 0, bytes(100))
    (tmp_path / "q.db-wal").write_bytes(b"x" * 5000)
    a = _lies(quelle, monkeypatch, ziel)
    assert a["status"] == "bereit" and a["rettung"]["ohne_wal"] and a["rettung"]["stunden"] == len(soll)


def test_nachgetragene_stunden_auf_losen_seiten(tmp_path: Path, ziel: Path) -> None:
    """Importierte Stunden entstehen lange nach ihrer Zeit. Mehrere Stunden auf einer Seite ohne andere Minuten gibt es nur in der Langzeitstatistik."""
    quelle = tmp_path / "q.db"
    _baue(quelle)
    with contextlib.closing(sqlite3.connect(quelle)) as con:
        con.execute("UPDATE statistics SET created_ts = start_ts + 90000")
        con.commit()
        soll = _inhalt(con)
    for tabelle in ("statistics", "statistics_short_term"):
        s, zweige, _ = _seiten(quelle, tabelle)
        for z in zweige:
            _ueberschreibe(quelle, (z - 1) * s, bytes(s))
    erg = rettung.rette(str(quelle), str(ziel))
    assert _gerettet(ziel) == soll and erg["widerspruch"] == 0
