"""Backups finden, entschlüsseln und die Datenbank herausziehen – mit künstlichen Backups aus derselben Bibliothek, die HA benutzt."""
import contextlib
import http.server
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import tarfile
import threading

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


def test_voriges_backup_bleibt_bis_das_neue_geprueft_ist(tmp_path, ziel):
    """vor_schreiben gibt den Platz frei: nicht bei falschem Schlüssel, sonst genau einmal vor dem Schreiben."""
    pfad, rufe = _backup(tmp_path / "a.tar", schluessel=SCHLUESSEL, version=3), []
    with pytest.raises(bq.BackupFehler, match="Schlüssel passt nicht"):
        bq.ziehe_db(pfad, "falsch", ziel, vor_schreiben=lambda: rufe.append(os.path.exists(ziel)))
    assert rufe == []
    bq.ziehe_db(pfad, SCHLUESSEL, ziel, vor_schreiben=lambda: rufe.append(os.path.exists(ziel)))
    assert rufe == [False] and os.path.exists(ziel)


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


def test_freier_platz_zaehlt_die_alte_kopie_mit(ziel, monkeypatch):
    monkeypatch.setattr(bq.shutil, "disk_usage", lambda _p: type("U", (), {"free": 5_000_000_000}))
    assert bq.freier_platz(ziel) == 4_000_000_000        # 1 GB bleibt frei
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    with open(ziel, "wb") as f:
        f.truncate(3_000_000)
    assert bq.freier_platz(ziel) == 4_003_000_000


def test_abbruch(tmp_path, ziel):
    pfad, aufrufe = _backup(tmp_path / "a.tar", schluessel=SCHLUESSEL, version=3), []
    with pytest.raises(bq.Abgebrochen):
        bq.ziehe_db(pfad, SCHLUESSEL, ziel, abbruch=lambda: aufrufe.append(1) or len(aufrufe) > 12)
    assert _leer(ziel)


