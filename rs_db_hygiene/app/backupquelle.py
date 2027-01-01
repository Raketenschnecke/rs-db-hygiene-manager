"""Quellen der Wiederherstellung finden und deren Datenbank in den Datenordner der App holen: Home-Assistant-Backups und Datenbankdateien.
CSV-Dateien findet es auch, gelesen werden sie in csvquelle.py.

Die Backups kommen vom Supervisor (lokal und auf Netzwerkspeichern, die HA kennt), dazu .tar-Dateien und
einzelne SQLite-Dateien des Recorders unter /share. Die Rolle „backup“
dürfte beim Supervisor auch löschen und wiederherstellen. Deshalb geht jede Anfrage durch _hole(): nur Liste, Angaben, Download und das
Neueinlesen der Liste.
Entschlüsselt wird stückweise im Arbeitsspeicher; auf die Platte kommt nur die Datenbank, im Datenordner der App. Der Schlüssel wird
weder gespeichert noch protokolliert.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import contextlib
from datetime import datetime, timezone
import http.client
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tarfile
from typing import IO, Any, Callable
import urllib.error
from urllib.parse import quote
import urllib.request
import zlib

import csvquelle
import rettung

_LOG = logging.getLogger("backupquelle")

ORTE = ("/share",)
SUPERVISOR = "http://supervisor"
ERLAUBT = re.compile(r"/backups(/[A-Za-z0-9_-]+/(info|download\?location=[^/&?#]+))?")
NEU_EINLESEN = "/backups/reload"    # der Supervisor sucht nach Dateien, ändert an den Backups nichts; einzige Anfrage per POST
HA = "ha:"                          # so beginnen die Ordner-Kennungen der Speicherorte, die der Supervisor nennt
LOKAL = ".local"
TIMEOUT_S = 60
VERSUCHE = 3                        # so oft wird ein abgerissener Download an derselben Stelle fortgesetzt
SPRUNG_MAX = 1 << 20                # kürzere Sprünge nach vorn liest die App einfach mit
TIEFE_MAX = 5                       # Unterordner je Ort
RESERVE_BYTES = 1_000_000_000       # bleibt nach dem Herausziehen mindestens frei
BLOCK = 1 << 20
INNEN = ("homeassistant.tar.gz", "homeassistant.tar")
DB_NAME = "data/home-assistant_v2.db"
DB_DATEI = re.compile(r"\.(db|sqlite3?)(\..+)?(?<!-wal)(?<!-shm)(?<!-journal)$", re.IGNORECASE)      # auch umbenannte Kopien wie …db.bak
DB_KOPF = b"SQLite format 3\0"
BEISEITE = ".corrupt."             # so benennt HA eine beschädigte Datenbank um: home-assistant_v2.db.corrupt.<Zeit>

_GELESEN: dict[str, tuple[tuple[int, int], dict[str, Any] | None]] = {}     # Pfad → (Größe und Zeit der Datei, Angaben)


KEIN_ZUGRIFF = "die Datei lässt sich nicht öffnen"
_OHNE_DB: dict[str, bool] = {}      # Kennung eines Backups beim Supervisor → ohne Datenbank


class BackupFehler(Exception):
    """Backup nicht nutzbar; der Text erscheint in der Oberfläche."""


class DateiBeschaedigt(BackupFehler):
    """Datenbankdatei beschädigt; ihre Langzeitdaten lassen sich vielleicht noch retten."""


class Abgebrochen(BackupFehler):
    """Vom User abgebrochen."""


def _angaben(pfad: str) -> dict[str, Any] | None:
    """Name, Datum und Inhalt laut backup.json (immer unverschlüsselt); None, wenn die Datei kein HA-Backup ist."""
    try:
        with tarfile.open(pfad, "r:") as tar:
            eintrag = next((m for m in tar if m.name in ("./backup.json", "backup.json")), None)
            if eintrag is None:
                return None
            d = json.load(tar.extractfile(eintrag))
        ha = d.get("homeassistant") or {}
        return {"name": str(d.get("name") or Path(pfad).stem), "datum": str(d["date"]), "geschuetzt": bool(d.get("protected")),
                "mit_db": bool(ha) and not ha.get("exclude_database")}
    except (OSError, tarfile.TarError, ValueError, KeyError, AttributeError) as e:
        _LOG.info("Kein lesbares HA-Backup: %s (%s)", pfad, type(e).__name__)
        return None


def _angaben_db(pfad: str) -> dict[str, Any]:
    """Name und Datum einer einzelnen Datenbankdatei; ist sie nicht zu gebrauchen, steht in „grund“, warum. Mit „beschaedigt“ ist sie nur noch
    über rettung.py lesbar, wie viel darin steckt, zeigt sich erst dort. Geöffnet wird sie nur lesend und
    ohne Hilfsdateien daneben anzulegen. Als Datum zählt die letzte Stunde darin, denn die Dateizeit ist oft nur die der Kopie."""
    name = os.path.basename(pfad)

    def unbrauchbar(grund: str) -> dict[str, Any]:
        _LOG.info("Datenbankdatei nicht zu gebrauchen: %s (%s)", pfad, grund)
        return {"name": name, "datum": datetime.fromtimestamp(0, tz=timezone.utc).isoformat(), "geschuetzt": False, "mit_db": True, "db": True, "grund": grund}

    def beschaedigt() -> dict[str, Any]:
        return {"name": name, "datum": datetime.fromtimestamp(os.path.getmtime(pfad), tz=timezone.utc).isoformat(), "geschuetzt": False, "mit_db": True, "db": True,
                "beschaedigt": True}

    try:
        with open(pfad, "rb") as f:
            kopf = f.read(len(DB_KOPF))
            if not kopf:
                return unbrauchbar("die Datei ist leer")
            if kopf != DB_KOPF:
                return beschaedigt() if rettung.seitengroesse(f, os.path.getsize(pfad)) else unbrauchbar("keine SQLite-Datenbank")
        with contextlib.closing(sqlite3.connect(f"file:{quote(pfad)}?mode=ro&immutable=1", uri=True)) as con:
            namen = {z[0] for z in con.execute("SELECT name FROM sqlite_master")}
            if not {"statistics", "statistics_meta"} <= namen:
                return unbrauchbar("keine Datenbank von Home Assistant")
            # ohne diesen Index läse SQLite über das Netzlaufwerk die ganze Tabelle
            stand = con.execute("SELECT MAX(start_ts) FROM statistics").fetchone()[0] if "ix_statistics_start_ts" in namen else None
        zeit = stand + 3600 if stand else os.path.getmtime(pfad)
        return {"name": name, "datum": datetime.fromtimestamp(zeit, tz=timezone.utc).isoformat(), "geschuetzt": False, "mit_db": True, "db": True}
    except OSError:
        return unbrauchbar(KEIN_ZUGRIFF)
    except (sqlite3.Error, ValueError, OverflowError):
        return beschaedigt()


def _angaben_csv(pfad: str) -> dict[str, Any] | None:
    """Angaben zu einer CSV-Datei mit Langzeitdaten. Fremde CSV-Dateien erscheinen nur direkt im Ordner „share“, mit dem Grund; auf einem
    eingebundenen Netzlaufwerk können Tausende liegen."""
    try:
        erkannt, grund = csvquelle.befund(pfad)
        zeit = os.path.getmtime(pfad)
    except OSError:
        erkannt, grund, zeit = True, KEIN_ZUGRIFF, 0
    if not erkannt and os.path.dirname(pfad) not in ORTE:
        return None
    return {"name": os.path.basename(pfad), "datum": datetime.fromtimestamp(zeit, tz=timezone.utc).isoformat(), "geschuetzt": False, "mit_db": True, "csv": True,
            **({"grund": grund} if grund else {})}


def _wal_pfad(pfad: str) -> str:
    """Legt HA eine beschädigte Datenbank beiseite, hängt es den Zusatz auch an die -wal-Datei: x.db-wal.corrupt.<Zeit>."""
    stamm, zusatz, zeit = pfad.rpartition(BEISEITE)
    return f"{stamm}-wal{zusatz}{zeit}" if zusatz else pfad + "-wal"


def _wal(pfad: str) -> int:
    """Größe der -wal-Datei daneben. Darin stehen Änderungen, die noch nicht in der Datenbankdatei sind (Kopie bei laufendem HA)."""
    try:
        return os.path.getsize(_wal_pfad(pfad))
    except OSError:
        return 0


def _lies(pfad: str) -> dict[str, Any] | None:
    """Angaben zu einer Datei; unveränderte Dateien werden nicht noch einmal geöffnet."""
    try:
        st = os.stat(pfad)
    except OSError:
        return None
    stempel = (st.st_size, st.st_mtime_ns)
    if _GELESEN.get(pfad, (None,))[0] != stempel or (_GELESEN[pfad][1] or {}).get("grund") == KEIN_ZUGRIFF:
        _GELESEN[pfad] = (stempel, _angaben(pfad) if pfad.endswith(".tar") else _angaben_csv(pfad) if pfad.lower().endswith(".csv") else _angaben_db(pfad))
    a = _GELESEN[pfad][1]
    wal = _wal(pfad) if a and a.get("db") else 0
    return a and {**a, "datei": os.path.basename(pfad), "bytes": st.st_size + wal, "wal": bool(wal)}


def _dateien(orte: tuple[str, ...]) -> dict[str, list[str]]:
    """{Ordner: [Pfade der .tar-, .csv- und Datenbankdateien]}; versteckte Ordner und Systemordner von NAS-Geräten (@…, #…) bleiben außen vor."""
    out: dict[str, list[str]] = {}
    for ort in orte:
        for ordner, unter, dateien in os.walk(ort):
            tiefe = len(Path(ordner).relative_to(ort).parts)
            unter[:] = [] if tiefe >= TIEFE_MAX else sorted(u for u in unter if u[0] not in ".@#")
            if treffer := [os.path.join(ordner, d) for d in sorted(dateien) if d.endswith(".tar") or d.lower().endswith(".csv") or DB_DATEI.search(d)]:
                out[ordner] = treffer
    return out


def beiseitegelegt(db: str) -> list[dict[str, Any]]:
    """Datenbanken, die HA wegen eines Schadens umbenannt hat, neueste zuerst: {datei, bytes, zeit}. HA beginnt danach mit einer leeren."""
    out = []
    try:
        with os.scandir(os.path.dirname(db)) as eintraege:
            for e in eintraege:
                if e.name.startswith(os.path.basename(db) + BEISEITE) and e.is_file():
                    st = e.stat()
                    try:
                        zeit = datetime.fromisoformat(e.name.rpartition(BEISEITE)[2]).timestamp()
                    except ValueError:
                        zeit = st.st_mtime
                    out.append({"datei": e.name, "bytes": st.st_size, "zeit": zeit})
    except OSError as e:
        _LOG.warning("Ordner der Datenbank nicht lesbar: %s", e)
    return sorted(out, key=lambda b: b["zeit"], reverse=True)


def finde(orte: tuple[str, ...] = ORTE, db: str | None = None) -> dict[str, list[dict[str, Any]]]:
    """{Ordner: [Backups mit Datenbank und Datenbankdateien, neueste zuerst]}, nur Ordner mit mindestens einem Eintrag.
    Beschädigte Datenbankdateien und CSV-Dateien stehen dahinter; am Ende die, die nicht zu gebrauchen sind, mit einem „grund“. Aus dem Ordner der laufenden Datenbank `db`
    kommen nur die beiseitegelegten dazu."""
    je_ordner = _dateien(orte)
    if db and (weg := beiseitegelegt(db)):
        je_ordner[os.path.dirname(db)] = [os.path.join(os.path.dirname(db), b["datei"]) for b in weg]
    pfade = [p for liste in je_ordner.values() for p in liste]
    with ThreadPoolExecutor(8) as pool:         # über ein Netzlaufwerk zählt vor allem die Wartezeit je Datei
        angaben = dict(zip(pfade, pool.map(_lies, pfade)))
    out = {}
    for ordner, liste in je_ordner.items():
        if mit_db := [a for p in liste if (a := angaben[p]) and a["mit_db"]]:
            out[ordner] = sorted(mit_db, key=lambda a: ("grund" not in a, "csv" not in a, "beschaedigt" not in a, a["datum"]), reverse=True)
    return out


def _hole(pfad: str, token: str, ab: int | None = None) -> http.client.HTTPResponse:
    """Einziger Weg zu den Backups des Supervisors, ändert dort nie etwas. ab = Startposition eines Downloads."""
    if pfad != NEU_EINLESEN and not ERLAUBT.fullmatch(pfad):
        raise ValueError(f"Nicht erlaubt: {pfad}")
    kopf = {"Authorization": f"Bearer {token}", **({} if ab is None else {"Range": f"bytes={ab}-"})}
    return urllib.request.urlopen(urllib.request.Request(SUPERVISOR + pfad, headers=kopf, method="POST" if pfad == NEU_EINLESEN else "GET"), timeout=TIMEOUT_S)


def _angaben_ha(pfad: str, token: str) -> dict[str, Any]:
    with _hole(pfad, token) as r:
        return json.load(r)["data"]


def lies_neu_ein(token: str | None) -> None:
    """Liste des Supervisors auffrischen: Von selbst sucht er nur beim Start und alle 20 Stunden nach von Hand kopierten Dateien."""
    if not token:
        return
    try:
        _hole(NEU_EINLESEN, token).close()
    except (OSError, http.client.HTTPException) as e:
        _LOG.warning("Der Supervisor liest die Backups nicht neu ein, die Liste kann älter sein: %s", e)


def finde_ha(token: str | None) -> dict[str, list[dict[str, Any]]] | None:
    """Wie finde(), aber was der Supervisor kennt: {„ha:<Speicherort>“: [...]}. None, wenn er nicht antwortet."""
    def ohne_db(slug: str) -> bool:
        if slug not in _OHNE_DB:
            try:
                _OHNE_DB[slug] = bool(_angaben_ha(f"/backups/{slug}/info", token).get("homeassistant_exclude_database"))
            except (OSError, http.client.HTTPException, ValueError, KeyError):
                return True         # inzwischen gelöscht oder nicht lesbar
        return _OHNE_DB[slug]

    if not token:
        return None
    try:
        liste = [b for b in _angaben_ha("/backups", token)["backups"] if b["content"]["homeassistant"]]
        with ThreadPoolExecutor(8) as pool:
            ohne = list(pool.map(ohne_db, [b["slug"] for b in liste]))
        out: dict[str, list[dict[str, Any]]] = {}
        for b in (b for b, o in zip(liste, ohne) if not o):
            for ort, a in b["location_attributes"].items():
                out.setdefault(HA + ort, []).append({"name": b["name"] or b["slug"], "datum": b["date"], "geschuetzt": bool(a["protected"]),
                                                     "mit_db": True, "datei": b["slug"], "bytes": a["size_bytes"]})
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
        _LOG.warning("Der Supervisor gibt die Backups nicht heraus: %s", e)
        return None
    return {o: sorted(l, key=lambda a: a["datum"], reverse=True) for o, l in sorted(out.items(), key=lambda x: (x[0] != HA + LOKAL, x[0]))}


class AusHa:
    """Backup beim Supervisor als Datei. Gelesen wird direkt aus dem Download, ohne Zwischenkopie; Sprünge gehen über Teilabrufe."""

    def __init__(self, slug: str, ort: str, groesse: int, token: str) -> None:
        self._pfad, self._groesse, self._token = f"/backups/{slug}/download?location={quote(ort, safe='')}", groesse, token
        self._pos = self._strom_pos = 0
        self._strom: http.client.HTTPResponse | None = None

    def __enter__(self) -> AusHa:
        return self

    def __exit__(self, *_a: object) -> None:
        self.close()

    def close(self) -> None:
        if self._strom:
            self._strom.close()
        self._strom = None

    def tell(self) -> int:
        return self._pos

    def seek(self, pos: int, woher: int = os.SEEK_SET) -> int:
        self._pos = max(0, pos + {os.SEEK_SET: 0, os.SEEK_CUR: self._pos, os.SEEK_END: self._groesse}[woher])
        return self._pos

    def _verbinde(self) -> http.client.HTTPResponse:
        if self._strom and 0 <= self._pos - self._strom_pos <= SPRUNG_MAX:
            if self._pos > self._strom_pos:
                self._strom_pos += len(self._strom.read(self._pos - self._strom_pos))
            if self._pos == self._strom_pos:
                return self._strom
        self.close()
        self._strom = _hole(self._pfad, self._token, self._pos)
        if self._strom.status != 206 and self._pos:
            raise OSError("Der Supervisor liefert keine Teilabrufe")
        self._strom_pos = self._pos
        return self._strom

    def read(self, n: int = -1) -> bytes:
        ende = self._groesse if n < 0 else min(self._groesse, self._pos + n)
        teile, fehler = [], 0
        while self._pos < ende:
            try:
                teil = self._verbinde().read(ende - self._pos)
            except urllib.error.HTTPError as e:
                raise BackupFehler(f"Der Supervisor gibt das Backup nicht heraus (HTTP {e.code}).") from e
            except (OSError, http.client.HTTPException) as e:
                teil, grund = b"", e
            else:
                grund = OSError("Verbindung zum Supervisor abgerissen")
            if teil:
                teile.append(teil)
                self._pos += len(teil)
                self._strom_pos = self._pos
                fehler = 0
                continue
            self.close()
            fehler += 1
            if fehler >= VERSUCHE:
                raise OSError(str(grund)) from grund
        return b"".join(teile)


class _Zaehlend:
    """Datei des Backups, die den Lesefortschritt meldet und den Abbruch durchreicht."""

    def __init__(self, datei: IO[bytes] | AusHa, melde: Callable[[int], None], abbruch: Callable[[], bool]) -> None:
        self._datei, self._melde, self._abbruch = datei, melde, abbruch

    def read(self, n: int = -1) -> bytes:
        if self._abbruch():
            raise Abgebrochen("Abgebrochen.")
        daten = self._datei.read(n)
        self._melde(self._datei.tell())
        return daten

    def seek(self, *a: int) -> int:
        return self._datei.seek(*a)

    def tell(self) -> int:
        return self._datei.tell()


def freier_platz(ziel: str) -> int:
    """Wie groß eine Datenbank höchstens sein darf, damit sie nach `ziel` passt. Die Datei, die dort schon liegt, macht vorher Platz."""
    ordner = os.path.dirname(ziel)
    while not os.path.isdir(ordner):
        ordner = os.path.dirname(ordner)
    alt = os.path.getsize(ziel) if os.path.exists(ziel) else 0
    return max(0, shutil.disk_usage(ordner).free + alt - RESERVE_BYTES)


def nur_direkt(quelle: str, ziel: str) -> bool:
    """Ob die Datenbankdatei ohne Kopie gelesen werden muss, weil der Platz fehlt. Mit einer -wal-Datei daneben geht das nicht: Beim direkten
    Lesen blieben deren Änderungen unbemerkt weg."""
    return not _wal(quelle) and os.path.getsize(quelle) > freier_platz(ziel)


def wal_einarbeitbar(quelle: str, ziel: str) -> bool:
    """Eine beschädigt wirkende Datei kann mit ihrer -wal-Datei zusammen heil sein, etwa nach einem Absturz beim Zurückschreiben der Änderungen."""
    return bool(_wal(quelle)) and os.path.getsize(quelle) + _wal(quelle) <= freier_platz(ziel)


def stempel(pfad: str) -> tuple[int, int, int]:
    """Ändert sich, sobald jemand die Datei austauscht oder in die Datenbank schreibt."""
    st = os.stat(pfad)
    return st.st_size, st.st_mtime_ns, _wal(pfad)


def pruefe_reserve(ziel: str) -> None:
    """Beim Retten und bei CSV-Dateien steht die Größe des Ergebnisses vorher nicht fest, deshalb wird unterwegs geprüft."""
    if shutil.disk_usage(os.path.dirname(ziel)).free < RESERVE_BYTES:
        raise BackupFehler("Zu wenig freier Speicherplatz, um die Langzeitdaten zu lesen. Mindestens 1 GB muss frei bleiben.")


def _pruefe_platz(ziel: str, bedarf: int, aus_backup: bool = False) -> None:
    frei = shutil.disk_usage(os.path.dirname(ziel)).free
    if frei < bedarf + RESERVE_BYTES:
        gross, da, rest = (f"{n / 1e9:.1f}".replace(".", ",") for n in (bedarf, frei, RESERVE_BYTES))
        if aus_backup:
            raise BackupFehler(f"Zu wenig freier Speicherplatz: Die Datenbank ist {gross} GB groß, frei sind {da} GB. Mindestens {rest} GB müssen danach frei bleiben.\n"
                               "Läuft Home Assistant in einer VM, vergrößere am einfachsten deren Festplatte. Sonst geht es so: Lade das Backup in Home Assistant herunter und entpacke es auf dem PC. Die Datei home-assistant_v2.db liegt darin in homeassistant.tar.gz im Ordner data. Lege sie auf einen Netzwerkspeicher, der in Home Assistant als „Freigabe“ eingebunden ist. Hier wählst du sie dann als Datenbankdatei aus, die App liest sie dort direkt.")
        raise BackupFehler(f"Zu wenig freier Speicherplatz: Die Datenbank ist {gross} GB groß, frei sind {da} GB. Mindestens {rest} GB müssen danach frei bleiben.")


def _kopiere_db(innen: tarfile.TarFile, ziel: str) -> None:
    for eintrag in innen:
        if eintrag.name == DB_NAME:
            _pruefe_platz(ziel, eintrag.size, aus_backup=True)
            with open(ziel, "wb") as aus:
                os.fchmod(aus.fileno(), 0o600)
                shutil.copyfileobj(innen.extractfile(eintrag), aus, BLOCK)
            return
    raise BackupFehler("Das Backup enthält keine Datenbank.")


def ziehe_db(backup: str | AusHa, schluessel: str | None, ziel: str, melde: Callable[[int], None] = lambda _n: None,
             abbruch: Callable[[], bool] = lambda: False, vor_schreiben: Callable[[], None] = lambda: None) -> None:
    """Zieht die Datenbank aus dem Backup (Pfad oder Download) nach `ziel`. Bei einem Fehler bleibt keine halbe Datei zurück.

    vor_schreiben: wird gerufen, sobald Backup und Schlüssel geprüft sind, direkt vor der Platzprüfung."""
    try:
        from securetar import SecureTarArchive, SecureTarError
    except ImportError as e:
        raise BackupFehler("In dieser Umgebung fehlt das Paket securetar, Backups lassen sich hier nicht lesen.") from e
    teil = ziel + ".teil"
    try:
        with (open(backup, "rb") if isinstance(backup, str) else backup) as datei, SecureTarArchive(fileobj=_Zaehlend(datei, melde, abbruch), mode="r", password=schluessel) as archiv:
            eintrag = next((m for m in archiv.tar if os.path.basename(m.name) in INNEN), None)
            if eintrag is None:
                raise BackupFehler("Das Backup enthält keine Datenbank.")
            if schluessel is None:
                strom = archiv.tar.extractfile(eintrag)
            else:
                if not archiv.validate_password(eintrag):
                    raise BackupFehler("Der Schlüssel passt nicht zu diesem Backup.")
                strom = archiv.extract_tar(eintrag)
            vor_schreiben()
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            with strom as s, tarfile.open(fileobj=s, mode="r|gz" if eintrag.name.endswith(".gz") else "r|tar") as innen:
                _kopiere_db(innen, teil)
        os.replace(teil, ziel)
    except (tarfile.TarError, SecureTarError, EOFError, zlib.error) as e:
        raise BackupFehler("Das Backup ist beschädigt oder unvollständig.") from e
    except OSError as e:
        raise BackupFehler(f"Das Backup ließ sich nicht vollständig lesen oder speichern ({e.strerror or type(e).__name__}).") from e
    finally:
        if os.path.exists(teil):
            os.remove(teil)


def kopiere_datei(quelle: str, ziel: str, melde: Callable[[int], None] = lambda _n: None, abbruch: Callable[[], bool] = lambda: False,
                  vor_schreiben: Callable[[], None] = lambda: None) -> None:
    """Kopiert eine einzelne Datenbankdatei nach `ziel`, die Quelle bleibt unberührt. Liegt eine -wal-Datei daneben, arbeitet SQLite deren
    Änderungen in die Kopie ein. Bei einem Fehler bleibt keine halbe Datei zurück."""
    teil = ziel + ".teil"
    teile = [(quelle, teil)] + ([(_wal_pfad(quelle), teil + "-wal")] if _wal(quelle) else [])
    try:
        bedarf = sum(os.path.getsize(q) for q, _ in teile)
        vor_schreiben()
        os.makedirs(os.path.dirname(ziel), exist_ok=True)
        _pruefe_platz(ziel, bedarf)
        fertig = 0
        for von, nach in teile:
            with open(von, "rb") as ein, open(nach, "wb") as aus:
                os.fchmod(aus.fileno(), 0o600)
                while block := ein.read(BLOCK):
                    if abbruch():
                        raise Abgebrochen("Abgebrochen.")
                    aus.write(block)
                    fertig += len(block)
                    melde(fertig)
        if len(teile) > 1:
            with contextlib.closing(sqlite3.connect(teil)) as con:
                con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        os.replace(teil, ziel)
    except sqlite3.Error as e:
        raise DateiBeschaedigt("Die Datenbank ist beschädigt.") from e
    except OSError as e:
        raise BackupFehler(f"Die Datei ließ sich nicht vollständig lesen oder speichern ({e.strerror or type(e).__name__}).") from e
    finally:
        for rest in (teil, teil + "-wal", teil + "-shm"):
            if os.path.exists(rest):
                os.remove(rest)
