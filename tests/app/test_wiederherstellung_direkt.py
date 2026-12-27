"""Datenbankdatei ohne Kopie lesen, wenn für die Kopie der Platz fehlt."""
from __future__ import annotations

import contextlib
import os
from pathlib import Path
import sqlite3
from typing import Any

import pytest

import backupquelle
import db_pruefung
import main
import wiederherstellung as wh


@pytest.fixture
def quelle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Datenbankdatei mit Sonderzeichen im Namen; für eine Kopie ist kein Platz."""
    pfad = tmp_path / "share" / "alt #1%41.db"
    pfad.parent.mkdir()
    with contextlib.closing(sqlite3.connect(pfad)) as con:
        con.executescript("""CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY);
            CREATE TABLE statistics (id INTEGER PRIMARY KEY, metadata_id INT, start_ts FLOAT, mean FLOAT);
            INSERT INTO statistics (metadata_id, start_ts, mean) VALUES (1, 0, 20.5);""")
    monkeypatch.setattr(main, "AUSZUG", str(tmp_path / "daten" / "wiederherstellung" / "quelle.db"))
    monkeypatch.setattr(backupquelle, "freier_platz", lambda _ziel: 0)
    return pfad


def _lies(pfad: Path, monkeypatch: pytest.MonkeyPatch, bisher: dict[str, Any] | None = None) -> None:
    auftrag = {"status": "liest", "backup": {"name": pfad.name, "ordner": str(pfad.parent), "datei": pfad.name, "db": True},
               "start": 0.0, "gelesen": 0, "bytes": pfad.stat().st_size, "abbruch": False}
    monkeypatch.setattr(main.Z, "auszug", auftrag)
    main._auszug_lesen(auftrag, str(pfad), None, bisher)


def test_liest_direkt_und_laesst_die_quelle_unberuehrt(quelle: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vorher = quelle.read_bytes()
    alte_kopie = Path(main.AUSZUG)
    alte_kopie.parent.mkdir(parents=True)
    alte_kopie.write_bytes(b"alt")
    _lies(quelle, monkeypatch, {"status": "bereit"})
    assert main.Z.auszug["status"] == "bereit" and main.Z.auszug["direkt"]
    assert not alte_kopie.exists()
    with main._wh_quelle("backup") as con:
        assert con.execute("SELECT mean FROM statistics").fetchall() == [(20.5,)]
    main._auszug_loeschen()
    assert os.listdir(quelle.parent) == [quelle.name] and quelle.read_bytes() == vorher


def test_schaden_laesst_das_vorige_backup_stehen(quelle: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    alte_kopie = Path(main.AUSZUG)
    alte_kopie.parent.mkdir(parents=True)
    alte_kopie.write_bytes(b"alt")
    monkeypatch.setattr(db_pruefung, "befund", lambda *_a: "malformed")
    _lies(quelle, monkeypatch, {"status": "bereit", "backup": {"name": "voriges"}})
    assert main.Z.auszug["backup"]["name"] == "voriges" and "beschädigt" in main.Z.auszug["meldung"]
    assert alte_kopie.exists() and quelle.exists()


def test_geaenderte_datei_muss_neu_gelesen_werden(quelle: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _lies(quelle, monkeypatch)
    os.utime(quelle, (1, 1))
    with pytest.raises(wh.QuelleFehler, match="geändert"):
        main._wh_oeffne("backup")
    assert main.Z.auszug == {"status": "leer"}


def test_verschwundene_datei(quelle: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _lies(quelle, monkeypatch)
    quelle.unlink()
    with pytest.raises(wh.QuelleFehler, match="nicht erreichbar"):
        main._wh_oeffne("backup")


def test_verbindung_reisst_beim_lesen_ab(quelle: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _lies(quelle, monkeypatch)
    with pytest.raises(wh.QuelleFehler, match="ließ sich nicht lesen"), main._wh_quelle("backup"):
        raise sqlite3.OperationalError("disk I/O error")


def test_abbruch_bei_der_pruefung(quelle: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def pruefe(_con: sqlite3.Connection, _tabellen: tuple[str, ...], abbruch: Any) -> None:
        main.Z.auszug["abbruch"] = True
        assert abbruch()
        raise db_pruefung.Abgebrochen
    monkeypatch.setattr(db_pruefung, "befund", pruefe)
    _lies(quelle, monkeypatch, {"status": "leer"})
    assert main.Z.auszug["status"] == "leer" and "fehler" not in main.Z.auszug
    assert quelle.exists()