def _recorder_db(pfad, stunde=1_700_000_000 // 3600 * 3600, wal=False):
    con = sqlite3.connect(pfad)
    con.executescript("""CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY); CREATE TABLE statistics (id INTEGER PRIMARY KEY, start_ts FLOAT);
        CREATE INDEX ix_statistics_start_ts ON statistics (start_ts);""")
    if wal:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA wal_autocheckpoint=0")
    con.execute("INSERT INTO statistics (start_ts) VALUES (?)", (stunde,))
    con.commit()
    return con


def test_finde_datenbankdateien(tmp_path):
    ort = tmp_path / "share"
    ort.mkdir()
    for name in ("home-assistant_v2.db", "home-assistant_v2.db.bak", "kopie.sqlite3", "alt #1?.db"):
        _recorder_db(ort / name).close()
    sqlite3.connect(ort / "fremd.db").execute("CREATE TABLE statistics (id)").connection.close()
    (ort / "text.db").write_text("kein SQLite")
    (ort / "leer.db").touch()
    (ort / "kaputt.db").write_bytes(b"SQLite format 3\0" + b"\xff" * 5000)
    for name in ("home-assistant_v2.db-wal", "home-assistant_v2.db-shm", "film.mkv"):
        (ort / name).write_bytes(b"SQLite format 3\0")
    vorher = sorted(os.listdir(ort))
    liste = bq.finde((str(ort),))[str(ort)]
    assert {a["datei"]: a["grund"] for a in liste[5:]} == {
        "fremd.db": "keine Datenbank von Home Assistant", "text.db": "keine SQLite-Datenbank", "leer.db": "die Datei ist leer"}
    assert liste[4]["datei"] == "kaputt.db" and liste[4]["beschaedigt"] and "grund" not in liste[4]
    liste = liste[:4]           # die brauchbaren zuerst
    assert not any("grund" in a for a in liste)
    assert {a["datei"] for a in liste} == {"home-assistant_v2.db", "home-assistant_v2.db.bak", "kopie.sqlite3", "alt #1?.db"}
    assert all(a["db"] and not a["geschuetzt"] and a["datum"] == "2023-11-14T23:00:00+00:00" for a in liste)
    assert sorted(os.listdir(ort)) == vorher        # keine Hilfsdateien neben der Quelle


@pytest.mark.parametrize("wal", [False, True])
def test_datenbankdatei_kopieren(tmp_path, ziel, wal):
    pfad, gelesen = tmp_path / "quelle.db", []
    con = _recorder_db(pfad, wal=wal)
    if not wal:
        con.close()
    vorher = {p.name: p.read_bytes() for p in tmp_path.glob("quelle.db*") if not p.name.endswith("-shm")}
    assert ("quelle.db-wal" in vorher) == wal
    bq.kopiere_datei(str(pfad), ziel, gelesen.append)
    assert gelesen[-1] == sum(map(len, vorher.values()))
    assert os.stat(ziel).st_mode & 0o777 == 0o600 and os.listdir(os.path.dirname(ziel)) == [os.path.basename(ziel)]
    with contextlib.closing(sqlite3.connect(f"file:{ziel}?immutable=1", uri=True)) as kopie:
        assert kopie.execute("SELECT COUNT(*) FROM statistics").fetchone() == (1,)
    assert {n: (tmp_path / n).read_bytes() for n in vorher} == vorher


def test_datenbankdatei_abbruch_und_platz(tmp_path, ziel, monkeypatch):
    pfad = str(tmp_path / "quelle.db")
    _recorder_db(pfad).close()
    with pytest.raises(bq.Abgebrochen):
        bq.kopiere_datei(pfad, ziel, abbruch=lambda: True)
    assert _leer(ziel)
    monkeypatch.setattr(bq, "RESERVE_BYTES", 10 ** 18)
    with pytest.raises(bq.BackupFehler, match="Zu wenig freier"):
        bq.kopiere_datei(pfad, ziel)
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


class _Supervisor(http.server.BaseHTTPRequestHandler):
    """Nachbau der Abrufe; kopiert: kennt der Dienst erst nach dem Neueinlesen; reisst=n bricht die ersten n Downloads nach 1000 Bytes ab."""

    dateien: dict = {}
    anfragen: list = []
    kopiert: dict = {}
    reisst = 0
    teilabrufe = True

    def log_message(self, *_a):
        pass

    def do_GET(self):
        type(self).anfragen.append(self.path)
        if self.headers["Authorization"] != "Bearer geheim":
            return self.send_error(403)
        if self.path == "/backups":
            return self._json({"backups": [{"slug": s, "name": d["name"], "date": d["date"], "content": {"homeassistant": d["ha"]},
                                            "location_attributes": {o: {"protected": True, "size_bytes": len(d["daten"])} for o in d["orte"]}} for s, d in self.dateien.items()]})
        slug = self.path.split("/")[2]
        if self.path.endswith("/info"):
            return self._json({"homeassistant_exclude_database": self.dateien[slug]["ohne_db"]})
        daten = self.dateien[slug]["daten"]
        ab = int(self.headers["Range"].removeprefix("bytes=").rstrip("-")) if self.teilabrufe else 0
        self.send_response(206 if self.teilabrufe else 200)
        self.send_header("Content-Length", str(len(daten) - ab))
        self.end_headers()
        if type(self).reisst > 0:
            type(self).reisst -= 1
            self.wfile.write(daten[ab:ab + 1000])
            self.close_connection = True
            return None
        with contextlib.suppress(ConnectionError):
            self.wfile.write(daten[ab:])
        return None

    def do_POST(self):
        type(self).anfragen.append("POST " + self.path)
        if self.headers["Authorization"] != "Bearer geheim":
            return self.send_error(403)
        self.dateien.update(self.kopiert)
        return self._json({})

    def _json(self, daten):
        inhalt = json.dumps({"result": "ok", "data": daten}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(inhalt)))
        self.end_headers()
        self.wfile.write(inhalt)


