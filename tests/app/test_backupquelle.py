"""Backups finden, entschlüsseln und die Datenbank herausziehen – mit künstlichen Backups aus derselben Bibliothek, die HA benutzt."""
import io
import json
import os
import tarfile

import pytest
from securetar import SecureTarArchive

import backupquelle as bq

SCHLUESSEL = "ABCD-EFGH-IJKL"
DB = os.urandom(3 * bq.BLOCK + 17)


def _anhaengen(tar, name, daten):
    eintrag = tarfile.TarInfo(name)
    eintrag.size = len(daten)
    tar.addfile(eintrag, io.BytesIO(daten))


def _backup(pfad, *, schluessel=None, version=None, datum="2026-12-20T03:00:00+01:00", ohne_db=False, name="Test"):
    """Aufbau wie beim Supervisor: backup.json offen, darin homeassistant.tar.gz mit data/home-assistant_v2.db."""
    with SecureTarArchive(pfad, "w", password=schluessel, create_version=version) as archiv:
        _anhaengen(archiv.tar, "./backup.json", json.dumps({
            "name": name, "date": datum, "protected": bool(schluessel), "homeassistant": {"version": "2026.12.3", "exclude_database": ohne_db}}).encode())
        dateien = {"data/configuration.yaml": b"x", **({} if ohne_db else {bq.DB_NAME: DB})}
        if schluessel:
            with archiv.create_tar("./homeassistant.tar.gz", gzip=True) as innen:
                for n, daten in dateien.items():
                    _anhaengen(innen, n, daten)
        else:
            puffer = io.BytesIO()
            with tarfile.open(fileobj=puffer, mode="w:gz") as innen:
                for n, daten in dateien.items():
                    _anhaengen(innen, n, daten)
            _anhaengen(archiv.tar, "./homeassistant.tar.gz", puffer.getvalue())
    return str(pfad)


@pytest.fixture
def ziel(tmp_path):
    return str(tmp_path / "daten" / "quelle.db")


@pytest.mark.parametrize(("schluessel", "version"), [(SCHLUESSEL, 3), (SCHLUESSEL, 2), (None, None)])
def test_datenbank_kommt_unveraendert_heraus(tmp_path, ziel, schluessel, version):
    pfad = _backup(tmp_path / "a.tar", schluessel=schluessel, version=version)
    gelesen = []
    bq.ziehe_db(pfad, schluessel, ziel, gelesen.append)
    with open(ziel, "rb") as f:
        assert f.read() == DB
    assert os.stat(ziel).st_mode & 0o777 == 0o600
    assert 0 < max(gelesen) <= os.path.getsize(pfad)


def _leer(ziel):
    return not os.path.exists(os.path.dirname(ziel)) or os.listdir(os.path.dirname(ziel)) == []


def test_falscher_schluessel(tmp_path, ziel):
    pfad = _backup(tmp_path / "a.tar", schluessel=SCHLUESSEL, version=3)
    with pytest.raises(bq.BackupFehler, match="Schlüssel passt nicht"):
        bq.ziehe_db(pfad, "falsch", ziel)
    assert _leer(ziel)


def test_backup_ohne_datenbank(tmp_path, ziel):
    with pytest.raises(bq.BackupFehler, match="keine Datenbank"):
        bq.ziehe_db(_backup(tmp_path / "a.tar", ohne_db=True), None, ziel)
    assert _leer(ziel)


@pytest.mark.parametrize(("schluessel", "version"), [(SCHLUESSEL, 3), (SCHLUESSEL, 2), (None, None)])
def test_abgeschnittenes_backup_hinterlaesst_nichts(tmp_path, ziel, schluessel, version):
    pfad = _backup(tmp_path / "a.tar", schluessel=schluessel, version=version)
    os.truncate(pfad, os.path.getsize(pfad) // 2)
    with pytest.raises(bq.BackupFehler):
        bq.ziehe_db(pfad, schluessel, ziel)
    assert _leer(ziel)


def test_zu_wenig_platz(tmp_path, ziel, monkeypatch):
    monkeypatch.setattr(bq, "RESERVE_BYTES", 1 << 60)
    with pytest.raises(bq.BackupFehler, match="Zu wenig freier Speicherplatz"):
        bq.ziehe_db(_backup(tmp_path / "a.tar"), None, ziel)
    assert _leer(ziel)


def test_abbruch(tmp_path, ziel):
    pfad, aufrufe = _backup(tmp_path / "a.tar", schluessel=SCHLUESSEL, version=3), []
    with pytest.raises(bq.Abgebrochen):
        bq.ziehe_db(pfad, SCHLUESSEL, ziel, abbruch=lambda: aufrufe.append(1) or len(aufrufe) > 12)
    assert _leer(ziel)


def test_finde_nur_backups_mit_datenbank(tmp_path):
    nas = tmp_path / "share" / "nas" / "ha"
    for ordner in (nas, tmp_path / "share" / "@eaDir", tmp_path / "backup"):
        ordner.mkdir(parents=True)
    _backup(nas / "alt.tar", datum="2026-01-01T03:00:00+01:00", name="alt")
    _backup(nas / "neu.tar", datum="2026-12-01T03:00:00+01:00", name="neu", schluessel=SCHLUESSEL, version=3)
    _backup(nas / "ohne.tar", ohne_db=True)
    _backup(tmp_path / "share" / "@eaDir" / "versteckt.tar")
    (tmp_path / "backup" / "muell.tar").write_bytes(b"kein tar")
    gefunden = bq.finde((str(tmp_path / "backup"), str(tmp_path / "share"), str(tmp_path / "fehlt")))
    assert {o: [(b["name"], b["geschuetzt"]) for b in liste] for o, liste in gefunden.items()} == {str(nas): [("neu", True), ("alt", False)]}