@pytest.fixture
def supervisor(tmp_path, monkeypatch, socket_enabled):
    def eintrag(name, *, ha=True, ohne_db=False, orte=(".local",), datum="2026-12-20T03:00:00+01:00"):
        daten = open(_backup(tmp_path / f"{name}.tar", schluessel=SCHLUESSEL, version=3, ohne_db=ohne_db), "rb").read()
        return {"name": name, "date": datum, "ha": ha, "ohne_db": ohne_db, "orte": orte, "daten": daten}
    dienst = type("Dienst", (_Supervisor,), {"anfragen": [], "dateien": {
        "aa11": eintrag("alt", orte=("nas", ".local")), "bb22": eintrag("neu", orte=("nas",), datum="2026-12-24T03:00:00+01:00"),
        "cc33": eintrag("ohne", ohne_db=True), "dd44": eintrag("apps", ha=False)}})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), dienst)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setattr(bq, "SUPERVISOR", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(bq, "_OHNE_DB", {})
    yield dienst
    server.shutdown()
    server.server_close()


def test_finde_ha(supervisor):
    gefunden = bq.finde_ha("geheim")
    assert {o: [(b["datei"], b["name"]) for b in l] for o, l in gefunden.items()} == {"ha:.local": [("aa11", "alt")], "ha:nas": [("bb22", "neu"), ("aa11", "alt")]}
    assert list(gefunden) == ["ha:.local", "ha:nas"]


def test_von_hand_kopiertes_backup_erscheint_nach_dem_neueinlesen(supervisor):
    supervisor.kopiert = {"ee55": supervisor.dateien.pop("bb22")}
    assert "ee55" not in [b["datei"] for b in bq.finde_ha("geheim")["ha:nas"]]
    bq.lies_neu_ein("geheim")
    assert "ee55" in [b["datei"] for b in bq.finde_ha("geheim")["ha:nas"]]
    assert [a for a in supervisor.anfragen if a.startswith("POST")] == ["POST /backups/reload"]


def test_neueinlesen_ist_kein_muss(supervisor):
    bq.lies_neu_ein("falsch")
    bq.lies_neu_ein(None)
    assert supervisor.anfragen == ["POST /backups/reload"]


def test_supervisor_lehnt_ab(supervisor):
    assert bq.finde_ha("falsch") is None and bq.finde_ha(None) is None


def _aus_ha(supervisor, slug="aa11"):
    return bq.AusHa(slug, "nas", len(supervisor.dateien[slug]["daten"]), "geheim")


@pytest.mark.parametrize("reisst", [0, 2])
def test_download_ohne_zwischenkopie(supervisor, tmp_path, ziel, reisst, monkeypatch):
    supervisor.reisst = reisst
    monkeypatch.setattr(bq, "SPRUNG_MAX", 0)
    bq.ziehe_db(_aus_ha(supervisor), SCHLUESSEL, ziel)
    with open(ziel, "rb") as f:
        assert f.read() == DB
    assert os.listdir(os.path.dirname(ziel)) == ["quelle.db"]


def test_download_reisst_dauerhaft_ab(supervisor, ziel, monkeypatch):
    supervisor.dateien["aa11"]["daten"] = supervisor.dateien["aa11"]["daten"][:3000]
    datei = bq.AusHa("aa11", "nas", 50_000, "geheim")
    with pytest.raises(bq.BackupFehler):
        bq.ziehe_db(datei, SCHLUESSEL, ziel)
    assert _leer(ziel)


def test_download_verweigert(supervisor, ziel):
    with pytest.raises(bq.BackupFehler, match="HTTP 403"):
        bq.ziehe_db(bq.AusHa("aa11", "nas", 5000, "falsch"), SCHLUESSEL, ziel)
    assert _leer(ziel)


def test_ohne_teilabrufe_kein_falscher_inhalt(supervisor):
    supervisor.teilabrufe = False
    datei = _aus_ha(supervisor)
    datei.seek(2000)
    with pytest.raises(OSError, match="keine Teilabrufe"):
        datei.read(10)


@pytest.mark.parametrize("pfad", ["/backups/aa11", "/backups/aa11/restore/full", "/backups/new/full", "/backups/reload?x=1", "/backups/reload\n", "/backups/options", "/backups/aa11/info/../restore/full",
                                  "/backups/aa11/download", "/backups/aa11/download?location=nas&x=1", "/core/restart", "/backups/aa11/info\n"])
def test_nur_lesende_abrufe(supervisor, pfad):
    """Die Rolle „backup“ erlaubt mehr, als die App braucht. Alles außer Liste (auch neu einlesen), Angaben und Download bleibt in der App gesperrt."""
    with pytest.raises(ValueError, match="Nicht erlaubt"):
        bq._hole(pfad, "geheim")
    assert supervisor.anfragen == []


def test_eine_einzige_stelle_mit_dem_supervisor_backup():
    """Kein anderes Modul spricht /backups an, und _hole kennt POST nur zum Neueinlesen der Liste."""
    app = Path(bq.__file__).parent
    treffer = [p.name for p in app.glob("*.py") if re.search(r"\"/backups|supervisor/backups", p.read_text(encoding="utf-8")) and p.name != "backupquelle.py"]
    text = Path(bq.__file__).read_text(encoding="utf-8")
    assert treffer == [] and text.count("urlopen(") == 1 and text.count("method=") == 1 and 'method="POST" if pfad == NEU_EINLESEN else "GET"' in text


@pytest.mark.parametrize(("wal", "eng", "direkt"), [
    pytest.param(False, True, True, id="zu_wenig_platz"),
    pytest.param(False, False, False, id="genug_platz"),
    pytest.param(True, True, False, id="mit_wal"),
])
def test_nur_direkt(tmp_path: Path, ziel: str, monkeypatch: pytest.MonkeyPatch, wal: bool, eng: bool, direkt: bool) -> None:
    pfad = tmp_path / "quelle.db"
    with contextlib.closing(_recorder_db(pfad, wal=wal)):
        monkeypatch.setattr(bq, "freier_platz", lambda _ziel: pfad.stat().st_size - eng)
        assert bq.nur_direkt(str(pfad), ziel) is direkt


def test_von_ha_beiseitegelegte_datenbank(tmp_path: Path) -> None:
    """HA hängt den Zusatz auch an die -wal-Datei; aus dem Konfigurationsordner darf sonst nichts in die Auswahl."""
    db = tmp_path / "home-assistant_v2.db"
    for name in (db.name, "zigbee.db", f"{db.name}.corrupt.20261226T100000+0000", f"{db.name}.corrupt.20261227T100000+0000"):
        _recorder_db(tmp_path / name).close()
    (tmp_path / f"{db.name}-wal.corrupt.20261227T100000+0000").write_bytes(b"x" * 100)
    weg = bq.beiseitegelegt(str(db))
    assert [b["datei"] for b in weg] == [f"{db.name}.corrupt.20261227T100000+0000", f"{db.name}.corrupt.20261226T100000+0000"]
    assert weg[0]["zeit"] - weg[1]["zeit"] == 86400
    gefunden = bq.finde((), db=str(db))
    assert {b["datei"]: b["wal"] for b in gefunden[str(tmp_path)]} == {weg[0]["datei"]: True, weg[1]["datei"]: False}


def test_ohne_beiseitegelegte_datenbank(tmp_path: Path) -> None:
    db = tmp_path / "home-assistant_v2.db"
    _recorder_db(db).close()
    assert bq.beiseitegelegt(str(db)) == [] and bq.finde((), db=str(db)) == {}
    assert bq.beiseitegelegt(str(tmp_path / "fehlt" / "x.db")) == []


def test_beiseitegelegte_datenbank_mit_wal_kopieren(tmp_path: Path, ziel: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bq.os, "fchmod", lambda *_a: None, raising=False)
    quelle = tmp_path / "quelle.db"
    con = _recorder_db(quelle, wal=True)
    zusatz = ".corrupt.20261227T100000+0000"
    weg = tmp_path / f"home-assistant_v2.db{zusatz}"
    weg.write_bytes(quelle.read_bytes())
    (tmp_path / f"home-assistant_v2.db-wal{zusatz}").write_bytes((tmp_path / "quelle.db-wal").read_bytes())
    con.close()
    bq.kopiere_datei(str(weg), ziel)
    with contextlib.closing(sqlite3.connect(f"file:{ziel}?immutable=1", uri=True)) as kopie:
        assert kopie.execute("SELECT COUNT(*) FROM statistics").fetchone() == (1,)
