"""RS DB Hygiene Manager – Web-Oberfläche (Ingress) und Nachtlauf.

Löschlauf Stufe A: Kurzzeit-States per recorder.purge_entities, nur manuell und nur mit Hauptschalter
(loeschen.py). Die App selbst schreibt nie in die HA-Datenbank; sie ist nur lesend eingebunden.
"""
import asyncio
import contextlib
import copy
import csv
import datetime
import functools
import hashlib
import io
import json
import logging
import os
import re
import shutil
import sqlite3
import threading
import time
from collections.abc import Callable

from aiohttp import web

import abfragebedarf
import analyse
import aufzeichnung
import automatik
import backupquelle
import bericht
import bericht_mail
import bestand
import bytewerte
import csvquelle
import db_pruefung
import eventsplit
import herkunft
import kartenbedarf
import kompatibilitaet as kompat
import loeschen
import optimierung
import probelauf
import regelcheck
import regeln as rg
import rettung
import spaltenfilter
import struktur
import tote
import verlauf
import verursacher
import warnungen
import werte
import wiederherstellung as wh
import zuwachs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
_LOG = logging.getLogger("main")

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DBH_DATA", "/data")
OPTIONEN_PFAD = os.path.join(DATA, "options.json")
CACHE = os.path.join(DATA, "cache.db")
ATTR = os.path.join(DATA, "attribute.db")
ZUWACHS = os.path.join(DATA, "zuwachs.db")      # Tageswerte neuer Zeilen je Entität, wird nur fortgeschrieben (zuwachs.py)
BESTAND = os.path.join(DATA, "bestand.db")        # Bestand je Entität und Tag (bestand.py)
STRUKTUR = os.path.join(DATA, "struktur.db")    # Tagesstand der Tabellen für den Reiter Dashboard (struktur.py)
REGELN = os.path.join(DATA, "regeln.json")
HALTEN = os.path.join(DATA, "vielschreiber_halten.json")   # Hysterese der vielschreiber-Regeln
UNBENUTZT_HALTEN = os.path.join(DATA, "unbenutzt_halten.json")   # Karenz der unbenutzt-Regeln
LAEUFE = os.path.join(DATA, "laeufe")
BERICHT = os.path.join(DATA, "bericht.json")                    # Letzter Statusbericht
BERICHT_BASIS = os.path.join(DATA, "bericht_basis.json")        # vorberechnete teure Bausteine (Vorschläge, Regelcheck-Zusammenfassung)
BERICHT_STICHTAG = os.path.join(DATA, "bericht_stichtag.json")  # nur noch Migrationsquelle für den Stichtag
BERICHT_STAENDE = os.path.join(DATA, "bericht_staende")          # Tagesstände als Vergleichsbasis des Berichts
AUFZEICHNUNG = os.path.join(DATA, "aufzeichnung.json")          # Vom Recorder ausgeschlossene Entitäten
LAEUFE_SUMME = os.path.join(DATA, "laeufe_summe.json")
VORLAGE = os.path.join(APP_DIR, "regeln_vorlage.json")
SICHERUNGEN = os.path.join(DATA, "regeln_sicherungen")
VORLAUF_QUITT = os.path.join(DATA, "vorlauf_quittiert.json")   # Quittierte Vorlauf-Warnungen {schlüssel: Zeitpunkt}
WIEDERHERSTELLUNG = os.path.join(DATA, "wiederherstellung.json")      # gemerkter Backup-Ordner und Protokoll der Übernahmen
SICHERUNGEN_WH = os.path.join(DATA, "wiederherstellung_sicherungen")   # vor dem Ersetzen gesicherte Stundenwerte
DB_PRUEFUNG = os.path.join(DATA, "db_pruefung.json")                   # gemerkter Schaden der HA-Datenbankdatei, letzte Vollprüfung eines Löschlaufs
AUSZUG = os.path.join(DATA, "wiederherstellung", "quelle.db")          # aus einem Backup herausgezogene Datenbank (nur vorübergehend)
HA_CONFIG = "/homeassistant"
ENTITY_REGISTRY = f"{HA_CONFIG}/.storage/core.entity_registry"
INGRESS_IP = "172.30.32.2"


def optionen():
    try:
        with open(OPTIONEN_PFAD, encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        return {}


class Zustand:
    def __init__(self):
        self.job = None            # {"art", "start"}
        self.letzter_fehler = None
        self.fehler_pruefung = False     # letzter_fehler stammt aus einer Datenbankprüfung, nicht aus Analyse oder Löschen
        self.letzter_job = None
        self.nachtpruefung_offen = False
        self.ha_laeufe = 0         # angenommene Läufe aus HA zwischen Aufruf und Start des Löschlaufs; Z.job ist dort zeitweise leer
        self._pl_cache = {}
        self._vl_cache = {}        # Prognose-Verlauf (Popup an den DB-Größe-Kacheln)
        self._hist = (None, None)  # (Stunde, bisherige DB-Größe)
        self.lauf = None           # laufender Löschlauf (loeschen.Lauf)
        # Backup als Quelle der Wiederherstellung: status leer | liest | bereit | fehler, dazu backup {name, datum}, start, gelesen, bytes, zeit
        self.auszug = {"status": "leer"}
        self.auszug_task = None    # laufendes Lesen; ohne Verweis dürfte Python den Task vorzeitig verwerfen
        self.uebernahme = None     # letzte Datenübernahme (wiederherstellung.Uebernahme)
        self._rechnen = threading.Lock()   # Probelauf/Verlauf nacheinander rechnen

    def mtime(self, pfad):
        return os.path.getmtime(pfad) if os.path.exists(pfad) else 0

    @staticmethod
    def verwendung_stempel():
        """(verwendet, verwendet_info, Fingerabdruck) der Verwendung der Entitäten. Nicht bestimmbar (Lesefehler, keine
        Referenzdatei, Registry nicht lesbar, Fehler bei der Auswertung) → verwendet None, der Grund steht in verwendet_info (Regel
        unbenutzt trifft dann nichts). verwendung_sicher fängt Fehler selbst ab; eigener 5-Minuten-Cache. Der Fingerabdruck (Inhalt der
        Menge samt Grund und Kennzahlen) gehört in den Schlüssel jedes Caches, dessen Ergebnis von der Verwendung abhängt: ändert sich
        die Verwendung oder der Grund, wird neu gerechnet."""
        verwendet, verwendet_info = optimierung.verwendung_sicher(HA_CONFIG)
        verwendet = verwendet or None
        return verwendet, verwendet_info, (None if verwendet is None else hash(frozenset(verwendet)),
                                           tuple(sorted(verwendet_info.items())))

    def probelauf(self, ziel, vorgemerkt):
        if not os.path.exists(CACHE):
            return None
        bytewerte.messwerte_setzen(STRUKTUR)        # Gemessene Zeilengrößen (Datei-Zeit steckt im Schlüssel)
        verwendet, verwendet_info, stempel = self.verwendung_stempel()
        # Der Tag gehört in den Schlüssel – nach Mitternacht rechnet der Probelauf mit dem neuen Stichtag
        schluessel = (ziel, vorgemerkt, self.mtime(CACHE), self.mtime(ATTR), self.mtime(REGELN), self.mtime(STRUKTUR), stempel,
                      probelauf.heute_lokal())
        if schluessel in self._pl_cache:           # Treffer ohne Warten, auch während eine andere Rechnung läuft
            return self._pl_cache[schluessel]
        # Rechnungen nacheinander – gleichzeitige Anfragen (Kacheln, Entitäten, Plan der Integration) rechnen
        # denselben Probelauf nicht mehrfach parallel; wer wartet, findet danach das Ergebnis im Cache
        with self._rechnen:
            if schluessel not in self._pl_cache:
                erg = probelauf.rechne(CACHE, ATTR, rg.lade(REGELN, VORLAGE), ziel, vorgemerkt, halten_pfad=HALTEN,
                                       unbenutzt_pfad=UNBENUTZT_HALTEN, verwendet=verwendet, verwendet_info=verwendet_info)
                # bis zu drei Stände behalten – Vorschau und Empfehlungen rechnen teils mit
                # anderen Parametern als die Tabellen und sollen deren Stand nicht verdrängen
                alt = {k: v for k, v in self._pl_cache.items() if k[2:] == schluessel[2:]}
                while len(alt) >= 3:
                    alt.pop(next(iter(alt)))
                self._pl_cache = {**alt, schluessel: erg}
            return self._pl_cache[schluessel]

    def verlauf(self, ziel, passiv):
        if not os.path.exists(CACHE):
            return None
        bytewerte.messwerte_setzen(STRUKTUR)
        # Der Verlauf ruft halte_unbenutzt nicht auf; ein Probelauf setzt vorher den Modulzustand (Regeltyp unbenutzt).
        # Außerhalb von _rechnen aufgerufen (nicht wiederbetretbar) – probelauf() nimmt die Sperre selbst und gibt sie wieder frei.
        try:
            self.probelauf(ziel, passiv)
        except Exception:  # noqa: BLE001 – ein fehlgeschlagener Probelauf darf den Verlauf nie verhindern
            _LOG.exception("Probelauf vor dem Verlauf fehlgeschlagen – Regeltyp unbenutzt ggf. mit altem Stand")
        # Die Treffer der Regel unbenutzt hängen von der Verwendung ab – deren Fingerabdruck gehört in den Schlüssel
        schluessel = (ziel, passiv, self.mtime(CACHE), self.mtime(ATTR), self.mtime(REGELN), self.mtime(STRUKTUR),
                      self.verwendung_stempel()[2], probelauf.heute_lokal())      # Stichtag
        if schluessel in self._vl_cache:
            return self._vl_cache[schluessel]
        with self._rechnen:                         # Wie probelauf
            if schluessel not in self._vl_cache:
                self._vl_cache = {schluessel: probelauf.verlauf(CACHE, ATTR, rg.lade(REGELN, VORLAGE), ziel, passiv)}
            return self._vl_cache[schluessel]

    def historie(self):
        """Bisherige DB-Größe (Sensor der Integration, max. 2 Jahre) – höchstens einmal je Stunde aus der HA-DB."""
        stunde = int(time.time() // 3600)
        if self._hist[0] != stunde:
            try:
                h = analyse.historie_groesse(optionen().get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db"),
                                             f"{HA_CONFIG}/.storage/core.entity_registry")
            except Exception as e:  # noqa: BLE001 – ohne Historie zeigt das Chart nur die Prognose
                _LOG.exception("Historie der DB-Größe nicht lesbar")
                h = {"entity_id": None, "punkte": [], "grund": str(e)}
            self._hist = (stunde, h)
        return self._hist[1]


Z = Zustand()


def _zuwachs_monate():
    """Speicherdauer der Zuwachsdaten in Monaten (App-Option zuwachs_monate, 1 bis 240, Vorgabe 24)."""
    try:
        monate = int(optionen().get("zuwachs_monate"))
    except (TypeError, ValueError):
        return zuwachs.ZUWACHS_MONATE
    return monate if monate >= 1 else zuwachs.ZUWACHS_MONATE      # ungültige Werte (0, negativ) gelten als Vorgabe


def _analyse_sync():
    # Schritt 0 – Recorder-Einrichtung frisch prüfen (Ergebnis zeigt die GUI als Banner)
    try:
        _PKD["schl"] = None
        for w in pkd_pruefung()["warnungen"]:
            if w.get("art") == "einrichtung":
                _LOG.warning("Analyse: Schritt 0 %s %s", w["titel"], w["text"])
    except Exception:  # noqa: BLE001 – die Prüfung darf die Analyse nicht verhindern
        _LOG.exception("Prüfung der Recorder-Einrichtung fehlgeschlagen")
    opt = optionen()
    db = opt.get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db")
    pkd = _pkd_wirksam()
    reg, gel = analyse.lies_registry(f"{HA_CONFIG}/.storage/core.entity_registry")
    try:
        reg_d = analyse.lies_registry_details(f"{HA_CONFIG}/.storage/core.entity_registry")
    except Exception:  # noqa: BLE001 – Zusatzinformation, die Analyse soll trotzdem laufen
        _LOG.exception("Registry-Details konnten nicht gelesen werden")
        reg_d = {}
    zustaende = analyse.hole_zustaende()
    try:
        hku = herkunft.ermittle(HA_CONFIG, zustaende)
    except Exception:  # noqa: BLE001 – Herkunft ist Zusatzinformation, die Analyse soll trotzdem laufen
        _LOG.exception("Herkunft konnte nicht ermittelt werden")
        hku = {}
    erg = analyse.analyse(db, CACHE, zustaende, reg, gel, pkd, hku, reg_d, ZUWACHS, _zuwachs_monate(), STRUKTUR, BESTAND)
    try:
        n = aufzeichnung.aktualisiere(AUFZEICHNUNG, CACHE, os.environ["SUPERVISOR_TOKEN"])
        _LOG.info("Recorder-Filter: %d Entitäten nicht aufgezeichnet", n)
    except Exception:  # noqa: BLE001 – Zusatzinformation; der letzte Stand bleibt
        _LOG.exception("Recorder-Filter nicht abrufbar")
    return erg


def _cache_version():
    if not os.path.exists(CACHE):
        return 0
    import sqlite3
    try:
        con = sqlite3.connect(f"file:{CACHE}?mode=ro", uri=True)
        wert = dict(con.execute("SELECT schluessel, wert FROM info")).get("cache_version", "1")
        con.close()
        return int(wert)
    except (sqlite3.Error, ValueError):
        return 0


def _cache_info():
    """Tabelle info des Caches als dict (analyse_zeit als Zahl); None ohne Cache."""
    if not os.path.exists(CACHE):
        return None
    import sqlite3
    try:
        con = sqlite3.connect(f"file:{CACHE}?mode=ro", uri=True)
        try:
            info = dict(con.execute("SELECT schluessel, wert FROM info"))
        finally:
            con.close()
        info["analyse_zeit"] = float(info.get("analyse_zeit") or 0) or None
        return info
    except (sqlite3.Error, ValueError):
        return None


def _attribut_sync():
    db = optionen().get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db")
    erg = analyse.attribut_analyse(db, ATTR)
    try:   # Die Attributzeilen im heutigen Bestand mit dem frischen Stand nachziehen
        bestand.attribute_nachtragen(BESTAND, CACHE, ATTR, analyse.lokaler_tag(time.time()))
    except Exception:  # noqa: BLE001 – Zusatzstatistik
        _LOG.exception("Bestand: Attribute konnten nicht nachgetragen werden")
    return erg


def _beide_sync():
    """Knopf „Analyse starten“ der Web-GUI – erst die Analyse, direkt danach die Attribut-Analyse (ein Job)."""
    _LOG.info("Analyse und Attribut-Analyse: Schritt 1/2 Analyse")
    erg = {"analyse": _analyse_sync()}
    if Z.job is not None:
        Z.job.update(schritt="attribute", schritt_start=time.time())
    _LOG.info("Analyse und Attribut-Analyse: Schritt 2/2 Attribut-Analyse")
    erg["attribute"] = _attribut_sync()
    return erg


HERZSCHLAG_S = 30


async def _herzschlag(art):
    """Alle 30 s eine Zeile im App-Log, solange eine Analyse läuft – zeigt, dass die App lebt."""
    start = time.time()
    while True:
        await asyncio.sleep(HERZSCHLAG_S)
        f = analyse.FORTSCHRITT
        teil = ""
        if art == "beide":
            teil = " – Schritt 2/2 Attribut-Analyse" if (Z.job or {}).get("schritt") == "attribute" else " – Schritt 1/2 Analyse"
        if f.get("art") == "attribute":
            n, erw = f.get("zeilen") or 0, f.get("erwartet")
            mehr = f"{f.get('schritt', '')}: {loeschen.zahl_text(n)} Zuordnungen" + (f" von ca. {loeschen.zahl_text(erw)} ({min(99, 100 * n // erw)} %)" if erw else "")
        elif f.get("schritt"):
            mehr = f"Schritt {f.get('nr')}/{f.get('von')} {f.get('schritt')}"
        else:
            mehr = ""
        _LOG.info("%s läuft seit %s%s%s", JOBNAMEN.get(art, art), loeschen.dauer_text(time.time() - start), teil, f" · {mehr}" if mehr else "")


async def starte_job(art, fn=None, zusatz=None, danach=None):
    if Z.job:
        return False
    Z.job = {"art": art, "start": time.time(), **(zusatz or {})}

    async def lauf():
        herz = asyncio.create_task(_herzschlag(art)) if art in ("analyse", "attribute", "beide") else None
        try:
            ergebnis = await asyncio.to_thread(fn or {"analyse": _analyse_sync, "attribute": _attribut_sync, "beide": _beide_sync}[art])
            Z.letzter_job = {"art": art, "ende": time.time(), "ok": True, "ergebnis": ergebnis}
            # Eine gute Datenbankprüfung sagt nichts über eine zuvor fehlgeschlagene Analyse, deren Meldung bleibt stehen
            if art != "pruefung" or Z.fehler_pruefung:
                Z.letzter_fehler = None
            if art in ("analyse", "attribute", "beide") or (art == "pruefung" and ergebnis.get("aufgehoben")):         # Statusbericht im Hintergrund vorberechnen
                _bericht_vorberechnen()
        except Exception as e:  # noqa: BLE001 – Fehler in der GUI anzeigen
            _LOG.exception("Job %s fehlgeschlagen", art)
            Z.letzter_fehler = f"{JOBNAMEN.get(art, art)}: {e}"
            schaden = isinstance(e, db_pruefung.DbSchaden)
            Z.fehler_pruefung = schaden or art == "pruefung"
            Z.letzter_job = {"art": art, "ende": time.time(), "ok": False, "schaden": schaden}
        finally:
            if herz:
                herz.cancel()
            Z.job = None
            if danach:
                await danach()

    asyncio.create_task(lauf())
    return True


JOBNAMEN = {"analyse": "Analyse", "attribute": "Attribut-Analyse", "beide": "Analyse und Attribut-Analyse", "loeschen": "Löschlauf",
            "wiederherstellung": "Datenübernahme", "pruefung": "Datenbankprüfung"}


BEIDE = {"zusatz": {"schritt": "analyse"}}      # Analyse und danach Attribut-Analyse als ein Job (Zustand wie beim Knopf der GUI)


# Feste Uhrzeit statt App-Option analyse_uhrzeit. Kurz vor Mitternacht,
# damit der Tagesstand (struktur.db, Sparklines) dem Stand um 24:00 möglichst nahe kommt; er zählt für den Tag des Starts.
ANALYSE_UHRZEIT = "23:55"
_PRUEFUNG_STOPP = threading.Event()


async def _pruefung_weicht():
    """Ein Löschlauf aus HA prüft selbst vollständig. Ohne Vorrang würde ihn eine lange Prüfung jede Nacht verhindern.
    Bei gemerktem Schaden läuft er ohnehin nicht, dann bleibt die Prüfung, die die Sperre aufheben kann."""
    if (Z.job or {}).get("art") != "pruefung" or await asyncio.to_thread(db_pruefung.schaden, DB_PRUEFUNG):
        return
    _PRUEFUNG_STOPP.set()
    for _ in range(100):
        if not Z.job:
            return
        await asyncio.sleep(0.1)


async def _nachtpruefung():
    """Holt die Prüfung nach, sobald nichts läuft. Sie bleibt offen, bis sie einmal durchgelaufen oder nicht mehr nötig ist.
    Wartet auf das Ende der Analyse, statt an ihr zu hängen: Bei einer beschädigten Datenbank schlägt oft schon sie fehl."""
    if not Z.nachtpruefung_offen or Z.job or Z.ha_laeufe:
        return
    if not _vollpruefung_an() or not await asyncio.to_thread(db_pruefung.frueherkennung_faellig, DB_PRUEFUNG):
        Z.nachtpruefung_offen = False
    elif not Z.ha_laeufe:
        await _starte_pruefung()


async def _pruefe_neu_begonnene() -> None:
    """Legt HA die beschädigte Datei beiseite, gilt der gemerkte Schaden ihr und nicht der neuen Datenbank."""
    schaden = await asyncio.to_thread(db_pruefung.schaden, DB_PRUEFUNG)
    if not schaden or Z.job or Z.ha_laeufe:
        return
    weg = await asyncio.to_thread(backupquelle.beiseitegelegt, _db_pfad())
    if weg and weg[0]["zeit"] > schaden["zeit"]:
        await _starte_pruefung()


async def _starte_pruefung(voll: bool = True) -> bool:
    if Z.job:
        return False
    _PRUEFUNG_STOPP.clear()
    return await starte_job("pruefung", lambda: _pruefung_sync(voll), danach=_analyse_nach_freigabe)


async def _analyse_nach_freigabe() -> None:
    """Die Zahlen stammen bis dahin aus der beschädigten Datenbank, nach einem eingespielten Backup passen sie nicht mehr."""
    if Z.letzter_job["ok"] and Z.letzter_job["ergebnis"].get("aufgehoben"):
        await starte_job("beide", **BEIDE)


async def nachtlauf():
    """Täglich um ANALYSE_UHRZEIT Analyse und Attribut-Analyse; beim ersten Start oder altem Cache-Aufbau sofort die Analyse."""
    if _cache_version() < analyse.CACHE_VERSION:
        _LOG.info("Cache fehlt oder hat alten Aufbau – starte Analyse")
        await starte_job("analyse")
    elif not os.path.exists(STRUKTUR):          # Erster Start mit Reiter Dashboard – Stand sofort erfassen
        _LOG.info("Struktur der Datenbank noch nicht erfasst – starte Analyse")
        await starte_job("analyse")
    zuletzt = None
    while True:
        await asyncio.sleep(30)
        await asyncio.to_thread(_auszug_verfallen)
        await _pruefe_neu_begonnene()
        await _nachtpruefung()
        jetzt = time.localtime()
        if time.strftime("%H:%M", jetzt) == ANALYSE_UHRZEIT and zuletzt != jetzt.tm_yday:
            zuletzt = jetzt.tm_yday
            await starte_job("beide", **BEIDE)
            Z.nachtpruefung_offen = True



# Nur für Tests außerhalb des Add-ons: zusätzlich erlaubte Client-IPs (kommagetrennt).
# Im Add-on (SUPERVISOR_TOKEN gesetzt) wirkt DBH_ERLAUBT nie – die Ingress-Sperre lässt sich dort nicht aufheben.
IM_ADDON = bool(os.environ.get("SUPERVISOR_TOKEN"))
ERLAUBT = {INGRESS_IP, "127.0.0.1"} | ({ip.strip() for ip in os.environ.get("DBH_ERLAUBT", "").split(",") if ip.strip()} if not IM_ADDON else set())
if IM_ADDON and os.environ.get("DBH_ERLAUBT"):
    _LOG.warning("DBH_ERLAUBT wird im Add-on ignoriert")


# Name und Version dieser App (vom Supervisor; ohne Supervisor aus DBH_APP_NAME/DBH_APP_VERSION) –
# die Oberfläche zeigt damit, ob sie zur stabilen App oder zur Beta gehört
APP = {"name": os.environ.get("DBH_APP_NAME"), "version": os.environ.get("DBH_APP_VERSION")}
SCHLUESSEL = {"wert": None}     # Zugang der Integration, beim Start aus /data gelesen bzw. erzeugt


@web.middleware
async def nur_ingress(request, handler):
    if request.path.startswith("/api/auto/"):
        # Integration RS DB Hygiene aus HA Core: nur mit Schlüssel, unabhängig von der Adresse
        if not SCHLUESSEL["wert"] or not automatik.zugang_ok(request, SCHLUESSEL["wert"]):
            return web.Response(status=403, text="Schlüssel fehlt oder falsch")
    elif request.remote not in ERLAUBT:
        return web.Response(status=403, text="Nur über Home-Assistant-Ingress erreichbar")
    else:
        # Schutz gegen Anfragen fremder Webseiten (CSRF) – zusätzlich zu Ingress
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("Sec-Fetch-Site") == "cross-site":
                return web.Response(status=403, text="Anfrage von fremder Seite abgelehnt")
            if request.can_read_body and request.content_type != "application/json":
                return web.Response(status=415, text="Nur application/json erlaubt")
    try:
        antwort = await handler(request)
    except rg.RegelFehler as e:
        antwort = web.json_response({"fehler": str(e)}, status=400)
    # Die Seite fragt der Browser bei jedem Laden nach (304 ohne Änderung, sonst sofort die neue Fassung nach einem
    # Update, ohne Strg+F5); API-Antworten sind Live-Daten und werden nie zwischengespeichert
    # Sprachdateien wie die Seite (304 ohne Änderung)
    antwort.headers.setdefault("Cache-Control", "no-cache" if request.path in ("/", "/i18n.js", "/i18n/en.json") else "no-store")
    return antwort


def _parameter(request):
    q = request.query
    ziel = q.get("ziel")
    # passive (früher „vorgemerkte“) Regeln mitrechnen; der alte Parametername wird weiter angenommen
    return (int(ziel) if ziel and ziel.isdigit() else None), "1" in (q.get("passiv"), q.get("vorgemerkt"))


async def index(_request):
    return web.FileResponse(os.path.join(APP_DIR, "static", "index.html"))


# Sprache der Oberfläche. Nur diese beiden Dateien werden ausgeliefert, nicht der ganze Ordner static.
async def i18n_skript(_request):
    return web.FileResponse(os.path.join(APP_DIR, "static", "i18n.js"))


async def i18n_en(_request):
    return web.FileResponse(os.path.join(APP_DIR, "static", "i18n", "en.json"))


HA_CORE_CONFIG = f"{HA_CONFIG}/.storage/core.config"


def ha_sprache(pfad=HA_CORE_CONFIG):
    """Sprache von Home Assistant aus .storage/core.config (Feld data.language, z. B. „de“, „en-GB“); None, wenn nicht lesbar."""
    try:
        with open(pfad, encoding="utf-8") as f:
            s = (json.load(f).get("data") or {}).get("language")
        return s if isinstance(s, str) and s else None
    except (OSError, ValueError, AttributeError):
        return None


def sprache(ha=None):
    """Sprache von Home Assistant als „de“ oder „en“: Deutsch bleibt Deutsch, jede andere Sprache wird Englisch; nicht lesbar → Deutsch.
    Nur noch Rückfall für die Oberfläche – vorrangig folgt sie der Profilsprache im HA-Frontend (siehe i18n.js)."""
    ha = ha_sprache() if ha is None else ha
    if not ha:
        return "de"
    return "de" if ha.lower().split("-")[0] == "de" else "en"


async def sprache_lesen(_request):
    ha = await asyncio.to_thread(ha_sprache)
    return web.json_response({"sprache": sprache(ha or ""), "ha": ha})


async def status(request):
    info, attr = {}, None
    if os.path.exists(CACHE):
        import sqlite3
        con = sqlite3.connect(f"file:{CACHE}?mode=ro", uri=True)
        info = dict(con.execute("SELECT schluessel, wert FROM info"))
        con.close()
    if os.path.exists(ATTR):
        import sqlite3
        con = sqlite3.connect(f"file:{ATTR}?mode=ro", uri=True)
        attr = dict(con.execute("SELECT schluessel, wert FROM info"))
        con.close()
    await asyncio.to_thread(_integration_abfragen)
    integration = {"da": _INTEGRATION["da"], "exakt": _INTEGRATION["exakt"],      # Chips in der Oberfläche
                   "version": _INTEGRATION["version"] if time.time() - _INTEGRATION["version_zeit"] < 300 else None}
    return web.json_response({"job": Z.job, "letzter_job": Z.letzter_job, "fehler": Z.letzter_fehler, "auszug": Z.auszug,
                              "analyse": info, "attribute": attr, "optionen": optionen(), "integration": integration,
                              "regeln_geaendert": Z.mtime(REGELN), "app": APP,
                              "pruefung": await asyncio.to_thread(pkd_pruefung),
                              # Banner „Löschgrenze erreicht bald alte Daten“: ?vorlauf_warten=1 nach dem
                              # Speichern von Regeln – wartet auf die neue Rechnung statt das alte Ergebnis zu liefern
                              "vorlauf": await vorlauf_status(request.query.get("vorlauf_warten") == "1"),
                              "db_schaden": await asyncio.to_thread(db_pruefung.schaden, DB_PRUEFUNG),
                              "db_beiseite": await asyncio.to_thread(backupquelle.beiseitegelegt, _db_pfad()),
                              "kompatibilitaet": await asyncio.to_thread(_schema_befund)})     # Chip


_PKD = {"schl": None, "erg": None, "dateien": []}


def _rec_stempel(cfg):
    """mtimes aller Dateien, aus denen die Recorder-Einstellungen zuletzt gelesen wurden."""
    return tuple(Z.mtime(p) for p in _PKD["dateien"] or [cfg])


def pkd_pruefung():
    """purge_keep_days der configuration.yaml gegen die aktiven Regeln; neu nur bei geänderten Dateien."""
    cfg = f"{HA_CONFIG}/configuration.yaml"
    # Eingebundene Dateien und Paketverzeichnisse zählen mit
    schl = (_rec_stempel(cfg), Z.mtime(REGELN), Z.mtime(OPTIONEN_PFAD))
    if _PKD["schl"] != schl:
        rec = analyse.lies_recorder(cfg)
        _PKD["dateien"] = rec["dateien"]
        schl = (_rec_stempel(cfg),) + schl[1:]     # erst jetzt sind alle gelesenen Dateien bekannt
        try:
            regel_daten = rg.lade(REGELN, VORLAGE)
        except Exception:  # noqa: BLE001 – kaputte Regeldatei meldet der Tab Regeln; die Prüfung nutzt dann nur die Option
            regel_daten = {"standard": {}, "regeln": []}
        _PKD.update(schl=schl, erg={"ha_purge_keep_days": rec["purge_keep_days"], "auto_purge": rec["auto_purge"],
                                    "recorder_quelle": rec["quelle"], "warnungen": warnungen.pkd_pruefung(rec, None, regel_daten)})   # Ohne App-Option
    return _PKD["erg"]


# Vorlauf bis zur ersten Löschung durch purge_keep_days bzw. die Regel HA:standard
_VORLAUF = {"schl": None, "erg": [], "task": None}


_VORLAUF_IDS: dict[str, frozenset[str]] = {}      # Entitäten je Warnung (f_liste=vorlauf:<Schlüssel>), Stand der letzten Rechnung


def _vorlauf_quittiert():
    d = bericht.lies_json(VORLAUF_QUITT)
    return d if isinstance(d, dict) else {}


def _vorlauf_schluessel():
    cfg = f"{HA_CONFIG}/configuration.yaml"
    return (Z.mtime(CACHE), Z.mtime(REGELN), _rec_stempel(cfg),
            Z.mtime(VORLAUF_QUITT), probelauf.heute_lokal())


def _vorlauf_rechnen(pl=False):
    """Warnungen aus warnungen.vorlauf_pruefung; pl=False → Probelauf (aktive Regeln, Zeitraum purge_keep_days) holen.
    Die Entity-IDs bleiben im Server: api/status wird laufend abgefragt, die Listen können Tausende Einträge haben."""
    global _VORLAUF_IDS
    if pl is False:
        pl = Z.probelauf(None, False)
    rec = analyse.lies_recorder(f"{HA_CONFIG}/configuration.yaml")
    erg = warnungen.vorlauf_pruefung(rec, pl, rg.lade(REGELN, VORLAGE), _vorlauf_quittiert(),
                                     erstellt=warnungen.erstellt_aus_registry(ENTITY_REGISTRY))
    _VORLAUF_IDS = {w["schluessel"]: frozenset(w.pop("ids")) for w in erg}
    return erg


async def vorlauf_status(warten=False):
    """Für /api/status: wartet nie auf eine Rechnung. Ist der Stand veraltet, rechnet ein Hintergrund-Task neu; bis dahin gilt
    das letzte Ergebnis (die Statusabfrage zeigt während eines Jobs den Fortschritt und darf nicht hängen).
    Warten=True (Oberfläche nach dem Speichern von Regeln) wartet bis zu VORLAUF_WARTEN_S Sekunden auf
    das Ergebnis zum aktuellen Stand; läuft noch eine Rechnung zum alten Stand, danach auf eine weitere."""
    if not warten:
        return _vorlauf_anstossen()
    ende = time.monotonic() + VORLAUF_WARTEN_S
    while _VORLAUF["schl"] != _vorlauf_schluessel():
        _vorlauf_anstossen()
        rest = ende - time.monotonic()
        if rest <= 0:
            break
        try:
            await asyncio.wait_for(asyncio.shield(_VORLAUF["task"]), rest)
        except Exception:  # noqa: BLE001 – Zeitüberschreitung oder Fehler (dort geloggt): letztes Ergebnis liefern
            break
    return _VORLAUF["erg"]


VORLAUF_WARTEN_S = 20


def _vorlauf_anstossen():
    """Startet die Hintergrundrechnung, wenn der Stand veraltet ist und keine läuft; liefert das letzte Ergebnis."""
    schl = _vorlauf_schluessel()
    if _VORLAUF["schl"] != schl and (_VORLAUF["task"] is None or _VORLAUF["task"].done()):
        async def rechne():
            try:
                erg = await asyncio.to_thread(_vorlauf_rechnen)
                for w in erg:
                    if not w["quittiert"] and not any(a.get("schluessel") == w["schluessel"] for a in _VORLAUF["erg"]):
                        _LOG.warning("%s %s", w["titel"], w["text"])
                _VORLAUF.update(schl=schl, erg=erg)
            except Exception:  # noqa: BLE001 – die Prüfung darf die Oberfläche nicht stören
                _LOG.exception("Prüfung Vorlauf der Löschgrenzen fehlgeschlagen")
                _VORLAUF["schl"] = schl
        _VORLAUF["task"] = asyncio.create_task(rechne())
    return _VORLAUF["erg"]


def _vorschau_ha_standard(neu):
    """Was eine geänderte Regel HA:standard (neu = {aktiv, kurzzeit, langzeit}) gegenüber heute kürzt – je Art
    (Kurzzeit, Langzeit) die alte und neue wirksame Grenze, ob gekürzt wird, und die Löschmenge sofort der Entitäten, deren Wert
    danach von HA:standard kommt (Probelauf mit dem geänderten Regelwerk). schluessel = die Quittungen, die das Speichern als
    Bestätigung setzt (Quelle:Art:Grenze wie die Vorlauf-Warnung)."""
    daten = rg.lade(REGELN, VORLAGE)
    pkd = analyse.lies_recorder(f"{HA_CONFIG}/configuration.yaml").get("purge_keep_days") or 10
    pkd = int(pkd)
    alt = next((r for r in daten["regeln"] if r["id"] == rg.HA_STANDARD_ID), None) or {}

    def grenzen(r):
        if not r.get("aktiv"):
            return {"kurzzeit": pkd, "langzeit": None}
        k = rg.in_tagen(r.get("kurzzeit"))
        lz = r.get("langzeit") or "unbegrenzt"
        return {"kurzzeit": min(k, pkd) if k is not None else pkd, "langzeit": None if lz == "unbegrenzt" else rg.in_tagen(lz)}
    vorher = grenzen(alt)
    nachher = grenzen({**alt, **{k: neu[k] for k in ("aktiv", "kurzzeit", "langzeit") if k in neu}})
    gekuerzt = {a: nachher[a] is not None and (vorher[a] is None or nachher[a] < vorher[a]) and (a == "langzeit" or nachher[a] < pkd)
                for a in ("kurzzeit", "langzeit")}
    out = {"vorher": vorher, "nachher": nachher, "gekuerzt": gekuerzt, "purge_keep_days": pkd,
           "schluessel": [":".join(("ha_standard", a, str(nachher[a]))) for a in ("kurzzeit", "langzeit") if gekuerzt[a]]}
    if not any(gekuerzt.values()) or not os.path.exists(CACHE):
        return out
    daten_neu = {**daten, "regeln": [{**r, **{k: neu[k] for k in ("aktiv", "kurzzeit", "langzeit") if k in neu}}
                                     if r["id"] == rg.HA_STANDARD_ID else r for r in daten["regeln"]]}
    daten_neu = rg.normalisiere(daten_neu)
    verwendet, verwendet_info, _st = Z.verwendung_stempel()
    with Z._rechnen:
        pl = probelauf.rechne(CACHE, ATTR, daten_neu, None, False, halten_pfad=HALTEN, unbenutzt_pfad=UNBENUTZT_HALTEN,
                              verwendet=verwendet, verwendet_info=verwendet_info)
    n = zeilen = mb = 0
    for e in pl.get("entitaeten") or []:
        w = e.get("werte") or {}
        if not any((w.get(a) or {}).get("regel") == rg.HA_STANDARD_ID for a in ("kurzzeit", "langzeit") if gekuerzt[a]):
            continue
        if e.get("loesch_summe"):
            n += 1
            zeilen += e["loesch_summe"]
            mb += e.get("loesch_mb") or 0
    out.update(entitaeten=n, zeilen=zeilen, bytes=round(mb))
    return out


async def vorlauf_vorschau(request):
    """Vorschau für den Dialog HA-Standard vor dem Speichern (POST {aktiv, kurzzeit, langzeit})."""
    body = await request.json()
    if not isinstance(body, dict):
        return web.json_response({"fehler": "Ungültige Anfrage"}, status=400)
    try:
        return web.json_response(await asyncio.to_thread(_vorschau_ha_standard, body))
    except (ValueError, KeyError, TypeError) as e:
        return web.json_response({"fehler": str(e)}, status=400)


async def vorlauf_quittieren(request):
    """Vorlauf-Warnung quittieren ({schluessel, quittiert: true}) oder die Quittung zurücknehmen (quittiert: false).
    Der Schlüssel enthält den Grenzwert – ändert sich purge_keep_days bzw. HA:standard, erscheint die Warnung neu."""
    body = await request.json()
    schl = str(body.get("schluessel") or "")
    # Dazu „Standard passt“ je Bündel neuer Entitäten (Gerät bzw. Integration, gekoppelt an die Kurzzeit-Grenze)
    if not re.fullmatch(r"(pkd|ha_standard):(kurzzeit|langzeit):\d{1,5}|ha_standard:neu:(geraet|integration):[A-Za-z0-9_.-]{1,64}:\d{1,5}", schl):
        return web.json_response({"fehler": "Unbekannter Schlüssel"}, status=400)
    q = await asyncio.to_thread(_vorlauf_quittiert)
    if body.get("quittiert", True):
        m = re.fullmatch(r"ha_standard:(kurzzeit|langzeit):\d{1,5}", schl)
        if m:   # Je Art gilt nur die zuletzt quittierte Grenze von HA:standard – ältere verwerfen
            q = {k: v for k, v in q.items() if not k.startswith(":".join(("ha_standard", m.group(1), "")))}
        q[schl] = time.time()
    else:
        q.pop(schl, None)
    await asyncio.to_thread(bericht.schreibe_json, VORLAUF_QUITT, q)
    # Neu rechnen statt nur das Feld quittiert umzusetzen – eine Quittung wirkt auch auf die Neuzugänge;
    # die Antwort zeigt damit sofort den neuen Stand (Banner ohne Verzögerung)
    schl_neu = _vorlauf_schluessel()
    try:
        _VORLAUF.update(erg=await asyncio.to_thread(_vorlauf_rechnen), schl=schl_neu)
    except Exception:  # noqa: BLE001 – dann wie bisher nur das Feld setzen; die nächste Statusabfrage rechnet neu
        _LOG.exception("Prüfung Vorlauf der Löschgrenzen fehlgeschlagen")
        for w in _VORLAUF["erg"]:
            w["quittiert"] = w["schluessel"] in q and w.get("stufe") != "rot"    # Rot nur nach neuer Rechnung
    _LOG.info("Vorlauf-Warnung %s %s", schl, "quittiert" if body.get("quittiert", True) else "wieder aktiv")
    return web.json_response({"quittiert": sorted(q), "vorlauf": _VORLAUF["erg"]})


async def job_starten(request):
    art = request.match_info["art"]
    if art not in ("analyse", "attribute", "beide", "pruefung"):
        raise web.HTTPNotFound()
    laufend = Z.job
    ok = await (_starte_pruefung() if art == "pruefung" else starte_job(art, zusatz={"schritt": "analyse"} if art == "beide" else None))
    if not ok:
        return web.json_response({"gestartet": False, "job": laufend,
                                  "fehler": f"Es läuft bereits: {laufend['art'] if laufend else 'ein Job'}"}, status=409)
    return web.json_response({"gestartet": True, "job": Z.job}, status=202)


async def probelauf_summe(request):
    ziel, vm = _parameter(request)
    r = await asyncio.to_thread(Z.probelauf, ziel, vm)
    if not r:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    return web.json_response({"stand": r["stand"], "summe": r["summe"], "regeln": r["regeln"], "events": r.get("events", []),
                              "unbenutzt": r.get("unbenutzt")})      # Treffer, Zu-/Abgänge, Karenz der unbenutzt-Regeln


async def prognose_verlauf(request):
    """DB-Größe je Monat über den Prognosezeitraum – ohne Regeln, nur HA:standard, aktive (passive nur mit Haken), aktive + passive Regeln."""
    ziel, vm = _parameter(request)
    r = await asyncio.to_thread(Z.verlauf, ziel, vm)
    if not r:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    return web.json_response({**r, "historie": await asyncio.to_thread(Z.historie),
                              "einsatz_seit": await asyncio.to_thread(loeschen.einsatz_seit, LAEUFE_SUMME)})


async def zuwachs_events(request):
    """Event-Zuwachs pro Tag – Summe und je Event-Typ (Chart der Kachel Events). ?von=…&bis=… wie bei /api/zuwachs.
    ?muster=… (kommagetrennt, * und ? wie in Event-Regeln) beschränkt auf die passenden Event-Typen."""
    if not os.path.exists(ZUWACHS):
        return web.json_response({"fehler": "Noch keine Zuwachs-Statistik vorhanden"}, status=404)
    q = request.query
    try:
        von = zuwachs.datum_tag(q["von"]) if q.get("von") else None
        bis = zuwachs.datum_tag(q["bis"]) if q.get("bis") else None
    except ValueError:
        return web.json_response({"fehler": "von/bis als JJJJ-MM-TT oder Tageszahl angeben"}, status=400)
    # ?muster=script_*,call_service – nur passende Event-Typen (Zuwachs-Chart der Event-Regelkarte)
    muster = [x.strip() for x in q["muster"].split(",") if x.strip()] if "muster" in q else None
    erg = await asyncio.to_thread(zuwachs.lies_events, ZUWACHS, von, bis, muster)
    return web.json_response({**erg, "einsatz_seit": await asyncio.to_thread(loeschen.einsatz_seit, LAEUFE_SUMME)})


async def struktur_lesen(_request):
    """Letzter Tagesstand der Datenbank-Struktur (Reiter Dashboard) und der Stand davor; stand null ohne Erfassung."""
    erg = await asyncio.to_thread(struktur.lies, STRUKTUR)
    await asyncio.to_thread(bytewerte.messwerte_setzen, STRUKTUR)
    erg["zeilengroessen"] = bytewerte.MESSUNG          # Womit die Prognose rechnet
    return web.json_response(erg)


async def struktur_verlauf(request):
    """Zeilen je Tabelle der Tagesstände der letzten abgeschlossenen Tage bis gestern (Sparklines der Kacheln, Zeile
    Bestand); der laufende Tag zählt nie mit. ?tage=30 (1–400)."""
    try:
        tage = int(request.query.get("tage", "30"))
    except ValueError:
        return web.json_response({"fehler": "tage als Zahl angeben"}, status=400)
    return web.json_response(await asyncio.to_thread(struktur.verlauf, STRUKTUR, tage))


async def zuwachs_tage(request):
    """Neue Zeilen pro Tag (States, 5-Min, Langzeit, Attribute) aus zuwachs.db. ?entity=sensor.x (ohne: Summe aller Entitäten),
    ?von=2026-09-01&bis=2026-10-01 (auch als Tageszahl); None = Tag liegt außerhalb der Abdeckung der Quelle."""
    if not os.path.exists(ZUWACHS):
        return web.json_response({"fehler": "Noch keine Zuwachs-Statistik vorhanden"}, status=404)
    q = request.query
    try:
        von = zuwachs.datum_tag(q["von"]) if q.get("von") else None
        bis = zuwachs.datum_tag(q["bis"]) if q.get("bis") else None
    except ValueError:
        return web.json_response({"fehler": "von/bis als JJJJ-MM-TT oder Tageszahl angeben"}, status=400)
    erg = await asyncio.to_thread(zuwachs.lies, ZUWACHS, q.get("entity") or None, von, bis)
    return web.json_response({**erg, "einsatz_seit": await asyncio.to_thread(loeschen.einsatz_seit, LAEUFE_SUMME)})


async def werte_lesen(request):
    """Gespeicherte Werte einer Entität (States, 5-Min, Langzeit) aus der HA-DB, auf ≤ 400 Zeitfenster verdichtet.
    ?entity=sensor.x&tage=90 (0 = alles)."""
    q = request.query
    if not q.get("entity"):
        return web.json_response({"fehler": "entity fehlt"}, status=400)
    try:
        tage = max(0, min(3660, int(q.get("tage", "90"))))
    except ValueError:
        return web.json_response({"fehler": "tage als Zahl angeben"}, status=400)
    db = optionen().get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db")
    try:
        return web.json_response(await asyncio.to_thread(werte.lies, db, q["entity"], tage))
    except Exception as e:  # noqa: BLE001 – HA-DB nicht lesbar (z. B. im Testcontainer ohne Datenbank)
        _LOG.exception("Werte nicht lesbar")
        return web.json_response({"fehler": "Werte nicht lesbar (Einzelheiten im Protokoll der App)"}, status=500)


async def events_aufschluesselung(request):
    """Drilldown im Reiter Events: ?typ=call_service (Stufe 1: Dienste) und ?typ=call_service&schluessel=mqtt.publish (Stufe 2: Parameter).
    Ohne ?typ: welche Event-Typen aufschlüsselbar sind (Wert = hat Stufe 2)."""
    q = request.query
    if not q.get("typ"):
        return web.json_response({"typen": eventsplit.unterstuetzt()})
    db = optionen().get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db")
    try:
        return web.json_response(await asyncio.to_thread(eventsplit.lies, db, q["typ"], q.get("schluessel") or None))
    except ValueError as e:
        return web.json_response({"fehler": str(e)}, status=400)
    except Exception:  # noqa: BLE001 – HA-DB nicht lesbar
        _LOG.exception("Event-Aufschlüsselung nicht lesbar")
        return web.json_response({"fehler": "Aufschlüsselung nicht lesbar (Einzelheiten im Protokoll der App)"}, status=500)


async def klassen(_request):
    """Alle Paare domain|device_class aktiver und deaktivierter Entitäten aus der letzten Analyse – Auswahl für klasse-Regeln.
    zaehler = davon Zähler (state_class total/total_increasing), die der Zähler-Schutz von klasse-Regeln ausnimmt."""
    r = await asyncio.to_thread(Z.probelauf, None, False)
    if not r:
        return web.json_response({"klassen": [], "fehler": "Noch keine Analyse vorhanden"})
    zahl = {}
    for e in r["entitaeten"]:
        if rg.ist_verwaist(e["status"]) or not e.get("device_class"):
            continue
        k = zahl.setdefault(f'{e["domain"]}|{e["device_class"]}', [0, 0])
        k[0] += 1
        k[1] += (e.get("state_class") or "").startswith("total")
    return web.json_response({"klassen": [{"muster": m, "anzahl": a, "zaehler": z} for m, (a, z) in sorted(zahl.items())]})


async def plattformen(_request):
    """Alle Integrationen (platform der Registry) nicht verwaister Entitäten – Auswahl für herkunft-Regeln.
    Gleiche Form wie api/klassen; leer, solange der Cache noch keine Integration kennt (vor Cache-Version 7)."""
    r = await asyncio.to_thread(Z.probelauf, None, False)
    if not r:
        return web.json_response({"klassen": [], "fehler": "Noch keine Analyse vorhanden"})
    zahl = {}
    for e in r["entitaeten"]:
        if rg.ist_verwaist(e["status"]) or not e.get("plattform"):
            continue
        k = zahl.setdefault(e["plattform"], [0, 0])
        k[0] += 1
        k[1] += (e.get("state_class") or "").startswith("total")
    return web.json_response({"klassen": [{"muster": m, "anzahl": a, "zaehler": z} for m, (a, z) in sorted(zahl.items())],
                              **({} if zahl else {"fehler": "Keine Integrationen bekannt – bitte einmal neu analysieren"})})


async def geraete(_request):
    """Alle Geräte (device_id der Registry) mit nicht verwaisten Entitäten aus der letzten Analyse – Auswahl für
    geraet-Regeln. Gleiche Form wie api/klassen, dazu name (Gerätename) und info (Hersteller · Modell · Bereich)."""
    r = await asyncio.to_thread(Z.probelauf, None, False)
    if not r:
        return web.json_response({"klassen": [], "fehler": "Noch keine Analyse vorhanden"})
    zahl, name = {}, {}
    for e in r["entitaeten"]:
        d = e.get("device_id")
        if not d or rg.ist_verwaist(e["status"]):
            continue
        k = zahl.setdefault(d, [0, 0])
        k[0] += 1
        k[1] += (e.get("state_class") or "").startswith("total")
        if e.get("herkunft_art") == "geraet" and e.get("herkunft"):
            name.setdefault(d, (e["herkunft"], e.get("herkunft_info") or ""))
    liste = [{"muster": d, "anzahl": a, "zaehler": z, "name": name.get(d, ("", ""))[0], "info": name.get(d, ("", ""))[1]}
             for d, (a, z) in zahl.items()]
    liste.sort(key=lambda k: ((k["name"] or "~").lower(), k["muster"]))
    return web.json_response({"klassen": liste, **({} if liste else {"fehler": "Keine Geräte bekannt – bitte einmal neu analysieren"})})


async def pareto(request):
    """Wer schreibt am meisten? Stufen Top N mit Anteil am Zuwachs und Ersparnis bei `tage` Tagen Kurzzeit."""
    ziel, vm = _parameter(request)
    t = request.query.get("tage", "14")
    tage = int(t) if t.isdigit() and int(t) > 0 else 14
    r = await asyncio.to_thread(Z.probelauf, ziel, vm)
    if not r:
        return web.json_response({"stufen": [], "fehler": "Noch keine Analyse vorhanden"})

    def rechne():
        return optimierung.pareto(r, optimierung.histogramme(CACHE, ATTR), warnungen.kontext(HA_CONFIG), ziel, tage)
    return web.json_response(await asyncio.to_thread(rechne))


async def verursacher_lesen(request):
    """Reiter Analyse – Plattform → Gerät → Entität nach Zuwachs je Tag oder Bestand, Pareto-Kurve, Erstauftreten-Kohorten."""
    ziel, vm = _parameter(request)
    r = await asyncio.to_thread(Z.probelauf, ziel, vm)
    if not r:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    try:
        return web.json_response(await asyncio.to_thread(verursacher.baue, r, request.query))
    except ValueError:
        return web.json_response({"fehler": "von/bis als JJJJ-MM-TT angeben"}, status=400)


async def verursacher_baum(request):
    """Baum Integration → Gerät → Entität für den zoombaren Donut im Reiter Dashboard (je Vorhaltezeit)."""
    ziel, vm = _parameter(request)
    r = await asyncio.to_thread(Z.probelauf, ziel, vm)
    if not r:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    return web.json_response(await asyncio.to_thread(verursacher.baum, r, request.query))


async def prognose_vorhaltung(request):
    """Reiter Prognose › Vorhaltung: Kurzzeit-Prognose je Entität mit wirksamer Vorhaltedauer und Regel (Donut mit Drilldown)."""
    ziel, vm = _parameter(request)
    r = await asyncio.to_thread(Z.probelauf, ziel, vm)
    if not r:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    return web.json_response(await asyncio.to_thread(verursacher.vorhaltung, r))


async def verlauf_lesen(request):
    """Reiter Dashboard › Zeitverlauf – Zuwachs im Jahr/Monat/Tag-Verlauf, aufgeteilt nach Kategorie oder Tabelle."""
    if not os.path.exists(ZUWACHS):
        return web.json_response({"fehler": "Noch keine Zuwachs-Statistik vorhanden"}, status=404)
    ziel, vm = _parameter(request)
    r = await asyncio.to_thread(Z.probelauf, ziel, vm)
    if not r:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    try:
        bestand_sicht = request.query.get("sicht") == "bestand"      # Bestand statt Zuwachs
        if bestand_sicht and not os.path.exists(BESTAND):
            return web.json_response({"fehler": "Noch kein Bestand erfasst – er entsteht mit der nächsten Analyse"}, status=404)
        return web.json_response(await asyncio.to_thread(verlauf.baue, r, BESTAND if bestand_sicht else ZUWACHS, request.query))
    except ValueError as e:
        return web.json_response({"fehler": f"Ungültige Angabe: {e}"}, status=400)


SORTIERBAR = {"entity_id", "status", "rows", "rows_24h", "first_ts", "last_ts", "kz_first_ts", "lts_first_ts", "lts_rows", "kurz_rows",
              "loeschbar", "prognose_bytes", "herkunft", "labels", "device_class", "plattform",
              "loesch_summe", "loesch_states", "loesch_kurz", "loesch_lts", "loesch_attr_zeilen",
              "attr_bytes", "attr_zeilen", "attr_zuwachs_tag", "attr_avg", "attr_loesch", "attr_anteil", "loesch_mb", "faktor_bestand"}
ATTR_SUMMEN = ("attr_bytes", "attr_zuwachs_tag", "attr_loesch")


def summen(liste):
    """Summe bzw. Anzahl je Spalte."""
    s = {"entitaeten": len(liste), "geraete": len({e["device_id"] for e in liste if e.get("device_id")}),
         "plattformen": len({e["plattform"] for e in liste if e.get("plattform")}),
         "aktiv": 0, "deaktiviert": 0, "verwaist": 0, "rows": 0, "rows_24h": 0, "lts_rows": 0, "kurz_rows": 0, "loeschbar": 0,
         "loesch_summe": 0, "loesch_states": 0, "loesch_kurz": 0, "loesch_lts": 0, "loesch_attr_zeilen": None, "loesch_mb": 0,
         "first_ts": None, "last_ts": None, "kz_first_ts": None, "lts_first_ts": None,
         # Entitäten mit Label und Zahl verschiedener Labels
         "labels": sum(1 for e in liste if e.get("labels")),
         "label_namen": len({x["name"] for e in liste for x in e.get("labels_info") or []})}
    for art in rg.WERTE:
        s[art] = {"regel": 0, "std": 0}
    for k in ATTR_SUMMEN:
        s[k] = None          # None = keine Attribut-Analyse vorhanden
    s["attr_zeilen"], gewicht = None, 0
    for e in liste:
        for k in ATTR_SUMMEN:
            if e.get(k) is not None:
                s[k] = (s[k] or 0) + e[k]
        if e.get("attr_zeilen") is not None:
            s["attr_zeilen"] = (s["attr_zeilen"] or 0) + e["attr_zeilen"]
            gewicht += (e["rows"] or 0) * bytewerte.B_STATE
        s["aktiv" if e["status"] == "aktiv" else "deaktiviert" if e["status"] == "deaktiviert" else "verwaist"] += 1
        for k in ("rows", "rows_24h", "lts_rows", "kurz_rows"):   # kurz_rows
            s[k] += e[k] or 0
        s["loeschbar"] += e["loeschbar"]["states"] or 0
        for k in ("loesch_summe", "loesch_states", "loesch_kurz", "loesch_lts", "loesch_mb"):   # loesch_mb
            s[k] += e.get(k) or 0
        if e.get("loesch_attr_zeilen") is not None:
            s["loesch_attr_zeilen"] = (s["loesch_attr_zeilen"] or 0) + e["loesch_attr_zeilen"]
        if e["first_ts"] and (s["first_ts"] is None or e["first_ts"] < s["first_ts"]):
            s["first_ts"] = e["first_ts"]
        for k in ("kz_first_ts", "lts_first_ts"):
            if e.get(k) and (s[k] is None or e[k] < s[k]):
                s[k] = e[k]
        if e["last_ts"] and (s["last_ts"] is None or e["last_ts"] > s["last_ts"]):
            s["last_ts"] = e["last_ts"]
        for art in rg.WERTE:
            w = (e["werte"] or {}).get(art)
            if w:
                s[art]["regel" if w["regel"] else "std"] += 1
    # Ø Attributgröße und Anteil über die Auswahl (gewichtet, nicht Mittel der Prozente)
    nutz = (s["attr_bytes"] or 0) / bytewerte.B_ATTR_FAKTOR
    s["attr_avg"] = round(nutz / s["attr_zeilen"]) if s["attr_zeilen"] else None
    s["attr_anteil"] = round(100 * s["attr_bytes"] / (s["attr_bytes"] + gewicht), 1) if s["attr_bytes"] else None
    return s


_LABELS = {"schl": None, "daten": {}}


def _mit_labels(r):
    """HA-Labels (Entität und Gerät) live aus der Registry an die Entitäten hängen – ohne neue Analyse.
    Neu gelesen wird nur, wenn sich eine der drei Registry-Dateien geändert hat; danach je Probelauf-Stand einmal."""
    schl = tuple(Z.mtime(os.path.join(HA_CONFIG, ".storage", d)) for d in herkunft.LABEL_DATEIEN)
    if _LABELS["schl"] != schl:
        try:
            _LABELS["daten"] = herkunft.labels(HA_CONFIG)
        except Exception:  # noqa: BLE001 – Labels sind Zusatzinformation
            _LOG.exception("Labels nicht lesbar")
            _LABELS["daten"] = {}
        _LABELS["schl"] = schl
    if r.get("_labels_schl") != schl:
        for e in r["entitaeten"]:
            li = _LABELS["daten"].get(e["entity_id"]) or []
            e["labels_info"] = li
            e["labels"] = ", ".join(x["name"] for x in li)
        r["_labels_schl"] = schl
    return r


_AUFZEICHNUNG = {"schl": None, "daten": set()}


def _mit_aufzeichnung(r):
    """nicht_aufgezeichnet an jede Entität hängen (Stand der letzten Analyse). Eigenes Feld statt eines Eintrags in hinweise,
    damit Warnzeichen, Regelcheck und Statusbericht unverändert bleiben."""
    schl = Z.mtime(AUFZEICHNUNG)
    if _AUFZEICHNUNG["schl"] != schl:
        try:
            _AUFZEICHNUNG["daten"] = aufzeichnung.lade(AUFZEICHNUNG)
        except (OSError, ValueError, KeyError):
            _LOG.exception("Stand der Recorder-Filter nicht lesbar")
            _AUFZEICHNUNG["daten"] = set()
        _AUFZEICHNUNG["schl"] = schl
    if r.get("_aufzeichnung_schl") != schl:
        for e in r["entitaeten"]:
            e["nicht_aufgezeichnet"] = e["entity_id"] in _AUFZEICHNUNG["daten"]
        r["_aufzeichnung_schl"] = schl
    return r


_TREND = {"schl": None, "daten": {}}


def _mit_trend(r):
    """Trend der Schreibrate (wie Schreibratensprung im Statusbericht: 7 gemessene Tage gegen die 7 davor) aus zuwachs.db an jede Entität:
    trend (Stufe), trend_pct, trend_jetzt, trend_davor (Ø Zeilen je Tag). Neu gelesen bei geänderter zuwachs.db oder neuem Tag."""
    heute = (datetime.date.today() - datetime.date(1970, 1, 1)).days
    schl = (Z.mtime(ZUWACHS), heute)
    if _TREND["schl"] != schl:
        try:
            _TREND["daten"] = bericht.states_trend(ZUWACHS, heute) if os.path.exists(ZUWACHS) else {}
        except Exception:  # noqa: BLE001 – der Trend ist Zusatzinformation
            _LOG.exception("Trend der Schreibrate nicht lesbar")
            _TREND["daten"] = {}
        _TREND["schl"] = schl
    faktor = bericht.schwellen_aus_optionen(optionen())["schreibrate_faktor"]
    if r.get("_trend_schl") != (schl, faktor):
        for e in r["entitaeten"]:
            j, d = _TREND["daten"].get(e["entity_id"], (None, None))
            e["trend"] = bericht.trend_stufe(j, d, faktor)
            e["trend_pct"] = round((j - d) / d * 100) if j is not None and d else None
            e["trend_jetzt"], e["trend_davor"] = (round(j, 1) if j is not None else None), (round(d, 1) if d is not None else None)
        r["_trend_schl"] = (schl, faktor)
    return r


# „mit/ohne eigene Regel“ wie im Statusbericht (bericht.abdeckung): maßgeblich ist die Kurzzeit; die Auffangregel
# HA-Standard (eine echte Regel mit Muster *) zählt nicht als eigene Regel. Vorher zählte jede Regel in irgendeiner
# Spalte – mit aktivem HA-Standard hatte so jede Entität eine Regel, „ohne Regel“ blieb immer leer.
def _eigene_regel(e):
    rid = (((e.get("werte") or {}).get("kurzzeit")) or {}).get("regel")
    return bool(rid) and rid != rg.HA_STANDARD_ID


# Filter „neu seit Vergleichsstand“ – Entitäten, die in keinem Tagesstand bis zum Datum (bericht_staende) aktiv waren,
# wie „Neu seit …“ im Statusbericht. Die ID-Menge je Tagesstand wird zwischengespeichert (Datei und Änderungszeit als Schlüssel).
_NEU_BASIS = {"schl": None, "ids": None}


def _staende_daten():
    """ISO-Daten der vorhandenen Tagesstände, jüngste zuerst (Auswahl „neu seit“ in der Oberfläche)."""
    return [d.isoformat() for d, _p in reversed(bericht.staende(BERICHT_STAENDE))]


def _neu_basis(datum_iso):
    """Vereinigung der aktiven Entity-IDs aller Tagesstände bis einschließlich datum_iso (JJJJ-MM-TT) –
    „neu“ ist nur, was in keinem davon vorkommt. None, wenn es den Stand des Datums nicht (mehr) gibt."""
    alle = bericht.staende(BERICHT_STAENDE)
    ziel = next((d for d, _p in alle if d.isoformat() == datum_iso), None)
    if ziel is None:
        return None
    schl = tuple((p, Z.mtime(p)) for d, p in alle if d <= ziel)
    if _NEU_BASIS["schl"] != schl:
        _NEU_BASIS.update(schl=schl, ids=bericht.bekannte_ids(BERICHT_STAENDE, ziel))
    return _NEU_BASIS["ids"]


# Ansehen einer Empfehlung mit mehreren Entitäten: die ID-Liste wäre als GET-Parameter zu lang, daher legt die Oberfläche sie
# vorab ab (POST /api/idliste) und filtert mit f_liste=<Schlüssel>; gehalten werden die letzten 20 Listen
_IDLISTEN = {}


def _gefiltert(r, q, fehler_ziel=None):
    _mit_labels(r)
    _mit_trend(r)
    _mit_aufzeichnung(r)
    such = (q.get("q") or "").lower()
    liste_k = (q.get("f_liste") or "").strip()
    liste = None
    if liste_k.startswith(warnungen.LISTE_PRAEFIX):
        # Ohne Warnung ist niemand mehr betroffen: leere Tabelle statt aller Entitäten
        liste = _VORLAUF_IDS.get(liste_k.removeprefix(warnungen.LISTE_PRAEFIX), frozenset())
    elif liste_k:
        liste = _IDLISTEN.get(liste_k)
        if liste is None and fehler_ziel is not None:
            fehler_ziel["liste"] = "Liste nicht mehr vorhanden, bitte „Ansehen“ erneut wählen"
    domain, status_f, regel_f = q.get("domain"), q.get("status"), q.get("regel")
    neu_seit = (q.get("neu_seit") or "").strip()
    basis = _neu_basis(neu_seit) if neu_seit else None
    ab_ts = bericht.tagesbeginn_ts(neu_seit) if basis is not None else None
    if neu_seit and basis is None and fehler_ziel is not None:
        fehler_ziel["neu_seit"] = "Tagesstand nicht mehr vorhanden, Filter „neu seit“ wird ignoriert"
    hinweis = q.get("hinweis") == "1"
    spalten_ok, fehler, _aktiv = spaltenfilter.baue(q)
    if fehler_ziel is not None:
        fehler_ziel.update(fehler)
    out = []
    for e in r["entitaeten"]:
        if not spalten_ok(e):
            continue
        if such and such not in e["entity_id"]:
            continue
        if liste is not None and e["entity_id"] not in liste:
            continue
        if domain and e["domain"] != domain:
            continue
        if status_f == "aktiv" and e["status"] != "aktiv":
            continue
        if status_f == "verwaist" and not rg.ist_verwaist(e["status"]):
            continue
        if status_f == "deaktiviert" and e["status"] != "deaktiviert":
            continue
        # Tagesstände enthalten nur aktive Entitäten – „neu seit“ daher nur für heute aktive (wie der Bericht),
        # sonst erschienen alle deaktivierten und verwaisten Entitäten als neu
        if basis is not None and (e["entity_id"] in basis or e["status"] != "aktiv"):
            continue
        # Neu nur ohne Kurzzeitdaten vor dem Stichtag (erster KZe am Stichtag oder später); die Tagesstände
        # bleiben zusätzlich Bedingung, sonst erschiene nach jedem Löschlauf jede Entität mit kurzer Vorhaltung als neu
        if ab_ts is not None and bericht.daten_vor(e, ab_ts):
            continue
        if regel_f == "mit" and not _eigene_regel(e):
            continue
        if regel_f == "ohne" and (_eigene_regel(e) or rg.ist_verwaist(e["status"])):
            continue
        if regel_f and regel_f not in ("mit", "ohne") and regel_f not in {v["regel"] for v in (e["werte"] or {}).values() if v["regel"]}:
            continue
        if hinweis and not (e["hinweise"] or e["geschuetzt"]):
            continue
        out.append(e)
    # Mehrfachsortierung: sort=status,-rows (Minus = absteigend), stabil von der letzten Stufe her
    for k, ab in reversed(sortierung(q)):
        out.sort(key=_sortwert(k), reverse=ab)
    return out


def sortierung(q):
    """Sortierstufen [(spalte, absteigend)] aus sort=a,-b; alte Form sort=a&desc=1 bleibt gültig. Standard: -rows."""
    roh = [s.strip() for s in (q.get("sort") or "").split(",") if s.strip()]
    if len(roh) == 1 and not roh[0].startswith("-") and "desc" in q:
        roh = [("-" if q.get("desc", "1") == "1" else "") + roh[0]]
    stufen = [(s.lstrip("-"), s.startswith("-")) for s in roh if s.lstrip("-") in SORTIERBAR]
    return stufen or [("rows", True)]


def _sortwert(k):
    if k == "loeschbar":
        return lambda e: e["loeschbar"]["states"]
    if k in ("labels", "device_class", "plattform"):      # Ohne Label, Klasse bzw. Integration hinten (aufsteigend)
        return lambda e: (not e.get(k), (e.get(k) or "").lower())
    if k in ("entity_id", "status", "herkunft"):
        return lambda e: (e.get(k) or "").lower()
    return lambda e: e[k] if e[k] is not None else -1


async def entitaeten(request):
    ziel, vm = _parameter(request)
    r = await asyncio.to_thread(Z.probelauf, ziel, vm)
    if not r:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    fehler = {}
    liste = _gefiltert(r, request.query, fehler)
    if request.query.get("nur_ids") == "1":    # „alle N gefilterten auswählen“
        return web.json_response({"gesamt": len(liste), "ids": [e["entity_id"] for e in liste]})
    off =max(0, int(request.query.get("offset", 0) or 0))
    lim = int(request.query.get("limit", 100) or 0)          # 0 = alle
    seite = liste[off:off + lim] if lim > 0 else liste[off:]
    domains = sorted({e["domain"] for e in r["entitaeten"]})
    alle = r["entitaeten"]
    return web.json_response({"gesamt": len(liste), "alle": len(alle), "offset": off, "limit": lim, "domains": domains,
                              "filter_fehler": fehler, "optionen": spaltenfilter.optionen(alle), "staende": _staende_daten(),
                              "summen": {"gefiltert": summen(liste), "gesamt": summen(alle)},
                              "zeilen": seite})


class _SichererCsvWriter:
    """Textzellen, die mit = + - @ (oder Tab/CR) beginnen, bekommen ein ' vorangestellt – Tabellenkalkulationen
    führen sie sonst als Formel aus. Zahlen bleiben unverändert."""

    def __init__(self, buf):
        self._w = csv.writer(buf, delimiter=";")

    def writerow(self, zeile):
        self._w.writerow([("'" + z) if isinstance(z, str) and z[:1] in ("=", "+", "-", "@", "\t", "\r") else z for z in zeile])


async def export_csv(request):
    ziel, vm = _parameter(request)
    r = await asyncio.to_thread(Z.probelauf, ziel, vm)
    if not r:
        raise web.HTTPNotFound()
    buf = io.StringIO()
    w = _SichererCsvWriter(buf)
    w.writerow(["entity_id", "herkunft_art", "herkunft", "herkunft_info", "labels", "status", "rows", "rows_24h", "state_class", "device_class", "lts_rows", "kurz_rows",
                "kurzzeit", "kurzzeit_regel", "langzeit", "langzeit_regel",
                "loeschmenge_sofort_states", "loeschmenge_sofort_kurz", "loeschmenge_sofort_lts",
                "attr_bestand_bytes", "attr_zeilen", "attr_zuwachs_tag_bytes", "attr_avg_bytes",
                "loeschmenge_sofort_attr_bytes", "attr_anteil_prozent", "hinweise",
                # Erster/letzter über alle Datenarten, dahinter je Datenart
                *[f"{a}{k}" for a in ("", "states_", "kurz_", "lts_") for k in ("erster", "letzter")],
                "loeschmenge_sofort_bytes", "integration", "kurz_je_state_bestand", "nicht_aufgezeichnet"])   # Am Ende, damit die übrigen Spalten ihren Platz behalten
    ts = lambda t: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else ""  # noqa: E731
    zeilen = _gefiltert(r, request.query)      # hängt auch die Labels an
    name = "dbh_probelauf.csv"
    if request.method == "POST":               # „Auswahl als CSV“ – genau die gewählten Entitäten, ohne Filter
        ids = set((await request.json()).get("ids") or [])
        zeilen, name = [e for e in r["entitaeten"] if e["entity_id"] in ids], "dbh_auswahl.csv"
    for e in zeilen:
        wv = e["werte"] or {}
        zelle = lambda a, k: (wv.get(a) or {}).get(k) or ""  # noqa: E731
        w.writerow([e["entity_id"], e.get("herkunft_art", ""), e.get("herkunft", ""), e.get("herkunft_info", ""),
                    e.get("labels", ""), e["status"], e["rows"], e["rows_24h"], e["state_class"], e.get("device_class") or "", e["lts_rows"], e["kurz_rows"],
                    zelle("kurzzeit", "anzeige"), zelle("kurzzeit", "regel"), zelle("langzeit", "anzeige"), zelle("langzeit", "regel"),
                    e["loeschbar"]["states"], e["loeschbar"]["kurz"], e["loeschbar"]["lts"],
                    *[("" if e.get(k) is None else (round(e[k]) if isinstance(e[k], float) and k != "attr_anteil" else e[k]))
                      for k in ("attr_bytes", "attr_zeilen", "attr_zuwachs_tag", "attr_avg", "attr_loesch", "attr_anteil")],
                    " | ".join(e["hinweise"]),
                    *[ts(e.get(k)) for k in ("first_ts", "last_ts", "st_first_ts", "st_last_ts", "kurz_first_ts", "kurz_last_ts",
                                             "lts_first_ts", "lts_last_ts")], round(e.get("loesch_mb") or 0), e.get("plattform") or "",
                    "" if e.get("faktor_bestand") is None else round(e["faktor_bestand"], 2),
                    1 if e["nicht_aufgezeichnet"] else ""])
    return web.Response(text="﻿" + buf.getvalue(), content_type="text/csv", charset="utf-8",
                        headers={"Content-Disposition": f"attachment; filename={name}"})


async def regeln_lesen(_request):
    daten = rg.lade(REGELN, VORLAGE)
    return web.json_response({"daten": daten, "version": Z.mtime(REGELN),
                              "ueberschneidungen": rg.entity_ueberschneidungen(daten)})


async def regeln_schreiben(request):
    body = await request.json()
    # Wie Ersetzen gesperrt, solange ein Löschlauf läuft – der Lauf arbeitet nach dem Plan vom Start und sähe
    # eine Änderung (z. B. eine neue Schutz-Regel) nicht mehr
    alt_daten = rg.lade(REGELN, VORLAGE)
    neu = body["daten"]
    zusammen = None
    if float(body.get("version") or 0) != Z.mtime(REGELN) and isinstance(body.get("basis"), dict):
        # Regeln wurden inzwischen anderswo gespeichert – auf Regelebene zusammenführen, wenn keine der
        # hier geänderten Regeln (und keine geänderte Einstellung) dort ebenfalls geändert wurde
        zusammen = _regeln_zusammenfuehren(alt_daten, neu, body["basis"])
        if isinstance(zusammen, list):
            return web.json_response({"fehler": "Die Regeln wurden inzwischen in einem anderen Fenster geändert, auch "
                                      f"{', '.join(zusammen)}. Bitte neu laden und die Änderung erneut eintragen.",
                                      "konflikt": zusammen}, status=409)
        neu = zusammen
        body = {**body, "version": Z.mtime(REGELN)}
    gesperrt = _ersetzen_gesperrt(body)
    if gesperrt is not None:
        return gesperrt
    # HA-Standard ist nicht löschbar – fehlt sie in der Eingabe, bleibt sie mit ihrem bisherigen Schalter erhalten
    if all(r.get("id") != rg.HA_STANDARD_ID for r in neu.get("regeln") or []):
        alt = next((r for r in alt_daten["regeln"] if r["id"] == rg.HA_STANDARD_ID), None)
        if alt:
            neu = {**neu, "regeln": [*(neu.get("regeln") or []), alt]}
    daten = rg.speichere(REGELN, neu)
    _std_quittungen_verwerfen(alt_daten, daten)
    _LOG.info("Regeln gespeichert%s: %s", " (mit Änderung aus anderem Fenster zusammengeführt)" if zusammen else "",
              _regeln_aenderung_text(alt_daten, daten))       # Nachvollziehbar, wer wann was geändert hat
    return web.json_response({"daten": daten, "version": Z.mtime(REGELN), "zusammengefuehrt": bool(zusammen),
                              "ueberschneidungen": rg.entity_ueberschneidungen(daten)})


def _regeln_je_id(daten):
    return {r.get("id"): r for r in (daten or {}).get("regeln") or [] if isinstance(r, dict)}


def _regeln_aenderung_text(alt, neu):
    """Kurze Zusammenfassung für das Log, z. B. „R27 geändert, R90 neu, R12 entfernt, attribut_standard“."""
    a, n = _regeln_je_id(alt), _regeln_je_id(neu)
    teile = [f"{i} geändert" for i in n if i in a and n[i] != a[i]] + [f"{i} neu" for i in n if i not in a] \
        + [f"{i} entfernt" for i in a if i not in n]
    teile += [k for k in sorted(set(alt or {}) | set(neu or {})) if k != "regeln" and (alt or {}).get(k) != (neu or {}).get(k)]
    return ", ".join(teile) or "keine Änderung"


def _regeln_zusammenfuehren(aktuell, neu, basis):
    """Neu wurde auf dem Stand basis bearbeitet, inzwischen gilt aktuell. basis = {"regeln": {id: Regel|None},
    "felder": {schluessel: wert}} enthält nur, was der Aufrufer geändert hat, im Zustand vor seiner Änderung.
    Rückgabe: zusammengeführte Daten, oder die Liste der Regel-IDs/Felder, die auch anderswo geändert wurden (Konflikt)."""
    akt, nn = _regeln_je_id(aktuell), _regeln_je_id(neu)
    b_regeln = basis.get("regeln") if isinstance(basis.get("regeln"), dict) else {}
    b_felder = basis.get("felder") if isinstance(basis.get("felder"), dict) else {}
    konflikt = [i for i, alt in b_regeln.items() if akt.get(i) != alt]
    konflikt += [k for k, alt in b_felder.items() if k != "regeln" and aktuell.get(k) != alt]
    if konflikt:
        return konflikt
    regeln = []
    for r in aktuell.get("regeln") or []:
        i = r.get("id")
        if i in b_regeln:
            if i in nn:
                regeln.append(nn[i])          # geändert
            continue                          # sonst entfernt
        regeln.append(r)
    regeln += [nn[i] for i in b_regeln if i in nn and i not in akt]      # neu angelegt
    daten = {**aktuell, "regeln": regeln}
    for k in b_felder:
        if k != "regeln" and k in neu:
            daten[k] = neu[k]
    return daten


# Regeln verwalten – Zurücksetzen, Sicherungen, Export und Import.
# Jede Ersetzung legt vorher eine Sicherung an und ist gesperrt, solange ein Löschlauf läuft.
def _ersetzen_gesperrt(body):
    if Z.job and Z.job.get("art") == "loeschen":
        return web.json_response({"fehler": "gesperrt, solange der Löschlauf läuft"}, status=409)
    if float(body.get("version") or 0) != Z.mtime(REGELN):
        # Verständlicher Text (Ursache ist fast immer ein anderes Fenster oder Gerät)
        return web.json_response({"fehler": "Die Regeln wurden inzwischen in einem anderen Fenster geändert – bitte neu laden."},
                                 status=409)
    return None


def _std_quittungen_verwerfen(alt, neu):
    """Ändert sich HA:standard (Kurz- bzw. Langzeit oder aktiv; Speichern, Import, Wiederherstellen,
    Zurücksetzen …), gilt das Wegklicken der Warnung dieser Art nicht mehr – auch nicht für eine früher schon einmal quittierte
    Grenze und auch bei einer Verlängerung. Der Dialog HA-Standard quittiert beim Kürzen erst nach dem Speichern."""
    a = _regeln_je_id(alt).get(rg.HA_STANDARD_ID) or {}
    n = _regeln_je_id(neu).get(rg.HA_STANDARD_ID) or {}
    arten = [art for art in ("kurzzeit", "langzeit")
             if rg.in_tagen(a.get(art)) != rg.in_tagen(n.get(art)) or bool(a.get("aktiv")) != bool(n.get("aktiv"))]
    if not arten:
        return
    q = _vorlauf_quittiert()
    praefixe = tuple(":".join(("ha_standard", art, "")) for art in arten)
    rest = {k: v for k, v in q.items() if not k.startswith(praefixe)}
    if len(rest) != len(q):
        bericht.schreibe_json(VORLAUF_QUITT, rest)


def _ersetze_regeln(daten, grund):
    sicherung = rg.sichere(REGELN, SICHERUNGEN, grund)
    alt = rg.lade(REGELN, VORLAGE)
    daten = rg.speichere(REGELN, daten)
    _std_quittungen_verwerfen(alt, daten)
    _LOG.info("Regeln ersetzt (%s): %d Regeln, davon %d aktiv; Sicherung %s", grund, *rg.kennzahlen(daten).values(), sicherung)
    return web.json_response({"daten": daten, "version": Z.mtime(REGELN), "sicherung": sicherung,
                              "ueberschneidungen": rg.entity_ueberschneidungen(daten)})


def _vorlage():
    with open(VORLAGE, encoding="utf-8") as f:
        return rg.lies_import(json.load(f))


async def regeln_verwalten(_request):
    """Kennzahlen für die Rückfragen: aktuelle Regeln, Startregeln und die Liste der Sicherungen.
    Startvorlage markiert Stände mit genau dem Inhalt der Startregeln."""
    vorlage = _vorlage()
    fp = rg.fingerabdruck(vorlage)
    return web.json_response({"aktuell": rg.kennzahlen(rg.lade(REGELN, VORLAGE), fp), "vorlage": rg.kennzahlen(vorlage),
                              "sicherungen": rg.liste_sicherungen(SICHERUNGEN, fp), "behalten": rg.SICHERUNGEN_BEHALTEN,
                              "gesperrt": bool(Z.job and Z.job.get("art") == "loeschen")})


async def regeln_zuruecksetzen(request):
    body = await request.json()
    gesperrt = _ersetzen_gesperrt(body)
    return gesperrt if gesperrt is not None else _ersetze_regeln(_vorlage(), "zuruecksetzen")


async def regeln_wiederherstellen(request):
    body = await request.json()
    try:
        daten = rg.lies_sicherung(SICHERUNGEN, body.get("name"))
    except (rg.RegelFehler, ValueError) as e:
        return web.json_response({"fehler": str(e)}, status=400)
    gesperrt = _ersetzen_gesperrt(body)
    return gesperrt if gesperrt is not None else _ersetze_regeln(daten, "wiederherstellen")


async def regeln_export(_request):
    daten = rg.lade(REGELN, VORLAGE)
    inhalt = {"_export": {"app": "RS DB Hygiene Manager", "zeit": time.strftime("%Y-%m-%d %H:%M:%S")}, **daten}
    name = f"rs_db_hygiene_regeln_{time.strftime('%Y-%m-%d')}.json"
    return web.Response(text=json.dumps(inhalt, ensure_ascii=False, indent=1), content_type="application/json", charset="utf-8",
                        headers={"Content-Disposition": f"attachment; filename={name}"})


async def regeln_import(request):
    """Importierte Datei prüfen (pruefen = true: nur Vorschau) bzw. die Regeln damit ersetzen."""
    body = await request.json()
    try:
        daten = rg.lies_import(body.get("datei"))
    except (rg.RegelFehler, ValueError, TypeError) as e:
        return web.json_response({"fehler": str(e)}, status=400)
    if body.get("pruefen"):
        return web.json_response({"neu": rg.kennzahlen(daten), "aktuell": rg.kennzahlen(rg.lade(REGELN, VORLAGE)),
                                  "export": (body.get("datei") or {}).get("_export")})
    gesperrt = _ersetzen_gesperrt(body)
    return gesperrt if gesperrt is not None else _ersetze_regeln(daten, "import")


async def regel_vorschau(request):
    """Welche Entitäten träfe diese Regel – wo wird sie überstimmt und was bewirkt sie ?

    Treffer: die Regel allein betrachtet (mit Zähler-Schutz). Überstimmt: im vollständigen Regelwerk, in das die
    Regel an ihrer Stelle eingesetzt wird (bestehende ID ersetzt, neue am Ende), gewinnt bei mindestens einem Wert,
    den sie setzt, eine andere Regel. Wirkung: zusätzliche Löschmenge sofort und Ersparnis im Prognosezeitraum
    gegenüber den heutigen Regeln (optimierung.wirkung).
    """
    body = await request.json()
    regel = rg.normalisiere({"regeln": [body], "events": {}})["regeln"][0]
    ziel, vm = _parameter(request)
    r = await asyncio.to_thread(Z.probelauf, ziel, vm)
    if not r:
        return web.json_response({"anzahl": 0, "treffer": [], "fehler": "Noch keine Analyse vorhanden"})
    bestand = rg.lade(REGELN, VORLAGE)
    hist = await asyncio.to_thread(optimierung.histogramme, CACHE, ATTR)
    fn = optimierung.event_wirkung if regel["typ"] == "event" else optimierung.wirkung
    erg = await asyncio.to_thread(fn, regel, r, bestand, hist, ziel)
    # Die Wirkung oben vergleicht mit dem heutigen Regelwerk – bei einer gespeicherten Regel ist sie selbst darin
    # enthalten, unverändert also 0. Dazu die Ersparnis der gespeicherten Fassung wie in „Prognosen je Regel“ (gegenüber
    # „ohne Regeln“); die Karte zeigt gespeichert + Änderung. None = Regel noch nicht gespeichert bzw. im Probelauf ohne Wirkung.
    gesp = next((x for x in r.get("regeln", []) if x.get("regel") == regel["id"]), None)
    erg["ersparnis_gespeichert"] = gesp["ersparnis_bytes"] if gesp else None
    erg["gespeichert"] = any(x["id"] == regel["id"] for x in bestand["regeln"])
    return web.json_response(erg)


async def optimierungen(request):
    """Regelvorschläge aus der letzten Analyse."""
    ziel, vm = _parameter(request)
    r = await asyncio.to_thread(Z.probelauf, ziel, vm)
    if not r:
        return web.json_response({"vorschlaege": [], "fehler": "Noch keine Analyse vorhanden"})

    def rechne():
        hist = optimierung.histogramme(CACHE, ATTR)
        ktx = warnungen.kontext(HA_CONFIG)
        return optimierung.vorschlaege(r, rg.lade(REGELN, VORLAGE), hist, ktx, HA_CONFIG,
                                       optimierung.lies_ignoriert(DATA), ziel)
    t0 = time.time()
    liste = await asyncio.to_thread(rechne)
    return web.json_response({"vorschlaege": liste, "stand": r["stand"], "dauer_s": round(time.time() - t0, 2)})


async def idliste_ablegen(request):
    ids = frozenset(str(i) for i in ((await request.json()).get("ids") or []))
    schl = hashlib.md5("\n".join(sorted(ids)).encode()).hexdigest()[:12]
    _IDLISTEN.pop(schl, None)
    _IDLISTEN[schl] = ids
    while len(_IDLISTEN) > 20:
        del _IDLISTEN[next(iter(_IDLISTEN))]
    return web.json_response({"schluessel": schl})


async def optimierung_ignorieren(request):
    body = await request.json()
    ids = body["ids"] if isinstance(body.get("ids"), list) else [body.get("id") or ""]     # ids: mehrere Zeilen eines Befunds auf einmal
    s = await asyncio.to_thread(optimierung.setze_ignoriert, DATA, [str(i) for i in ids], bool(body.get("ignorieren", True)))
    return web.json_response({"ignoriert": sorted(s)})


async def _regelcheck_daten():
    """Regelwerk-Check auf dem Probelauf (nur aktive Regeln) – zwischengespeichert je Stand."""
    r = await asyncio.to_thread(Z.probelauf, None, False)
    if not r:
        return None, None, None
    bestand = rg.lade(REGELN, VORLAGE)
    ign = optimierung.lies_ignoriert(DATA)
    live = await asyncio.to_thread(tote.live_oder_none, ENTITY_REGISTRY)     # Tote Muster live prüfen (30 s Zwischenspeicher)
    umb = await asyncio.to_thread(_umbenennungen)                              # Umbenannte getrennt von toten Mustern
    kaum = _kaum_volumen_mb()
    karten = await asyncio.to_thread(kartenbedarf.lies, HA_CONFIG) + await asyncio.to_thread(abfragebedarf.lies, HA_CONFIG)
    schl = (id(r), (r.get("stand") or {}).get("analyse_zeit"), Z.mtime(REGELN), tuple(sorted(ign)), id(live[0]) if live else None,
            tuple(sorted(umb.items())), kaum, karten)
    return r, bestand, await asyncio.to_thread(regelcheck.berechne, r, bestand, ign, schl, live, umb, kaum, karten)


def _kaum_volumen_mb():
    """Option regelcheck_kaum_volumen_mb (Vorgabe 20, 0 = Befund „kaum Volumen“ aus)."""
    try:
        return max(0, int(optionen().get("regelcheck_kaum_volumen_mb", regelcheck.KAUM_VOLUMEN_MB)))
    except (TypeError, ValueError):
        return regelcheck.KAUM_VOLUMEN_MB


async def _tote_befund():
    """(Regeldaten, Bezug der Prüfung, Probelauf-Zeilen je Entität) – live, ersatzweise nach der Analyse."""
    bestand = rg.lade(REGELN, VORLAGE)
    pl = await asyncio.to_thread(Z.probelauf, None, False)
    live = await asyncio.to_thread(tote.live_oder_none, ENTITY_REGISTRY, True)
    ents = (pl or {}).get("entitaeten", [])
    return bestand, tote.bezug(ents, live), {e["entity_id"]: e for e in ents}, pl is not None


async def regeln_tote(_request):
    """Regeln mit toten Entitäten samt Befund und den Daten, die noch in der DB liegen."""
    bestand, bz, zeilen, analyse_da = await _tote_befund()
    if bz["live"] is None and not analyse_da:
        return web.json_response({"verfuegbar": False, "grund": "Weder HA noch eine Analyse liefert den Stand der Entitäten – bitte zuerst eine Analyse starten."})
    gefunden = tote.finde(bestand, bz)
    umbenannt = await asyncio.to_thread(_umbenennungen) if gefunden else {}
    regeln, anzahl, n_umbenannt = [], 0, 0
    for r in bestand["regeln"]:
        if r["id"] not in gefunden:
            continue
        eintraege = []
        for t in gefunden[r["id"]]:
            e = zeilen.get(t["muster"]) or {}
            neu = umbenannt.get(t["muster"])
            eintraege.append({**t, "text": tote.UMBENANNT_TEXT if neu else tote.GRUND_TEXT[t["grund"]], "neu": neu,
                              "rows": e.get("rows") or 0, "lts_rows": e.get("lts_rows") or 0, "analyse": bool(e)})
            n_umbenannt += bool(neu)
        anzahl += len(eintraege)
        regeln.append({"regel": r["id"], "name": r["name"], "typ": r["typ"], "aktiv": r["aktiv"], "muster_gesamt": len(r["muster"]),
                       "ganz": len(eintraege) == len(r["muster"]), "eintraege": eintraege})
    return web.json_response({"verfuegbar": True, "live": bz["live"] is not None, "anzahl": anzahl, "umbenannt": n_umbenannt,
                              "regeln": regeln})


async def regeln_tote_ersetzen(request):
    """Gewählte tote Einträge umbenannter Entitäten in den Regeln durch die heutige ID ersetzen. Befund und Umbenennungen
    werden hier frisch berechnet, die Anzeige gibt nur die Auswahl vor. Sicherung der Regeln wie beim Entfernen; an HA und der
    Datenbank wird nichts verändert."""
    body = await request.json()
    gesperrt = _ersetzen_gesperrt(body)
    if gesperrt is not None:
        return gesperrt
    bestand, bz, _zeilen, _da = await _tote_befund()
    umbenannt = await asyncio.to_thread(_umbenennungen)
    neu, bericht = tote.ersetze(bestand, tote.finde(bestand, bz), umbenannt, body.get("auswahl"))
    if not bericht["muster"]:
        return web.json_response({"fehler": "Nichts zu ersetzen – die gewählten Einträge sind nicht mehr tot, schon ersetzt oder nicht als umbenannt erkannt"}, status=409)
    try:
        antwort = _ersetze_regeln(neu, "umbenannt_ersetzt")
    except rg.RegelFehler as e:
        return web.json_response({"fehler": str(e)}, status=400)
    _LOG.info("Umbenannte Entitäten in Regeln ersetzt: %d Einträge, Regeln geändert %s", bericht["muster"], bericht["regeln_geaendert"])
    return web.json_response({**json.loads(antwort.text), "bericht": bericht})


_UMB = {"schl": None, "daten": None}


def _umbenennungen_oder_none():
    """{alte ID: heutige ID} aus Registry und allen gespeicherten Tagesständen; None, wenn die Registry nicht lesbar ist.
    Die eine Quelle für Dialog, Regelwerk-Check und Statusbericht; zwischengespeichert, solange sich die Registry-Datei
    und die Tagesstände nicht ändern (sonst läse jeder Regelwerk-Check alle Tagesstände neu)."""
    try:
        schl = (os.path.getmtime(ENTITY_REGISTRY),
                tuple((p, os.path.getmtime(p)) for _d, p in bericht.staende(BERICHT_STAENDE)))
        if _UMB["schl"] != schl:
            _UMB.update(schl=schl, daten=bericht.umbenennungen(_registry_lesen(), BERICHT_STAENDE))
        return _UMB["daten"]
    except (OSError, ValueError):
        return None


def _umbenennungen():
    """Wie _umbenennungen_oder_none, Registry nicht lesbar → {}: die Einträge stehen dann mit ihrem gewöhnlichen Befund da."""
    return _umbenennungen_oder_none() or {}


async def regeln_tote_entfernen(request):
    """Gewählte tote Einträge aus den Regeln nehmen. Der Befund wird hier frisch berechnet, die Anzeige gibt nur die Auswahl vor.
    Sicherung der Regeln wie bei Import und Wiederherstellen; an HA und der Datenbank wird nichts verändert."""
    body = await request.json()
    gesperrt = _ersetzen_gesperrt(body)
    if gesperrt is not None:
        return gesperrt
    bestand, bz, _zeilen, _da = await _tote_befund()
    neu, bericht = tote.entferne(bestand, tote.finde(bestand, bz), body.get("auswahl"))
    if not bericht["muster"]:
        return web.json_response({"fehler": "Nichts zu entfernen – die Einträge sind inzwischen nicht mehr tot oder schon weg"}, status=409)
    try:
        antwort = _ersetze_regeln(neu, "tote_entitaeten")
    except rg.RegelFehler as e:
        return web.json_response({"fehler": str(e)}, status=400)
    _LOG.info("Tote Entitäten aus Regeln entfernt: %d Einträge, Regeln geändert %s, ganz entfernt %s",
              bericht["muster"], bericht["regeln_geaendert"], bericht["regeln_entfernt"])
    return web.json_response({**json.loads(antwort.text), "bericht": bericht})


async def regeln_entitaeten_entfernen(request):
    """Ausgewählte Entitäten aus einer Regel nehmen (Entitätentabelle › „Aus Regel entfernen“).
    Ohne `regel` nur die Übersicht: welche Regeln nennen Entitäten der Auswahl mit fester ID. Mit `regel` wird entfernt –
    mit Sicherung der Regeln wie bei den toten Einträgen; an HA und der Datenbank ändert sich nichts."""
    body = await request.json()
    ids = [str(i) for i in body.get("ids") or []]
    regel_id = body.get("regel")
    if not regel_id:
        return web.json_response({"regeln": tote.treffer_in_regeln(rg.lade(REGELN, VORLAGE), ids), "version": Z.mtime(REGELN)})
    gesperrt = _ersetzen_gesperrt(body)
    if gesperrt is not None:
        return gesperrt
    neu, bericht = tote.entferne_ids(rg.lade(REGELN, VORLAGE), ids, str(regel_id))
    if not bericht["muster"]:
        return web.json_response({"fehler": "Nichts zu entfernen – die Entitäten stehen nicht (mehr) mit fester ID in dieser Regel"}, status=409)
    try:
        antwort = _ersetze_regeln(neu, "entitaeten_entfernt")
    except rg.RegelFehler as e:
        return web.json_response({"fehler": str(e)}, status=400)
    _LOG.info("Entitäten aus Regel %s entfernt: %d Einträge, Regel ganz entfernt: %s", regel_id, bericht["muster"], bericht["regel_entfernt"])
    return web.json_response({**json.loads(antwort.text), "bericht": bericht})


async def regeln_passende(request):
    """Regeln mit Entitätenliste samt Bewertung für die Auswahl („Regel erweitern“). Liest nur."""
    body = await request.json()
    r = await asyncio.to_thread(Z.probelauf, None, False)
    if not r:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    regeln = await asyncio.to_thread(regelcheck.passende_regeln, rg.lade(REGELN, VORLAGE), r["entitaeten"], [str(i) for i in body.get("ids") or []],
                                     r["stand"]["purge_keep_days"], body.get("bedarf"))
    return web.json_response({"regeln": regeln})


async def regeln_entitaeten_hinzufuegen(request):
    """Ausgewählte Entitäten als feste Einträge in eine bestehende Regel aufnehmen (Entitätentabelle › „Regel erweitern“).
    Sicherung der Regeln wie bei „Aus Regel entfernen“; an HA und der Datenbank ändert sich nichts."""
    body = await request.json()
    ids = [str(i) for i in body.get("ids") or []]
    gesperrt = _ersetzen_gesperrt(body)
    if gesperrt is not None:
        return gesperrt
    try:
        neu, bericht = tote.fuege_ids_hinzu(rg.lade(REGELN, VORLAGE), ids, str(body.get("regel") or ""))
    except ValueError as e:
        return web.json_response({"fehler": str(e)}, status=400)
    if not bericht["muster"]:
        return web.json_response({"fehler": "Nichts hinzuzufügen – die Entitäten stehen schon in dieser Regel"}, status=409)
    try:
        antwort = _ersetze_regeln(neu, "entitaeten_hinzugefuegt")
    except rg.RegelFehler as e:
        return web.json_response({"fehler": str(e)}, status=400)
    _LOG.info("Entitäten in Regel %s aufgenommen: %d neue Einträge, %d schon vorhanden", body.get("regel"), bericht["muster"], bericht["schon"])
    return web.json_response({**json.loads(antwort.text), "bericht": bericht})


async def regelcheck_lesen(_request):
    t0 = time.time()
    _r, _b, daten = await _regelcheck_daten()
    if daten is None:
        return web.json_response({"befunde": [], "fehler": "Noch keine Analyse vorhanden"})
    # tote_gesamt und umbenannt_gesamt der Zusammenfassung sind getrennt
    return web.json_response({**daten, "dauer_s": round(time.time() - t0, 2)})


async def _regelcheck_variante(body):
    r, bestand, daten = await _regelcheck_daten()
    if daten is None:
        raise ValueError("Noch keine Analyse vorhanden")
    b = regelcheck.finde(daten, str(body.get("id") or ""))
    if not b:
        raise ValueError("Befund nicht mehr vorhanden – bitte neu laden")
    v = await asyncio.to_thread(regelcheck.variante_fuer, r, bestand, b, int(body.get("variante") or 0),
                                body.get("auswahl"), body.get("name"))
    return bestand, v


async def regelcheck_vorschau(request):
    """Variante eines Befunds neu bewerten (Teilauswahl und Name beim Zusammenlegen)."""
    try:
        _b, v = await _regelcheck_variante(await request.json())
    except ValueError as e:
        return web.json_response({"fehler": str(e)}, status=400)
    return web.json_response(v)


async def regelcheck_uebernehmen(request):
    """Variante übernehmen – mit Sicherung der Regeln wie bei Import und Wiederherstellen."""
    body = await request.json()
    gesperrt = _ersetzen_gesperrt(body)
    if gesperrt is not None:
        return gesperrt
    try:
        bestand, v = await _regelcheck_variante(body)
        return _ersetze_regeln(regelcheck.anwenden(bestand, v), "regelcheck")
    except (rg.RegelFehler, ValueError) as e:
        return web.json_response({"fehler": str(e)}, status=400)


async def muster_verdichten(request):
    """Platzhalter-Muster für eine Auswahl von Entity-IDs."""
    body = await request.json()
    r = await asyncio.to_thread(Z.probelauf, None, False)
    if not r:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    return web.json_response(await asyncio.to_thread(optimierung.verdichte, list(body.get("ids") or []), r))


async def entitaet_liste(_request):
    """Kompakte Liste aller Entitäten für Autovervollständigung und „Regel für …“ –
    [entity_id, Zeilen je Tag, nicht verwaist (1/0; glob-Regeln treffen auch Deaktivierte), Zähler (1/0), device_class, Status]."""
    r = await asyncio.to_thread(Z.probelauf, None, False)
    if not r:
        return web.json_response({"e": []})
    return web.json_response({"e": [[e["entity_id"], e["rows_24h"] or 0, int(not rg.ist_verwaist(e["status"])),
                                     int((e.get("state_class") or "").startswith("total")), e.get("device_class") or "", e["status"]]
                                    for e in r["entitaeten"]]})


async def regel_pruefen(request):
    """Warnungen vor dem Speichern einer Regel (Energie-Dashboard, Zähler, kurze Kurzzeit, Helfer, breite Event-Muster)."""
    body = await request.json()
    regel = rg.normalisiere({"regeln": [body], "events": {}})["regeln"][0]
    pl = await asyncio.to_thread(Z.probelauf, None, False)
    if not pl:
        return web.json_response({"warnungen": []})
    ktx = await asyncio.to_thread(warnungen.kontext, HA_CONFIG)
    return web.json_response({"warnungen": await asyncio.to_thread(warnungen.pruefe_regel, regel, pl, ktx)})


def _lts_ohne_lesen():
    """Zeilen von lts_ohne_entitaet (nur Statistiken, deren Entität es in HA nicht mehr gibt) als Liste von dicts."""
    if not os.path.exists(CACHE):
        return []
    import sqlite3
    con = sqlite3.connect(f"file:{CACHE}?mode=ro", uri=True)
    try:
        spalten = [d[0] for d in con.execute("SELECT * FROM lts_ohne_entitaet LIMIT 0").description]
        return [dict(zip(spalten, x)) for x in con.execute("SELECT * FROM lts_ohne_entitaet ORDER BY rows DESC, statistic_id")]
    finally:
        con.close()


async def lts_ohne(_request):
    z = await asyncio.to_thread(_lts_ohne_lesen)
    try:   # Gesperrte Zeilen (Energie-Dashboard, Helfer) für die Auswahl zum Löschen
        ktx = await asyncio.to_thread(warnungen.kontext, HA_CONFIG)
    except Exception:  # noqa: BLE001 – dann ist nichts auswählbar
        _LOG.exception("Energie- und Helfer-Quellen nicht ermittelt")
        ktx = None
    for r in z:
        r["zaehler"] = bool(r.get("has_sum"))
        r["sperre"] = ("unbekannt" if ktx is None else "energie" if r["statistic_id"] in ktx["energie"]
                       else "helfer" if r["statistic_id"] in ktx["helfer"] else "")
    return web.json_response(z)


async def lts_loeschen(request):
    """Ausgewählte Statistiken ohne Entität endgültig löschen (samt statistics_meta) – als Löschlauf mit Protokoll.

    Body: {"statistic_ids": [...], "zaehler_bestaetigt": bool}. Nur Einträge aus dem Reiter (nicht in HA laut Analyse), live
    erneut geprüft; Quellen des Energie-Dashboards und von Helfern sind gesperrt; Zähler nur mit eigener Bestätigung."""
    body = await request.json()
    ids = [x for x in (body.get("statistic_ids") or []) if isinstance(x, str) and x]
    if not ids:
        return web.json_response({"fehler": "Keine Statistik ausgewählt."}, status=400)
    if len(ids) > 500:
        return web.json_response({"fehler": "Höchstens 500 Statistiken auf einmal."}, status=400)
    frei, _g, grenze_b, _ga = _loesch_optionen()
    token = os.environ.get("SUPERVISOR_TOKEN")
    gruende = []
    if not frei:
        gruende.append("Hauptschalter aus: „Löschen freigegeben“ einschalten (Einstellungen → Apps → RS DB Hygiene Manager → Konfiguration); wirkt erst nach einem Neustart der App.")
    if Z.job:
        gruende.append(f"Es läuft bereits: {JOBNAMEN.get(Z.job.get('art'), Z.job.get('art'))}.")
    if not token:
        gruende.append("Kein Zugang zur HA-API (SUPERVISOR_TOKEN fehlt).")
    if not gruende and not await asyncio.to_thread(_integration_da):
        gruende.append("Die Integration RS DB Hygiene ist nicht aktiv – Statistiken lassen sich nur über sie löschen.")
    schema = await asyncio.to_thread(_schema_befund)
    if schema.get("befund"):
        gruende.append(schema["befund"]["text"])
    if schaden := await asyncio.to_thread(db_pruefung.schaden, DB_PRUEFUNG):
        gruende.append(db_pruefung.sperrtext(schaden))
    if not gruende:
        bk = await asyncio.to_thread(loeschen.backup_laeuft, token)
        if bk[0]:
            gruende.append(f"Backup läuft ({bk[1]}) – bitte danach erneut versuchen.")
    if gruende:
        return web.json_response({"fehler": " ".join(gruende)}, status=409)
    zeilen = {r["statistic_id"]: r for r in await asyncio.to_thread(_lts_ohne_lesen)}
    fremd = [x for x in ids if x not in zeilen]
    if fremd:
        return web.json_response({"fehler": "Nicht (mehr) in der Liste der Statistiken ohne Entität – bitte neu laden: "
                                  + ", ".join(fremd[:5])}, status=409)
    try:
        ktx = await asyncio.to_thread(warnungen.kontext, HA_CONFIG)
    except Exception:  # noqa: BLE001 – unlesbare Quellen sperren das Löschen, statt den Aufruf abbrechen zu lassen
        _LOG.exception("Energie- und Helfer-Quellen nicht ermittelt")
        return web.json_response({"fehler": "Energie- und Helfer-Quellen nicht lesbar – es wird nichts gelöscht."}, status=409)
    sperre = _sperre_meta(ktx)
    gesperrt = [x for x in ids if x in sperre]
    if gesperrt:
        return web.json_response({"fehler": "Gesperrt (Quelle des Energie-Dashboards oder eines Helfers): " + ", ".join(gesperrt[:5])}, status=409)
    zaehler = [x for x in ids if zeilen[x].get("has_sum")]
    if zaehler and not body.get("zaehler_bestaetigt"):
        return web.json_response({"fehler": "Zähler ausgewählt – bitte das Löschen der Zählerstatistik eigens bestätigen.",
                                  "zaehler": zaehler}, status=409)
    da = await asyncio.to_thread(loeschen.entitaeten_in_ha, token, ENTITY_REGISTRY)
    if da is None:
        return web.json_response({"fehler": "Prüfung, ob die Entitäten in HA existieren, nicht möglich – es wird nichts gelöscht."}, status=409)
    wieder = [x for x in ids if x in da]
    if wieder:
        return web.json_response({"fehler": "Inzwischen wieder in HA vorhanden (bitte neu analysieren): " + ", ".join(wieder[:5])}, status=409)
    pkd = await asyncio.to_thread(_aktuelle_pkd)
    info = await asyncio.to_thread(_cache_info)
    p = loeschen.plan_statistik(ids, {x: zeilen[x].get("rows") for x in ids}, pkd, (info or {}).get("analyse_zeit"), grenze_b,
                                {x: zeilen[x].get("kurz_rows") for x in ids})
    p["sperre_meta"] = sorted(sperre)
    if not await _starte_lauf(p, "manuell (Statistik ohne Entität)"):
        return web.json_response({"fehler": "Es läuft bereits ein Job"}, status=409)
    return web.json_response({"gestartet": True, "job": Z.job, "anzahl": len(ids)}, status=202)



# Wiederherstellung und Datenumzug (wiederherstellung.py, backupquelle.py). Das Lesen eines Backups läuft neben Analysen und
# Löschläufen; nur die Übernahme selbst ist ein Job.

AUSZUG_MAX_S = 2 * 3600         # So lange bleibt die herausgezogene Datenbank nach der letzten Benutzung liegen
AEHNLICH_MAX = 20               # Bei mehr Entitäten auf einmal keine Namensvorschläge, der Vergleich dauerte zu lange


def _auszug_loeschen():
    ordner = os.path.dirname(AUSZUG)        # samt halb geschriebener Datei nach einem Absturz
    if os.path.exists(ordner):
        shutil.rmtree(ordner)
        _LOG.info("Wiederherstellung: gelesene Datenbank gelöscht")
    Z.auszug = {"status": "leer"}


def _uebernahme_laeuft():
    return (Z.job or {}).get("art") == "wiederherstellung"


def _auszug_verfallen():
    if Z.auszug["status"] == "bereit" and time.time() - Z.auszug["zeit"] > AUSZUG_MAX_S and not _uebernahme_laeuft():
        _auszug_loeschen()


def _auszug_pfad(auszug):
    """Die Kopie im Datenordner oder, wenn für sie der Platz fehlt, die Datei des Users an ihrem Ort."""
    return os.path.join(auszug["backup"]["ordner"], auszug["backup"]["datei"]) if auszug.get("direkt") else AUSZUG


def _wh_arten():
    """{Statistik: mean_type}, soweit bekannt: aus der laufenden Datenbank, für Sensoren ohne Statistik nach ihrer state_class."""
    klassen = {"measurement": wh.ARITHMETISCH, "measurement_angle": wh.WINKELIG}
    in_ha = loeschen.stand_in_ha(os.environ.get("SUPERVISOR_TOKEN"), ENTITY_REGISTRY) or {}
    with contextlib.closing(_wh_oeffne("live")) as con:
        return {**{i: klassen[e["state_class"]] for i, e in in_ha.items() if e.get("state_class") in klassen}, **wh.arten(con)}


def _auszug_lesen(auftrag, backup, schluessel, bisher):
    """Arbeitsthread: holt die Datenbank aus dem Backup oder der Datei und schreibt den Fortschritt in auftrag (= Z.auszug).
    Fehlt für die Kopie einer Datenbankdatei der Platz, prüft er sie nur und die App liest sie danach direkt.

    bisher: Stand des schon gelesenen Backups. Es bleibt, bis das neue geprüft ist (z. B. falscher Schlüssel)."""
    ersetzt = []

    def platz_machen():
        ersetzt.append(True)
        shutil.rmtree(os.path.dirname(AUSZUG), ignore_errors=True)

    def hole_und_pruefe():
        if auftrag["backup"].get("beschaedigt") and not backupquelle.wal_einarbeitbar(backup, AUSZUG):
            raise wh.QuelleBeschaedigt("Die Datenbank ist beschädigt.")
        if auftrag["backup"]["db"] and backupquelle.nur_direkt(backup, AUSZUG):
            auftrag.update(direkt=True, stempel=backupquelle.stempel(backup))
            _LOG.info("Wiederherstellung: zu wenig Platz für eine Kopie, die Datenbankdatei wird direkt gelesen")
        else:
            hole = backupquelle.kopiere_datei if auftrag["backup"]["db"] else functools.partial(backupquelle.ziehe_db, schluessel=schluessel)
            hole(backup, ziel=AUSZUG, melde=lambda n: auftrag.update(gelesen=max(n, auftrag["gelesen"])), abbruch=lambda: auftrag["abbruch"], vor_schreiben=platz_machen)
        with contextlib.closing(wh.oeffne_auszug(_auszug_pfad(auftrag))) as con:
            auftrag["prueft"] = True
            if schaden := db_pruefung.befund(con, ("statistics_meta", "statistics"), lambda: auftrag["abbruch"]):
                _LOG.warning("Wiederherstellung: gelesene Datenbank beschädigt: %s", schaden)
                raise wh.QuelleBeschaedigt("Die Datenbank ist beschädigt.")

    def lies_csv():
        """Die bisher gelesene Datenbank bleibt, bis die Datei fehlerfrei gelesen ist."""
        auftrag["csv"] = csvquelle.lies(backup, AUSZUG, _wh_arten(), lambda n: auftrag.update(gelesen=n), lambda: auftrag["abbruch"], lambda: backupquelle.pruefe_reserve(AUSZUG))
        ersetzt.append(True)
        auftrag["backup"]["datum"] = datetime.datetime.fromtimestamp(auftrag["csv"]["bis"] + 3600, tz=datetime.timezone.utc).isoformat()

    def rette():
        """Aus der Kopie, sonst direkt aus der Datei des Users. Die Kopie ist besser, in ihr sind die Änderungen der -wal-Datei eingearbeitet."""
        kopie = bool(ersetzt) and os.path.exists(AUSZUG)
        quelle = AUSZUG if kopie else backup
        if not isinstance(quelle, str):
            raise wh.QuelleFehler("Dieses Backup ist beschädigt. Bitte nimm ein anderes Backup oder eine andere Datei.")
        auftrag.update(rettet=True, prueft=False, direkt=False, gelesen=0, bytes=os.path.getsize(quelle))
        _LOG.warning("Wiederherstellung: Datenbank beschädigt, die Langzeitdaten werden einzeln herausgelesen")
        os.makedirs(os.path.dirname(AUSZUG), exist_ok=True)
        erg = rettung.rette(quelle, AUSZUG, lambda n: auftrag.update(gelesen=n), lambda: auftrag["abbruch"], lambda: backupquelle.pruefe_reserve(AUSZUG))
        auftrag["rettung"] = {**erg, "ohne_wal": not kopie and auftrag["backup"]["db"] and bool(backupquelle.stempel(quelle)[2])}
        auftrag["backup"]["datum"] = datetime.datetime.fromtimestamp(erg["bis"] + 3600, tz=datetime.timezone.utc).isoformat()
    try:
        try:
            lies_csv() if auftrag["backup"].get("csv") else hole_und_pruefe()
        except (wh.QuelleBeschaedigt, backupquelle.DateiBeschaedigt):
            rette()
        if auftrag.get("direkt"):
            platz_machen()      # die Kopie eines früher gelesenen Backups braucht niemand mehr
        auftrag.update(status="bereit", zeit=time.time())
        _LOG.info("Wiederherstellung: Datenbank bereit (%s)", loeschen.dauer_text(time.time() - auftrag["start"]))
        return
    except (backupquelle.Abgebrochen, db_pruefung.Abgebrochen, rettung.Abgebrochen, csvquelle.Abgebrochen):
        fehler = None
    except (backupquelle.BackupFehler, wh.QuelleFehler, rettung.NichtRettbar, csvquelle.CsvFehler) as e:
        fehler = str(e)
        _LOG.warning("Wiederherstellung: Importquelle nicht lesbar: %s", e)
    except Exception:  # noqa: BLE001 – der Stand bliebe sonst dauerhaft auf „liest“
        fehler = "Die Importquelle ließ sich nicht lesen (Einzelheiten im Protokoll der App)."
        _LOG.exception("Wiederherstellung: Importquelle nicht lesbar")
    if bisher and not ersetzt:
        Z.auszug = {**bisher, "meldung": fehler, "fertig": False}
        return
    _auszug_loeschen()
    if fehler:
        Z.auszug = {"status": "fehler", "fehler": fehler}


def _wh_oeffne(art):
    """Quelle öffnen: „live“ = laufende Datenbank, „backup“ = aus Backup oder Datei geholte."""
    if art == "live":
        return analyse.oeffne_ha_db(optionen().get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db"))
    if Z.auszug["status"] != "bereit":
        raise wh.QuelleFehler("Die gelesene Datenbank ist nicht mehr da. Bitte lies die Importquelle noch einmal.")
    Z.auszug["zeit"] = time.time()
    pfad = _auszug_pfad(Z.auszug)
    if Z.auszug.get("direkt"):
        try:
            jetzt = backupquelle.stempel(pfad)
        except OSError as e:
            raise wh.QuelleFehler("Die Datenbankdatei ist nicht erreichbar. Bitte prüfe, ob der Netzwerkspeicher verbunden ist.") from e
        if jetzt != Z.auszug["stempel"]:
            Z.auszug = {"status": "leer"}
            raise wh.QuelleFehler("Die Datenbankdatei hat sich seit dem Lesen geändert. Bitte lies die Importquelle noch einmal.")
    return wh.oeffne_auszug(pfad)


@contextlib.contextmanager
def _wh_quelle(art):
    """Wie _wh_oeffne, schließt danach. Beim direkten Lesen kann mittendrin die Verbindung zum Netzwerkspeicher abreißen."""
    with contextlib.closing(_wh_oeffne(art)) as con:
        try:
            yield con
        except sqlite3.OperationalError as e:
            if art != "backup" or not Z.auszug.get("direkt"):
                raise
            _LOG.warning("Wiederherstellung: Datenbankdatei nicht lesbar: %s", e)
            raise wh.QuelleFehler("Die Datenbankdatei ließ sich nicht lesen. Bitte prüfe, ob der Netzwerkspeicher verbunden ist, und versuche es noch einmal.") from e


async def wh_stand(_request):
    """Stand für das Pop-up: gelesenes Backup, bisherige Übernahmen."""
    stand = await asyncio.to_thread(wh.lade, WIEDERHERSTELLUNG)
    return web.json_response({"auszug": {k: v for k, v in Z.auszug.items() if k != "abbruch"},
                              "laeufe": wh.laeufe(stand, Z.uebernahme.lauf["start"] if _uebernahme_laeuft() and isinstance(Z.uebernahme, wh.Uebernahme) else None)})


async def wh_backups(_request):
    """Speicherorte mit Backups samt Datenbank; vorausgewählt ist der zuletzt benutzte, sonst der mit dem neuesten Backup."""
    token = os.environ.get("SUPERVISOR_TOKEN")

    def vom_supervisor():
        backupquelle.lies_neu_ein(token)
        return backupquelle.finde_ha(token)
    ha, frei = await asyncio.gather(asyncio.to_thread(vom_supervisor), asyncio.to_thread(backupquelle.finde, db=_db_pfad()))
    ordner = {**(ha or {}), **frei}
    stand = await asyncio.to_thread(wh.lade, WIEDERHERSTELLUNG)
    gemerkt = stand["ordner"]
    wahl = gemerkt if gemerkt in ordner else max(ordner, key=lambda o: ("grund" not in ordner[o][0], "csv" not in ordner[o][0], ordner[o][0]["datum"]), default=None)
    return web.json_response({"ordner": [{"pfad": o, "backups": b} for o, b in ordner.items()], "gewaehlt": wahl, "datei": stand.get("datei") if wahl == gemerkt else None, "supervisor": ha is not None,
                              "gemerkt_fehlt": gemerkt if gemerkt and gemerkt not in ordner else None,
                              "platz": await asyncio.to_thread(backupquelle.freier_platz, AUSZUG)})


async def wh_lesen(request):
    """Body {ordner, datei, schluessel}. Ist genau dieses Backup schon gelesen, geht es ohne Schlüssel und ohne neues Lesen weiter. Der Schlüssel geht nur an den Arbeitsthread, er wird nicht gespeichert und nicht protokolliert."""
    body = await request.json()
    if Z.auszug["status"] == "liest" or _uebernahme_laeuft():
        return web.json_response({"fehler": "Es wird gerade ein Backup gelesen oder übernommen."}, status=409)
    ort, datei, token = str(body.get("ordner") or ""), body.get("datei"), os.environ.get("SUPERVISOR_TOKEN")
    if Z.auszug["status"] == "bereit" and (Z.auszug["backup"]["ordner"], Z.auszug["backup"]["datei"]) == (ort, datei):
        Z.auszug.update(zeit=time.time(), fertig=False, meldung=None)
        return web.json_response({"bereit": True})
    # Nur Backups aus der eigenen Suche, nie ein frei genannter Pfad
    vom_ha = ort.startswith(backupquelle.HA)
    gefunden = await (asyncio.to_thread(backupquelle.finde_ha, token) if vom_ha else asyncio.to_thread(backupquelle.finde, db=_db_pfad()))
    b = next((x for x in (gefunden or {}).get(ort, []) if x["datei"] == datei), None)
    if b is None:
        return web.json_response({"fehler": "Dieses Backup ist nicht mehr da. Bitte neu auswählen."}, status=404)
    ort, datei = next(o for o in gefunden if o == ort), b["datei"]      # ab hier nur die Werte der eigenen Suche
    if b.get("grund"):
        return web.json_response({"fehler": f"Diese Datei lässt sich nicht verwenden: {b['grund']}."}, status=409)
    schluessel = (body.get("schluessel") or "").strip() or None
    if b["geschuetzt"] and not schluessel:
        return web.json_response({"fehler": "Dieses Backup ist verschlüsselt. Bitte den Schlüssel eingeben."}, status=400)
    if Z.auszug["status"] == "liest":        # zweite Anfrage während der Suche
        return web.json_response({"fehler": "Es wird gerade ein Backup gelesen oder übernommen."}, status=409)
    bisher = Z.auszug if Z.auszug["status"] == "bereit" else None
    auftrag = Z.auszug = {"status": "liest", "backup": {"name": b["name"], "datum": b["datum"], "ordner": ort, "datei": datei, "db": bool(b.get("db")), "beschaedigt": bool(b.get("beschaedigt")), "csv": bool(b.get("csv"))}, "start": time.time(), "gelesen": 0,
                          "bytes": b["bytes"], "abbruch": False}
    stand = await asyncio.to_thread(wh.lade, WIEDERHERSTELLUNG)
    await asyncio.to_thread(bericht.schreibe_json, WIEDERHERSTELLUNG, {**stand, "ordner": ort, "datei": datei})
    quelle = backupquelle.AusHa(datei, ort.removeprefix(backupquelle.HA), b["bytes"], token) if vom_ha else os.path.join(ort, datei)
    Z.auszug_task = asyncio.create_task(asyncio.to_thread(_auszug_lesen, auftrag, quelle, schluessel if b["geschuetzt"] else None, bisher))
    return web.json_response({"gestartet": True}, status=202)


async def wh_abbrechen(_request):
    if Z.auszug["status"] == "liest":
        Z.auszug["abbruch"] = True
    if _uebernahme_laeuft():
        Z.uebernahme.abbruch = True
    return web.json_response({"ok": True})


async def wh_fertig(_request):
    """Knopf „Fertig“: kein Hinweis mehr im Kopf. Die Datenbank bleibt für ein erneutes Öffnen liegen, bis sie verfällt."""
    if Z.auszug["status"] == "bereit":
        Z.auszug["fertig"] = True
    return web.json_response({"ok": True})


def _wh_entitaeten():
    """{Entität: Eintrag aus dem Probelauf} und {Entität: Geräteklasse}"""
    pl = Z.probelauf(None, False)
    if pl is None:
        raise wh.QuelleFehler("Noch keine Analyse vorhanden.")
    ents = {e["entity_id"]: e for e in pl["entitaeten"]}
    return ents, {eid: e.get("device_class") or "" for eid, e in ents.items()}


def _wh_in_ha():
    in_ha = loeschen.stand_in_ha(os.environ.get("SUPERVISOR_TOKEN"), ENTITY_REGISTRY)
    if in_ha is None:
        raise wh.QuelleFehler("Home Assistant antwortet nicht. Ob es die Entitäten gibt, lässt sich gerade nicht prüfen.")
    return in_ha


def _wh_winkel():
    """Fragt erst bei Bedarf und je Anfrage nur einmal, ob die Integration Winkel übernehmen kann."""
    return functools.cache(lambda: wh.AKTION_WINKEL in loeschen.integration_dienste(os.environ.get("SUPERVISOR_TOKEN")))


async def wh_ziele(request):
    """Body {ids}: welche der angehakten Entitäten von vornherein ausscheiden, mit Grund; fehlen = gibt es in HA nicht."""
    ids = (await request.json()).get("ids")
    if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
        return web.json_response({"fehler": "Bitte mindestens eine Entität auswählen."}, status=400)

    def pruefe():
        in_ha = _wh_in_ha()
        with contextlib.closing(_wh_oeffne("live")) as con:
            return {"sperren": wh.ziele(con, ids, in_ha, aufzeichnung.lade(AUFZEICHNUNG), _wh_winkel()), "fehlen": [i for i in ids if i not in in_ha]}
    try:
        return web.json_response(await asyncio.to_thread(pruefe))
    except wh.QuelleFehler as e:
        return web.json_response({"fehler": str(e)}, status=409)


async def wh_weitere(request):
    """Statistiken der gelesenen Importquelle, zu denen es in HA keine Entität gibt."""
    def suche():
        in_ha = _wh_in_ha()
        with _wh_quelle("backup") as q:
            return {"weitere": wh.nur_in_quelle(q, in_ha)}
    try:
        return web.json_response(await asyncio.to_thread(suche))
    except wh.QuelleFehler as e:
        return web.json_response({"fehler": str(e)}, status=409)


async def wh_suche(request):
    """Vorschläge für „Daten von“: ?art=live|backup&ziel=<Entität>&q=<Text>. Nur was zum Ziel passt."""
    art, ziel, text = (request.query.get(k, "") for k in ("art", "ziel", "q"))

    def suche():
        klassen = _wh_entitaeten()[1]
        with _wh_quelle(art) as q, contextlib.closing(_wh_oeffne("live")) as z:
            ha = None if wh.hat_statistik(z, ziel) else _wh_in_ha().get(ziel)
            return wh.quellen(q, z, ziel, text, klassen, art == "backup", ha)
    try:
        return web.json_response(await asyncio.to_thread(suche))
    except wh.QuelleFehler as e:
        return web.json_response({"fehler": str(e)}, status=409)


def _wh_vergleiche(art, paare):
    """Paare {ziel, quelle, von?, bis?, ersetzen?} gegen die laufende Datenbank, HA und die geltenden Regeln prüfen."""
    ents, klassen = _wh_entitaeten()
    in_ha, ausgeschlossen = _wh_in_ha(), aufzeichnung.lade(AUFZEICHNUNG)
    out, winkel = [], _wh_winkel()
    with _wh_quelle(art) as q, contextlib.closing(_wh_oeffne("live")) as z:
        for p in paare:
            lz = ((ents.get(p["ziel"]) or {}).get("werte") or {}).get("langzeit") or {}
            tage = None if lz.get("wert") in (None, "unbegrenzt") else 0 if lz["wert"] == "keine" else rg.in_tagen(lz["wert"])
            grenze = None if tage is None else loeschen.mitternacht(tage)
            erg = wh.vergleiche(q, z, p, in_ha.get(p["ziel"]), grenze, klassen, time.time(), p["ziel"] not in ausgeschlossen, winkel)
            if art == "backup" and erg["q"] is None and len(paare) <= AEHNLICH_MAX:
                erg["aehnlich"] = wh.aehnliche(q, z, p["ziel"], in_ha.get(p["ziel"]))
            out.append({**erg, "regel": None if tage is None else {"id": lz.get("regel"), "wert": rg.anzeige(lz["wert"])}})
    return out


def _wh_paare(body):
    """Paare aus dem Body, geprüft: je Ziel ein Eintrag, beim Umzug in der laufenden Datenbank nie auf sich selbst."""
    paare = body.get("paare")
    if body.get("art") not in ("live", "backup") or not isinstance(paare, list) or not paare:
        raise wh.QuelleFehler("Bitte mindestens eine Entität auswählen.")
    for p in paare:
        if not (isinstance(p, dict) and isinstance(p.get("ziel"), str) and isinstance(p.get("quelle"), str)
                and all(p.get(k) is None or isinstance(p[k], (int, float)) for k in ("von", "bis"))):
            raise wh.QuelleFehler("Unvollständige Angaben zu Importquelle und Ziel.")
        if body["art"] == "live" and p["ziel"] == p["quelle"]:
            raise wh.QuelleFehler(f"Importquelle und Ziel sind dieselbe Entität: {p['ziel']}")
    if len({p["ziel"] for p in paare}) != len(paare):
        raise wh.QuelleFehler("Eine Entität steht mehrfach als Ziel in der Liste.")
    return body["art"], paare


async def wh_vergleich(request):
    try:
        art, paare = _wh_paare(await request.json())
        return web.json_response({"paare": await asyncio.to_thread(_wh_vergleiche, art, paare)})
    except wh.QuelleFehler as e:
        return web.json_response({"fehler": str(e)}, status=409)


async def wh_vorschau(request):
    """Diagrammdaten für genau ein Paar. ausschnitt im Body: [von, bis], wenn das Diagramm hineingezoomt ist."""
    def rechne(art, paare, ausschnitt):
        erg = _wh_vergleiche(art, paare[:1])[0]
        if not erg["rahmen"]:
            return {"paar": erg}
        with _wh_quelle(art) as q, contextlib.closing(_wh_oeffne("live")) as z:
            return {"paar": erg, "chart": wh.vorschau(q, z, erg, ausschnitt)}
    try:
        body = await request.json()
        a = body.get("ausschnitt")
        if a is not None and not (isinstance(a, list) and len(a) == 2 and all(isinstance(t, (int, float)) for t in a)):
            raise wh.QuelleFehler("Ungültiger Ausschnitt.")
        return web.json_response(await asyncio.to_thread(rechne, *_wh_paare(body), a))
    except wh.QuelleFehler as e:
        return web.json_response({"fehler": str(e)}, status=409)


async def _wh_hindernis(token):
    """Warum gerade nichts in die HA-Datenbank geschrieben werden darf, sonst leer."""
    gruende = []
    if Z.job:
        gruende.append(f"Es läuft bereits: {JOBNAMEN.get(Z.job.get('art'), Z.job.get('art'))}.")
    schema = await asyncio.to_thread(_schema_befund)
    if schema["befund"]:
        gruende.append(schema["befund"]["text"])
    if schaden := await asyncio.to_thread(db_pruefung.schaden, DB_PRUEFUNG):
        gruende.append(db_pruefung.sperrtext(schaden))
    bk = await asyncio.to_thread(loeschen.backup_laeuft, token)
    if bk[0]:
        gruende.append(f"Backup läuft ({bk[1]}) – bitte danach erneut versuchen.")
    return " ".join(gruende)


async def _wh_job(lauf):
    async def danach():         # frische Zahlen für die Entitätentabelle
        if not Z.letzter_job.get("schaden"):        # eine gelungene Analyse nähme die Meldung wieder weg
            await starte_job("analyse")

    if not await starte_job("wiederherstellung", lauf.fuehre_aus, {"fortschritt": lauf.fortschritt}, danach):
        return web.json_response({"fehler": "Es läuft bereits ein Job"}, status=409)
    Z.uebernahme = lauf
    return web.json_response({"gestartet": True}, status=202)


def _db_pfad():
    return optionen().get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db")


def _pruefe_db(abbruch):
    """Teilprüfung vor Löschläufen, die jemand in der Oberfläche startet und auf die er wartet."""
    db_pruefung.pruefe(_db_pfad(), DB_PRUEFUNG, False, abbruch)


def _pruefe_db_uebernahme(abbruch: Callable[[], bool]) -> None:
    db_pruefung.pruefe_uebernahme(_db_pfad(), DB_PRUEFUNG, abbruch)


def _vollpruefung_an() -> bool:
    """Auf schwachen Systemen darf der User die von selbst startenden Vollprüfungen abschalten."""
    return bool(optionen().get("vollpruefung", True))


def _pruefe_db_ha(abbruch):
    """Prüfung vor Löschläufen aus HA, bei denen niemand zusieht: Vollprüfung, wenn der User sie nicht abgeschaltet hat."""
    voll = _vollpruefung_an()
    db_pruefung.pruefe(_db_pfad(), DB_PRUEFUNG, voll, abbruch, lauf=voll)


def _pruefung_sync(voll: bool = True) -> dict[str, bool]:
    """Prüfung als eigener Job. Ein Schaden ist ihr Ergebnis, kein Fehler des Jobs; er steht im Merker."""
    vorher, Z.nachtpruefung_offen = db_pruefung.schaden(DB_PRUEFUNG), False
    try:
        db_pruefung.pruefe(_db_pfad(), DB_PRUEFUNG, voll, _PRUEFUNG_STOPP.is_set)
    except db_pruefung.DbSchaden:
        return {"schaden": True}
    except db_pruefung.Abgebrochen:
        _LOG.info("Datenbankprüfung beendet, ein Löschlauf aus HA hat Vorrang und prüft selbst")
        Z.nachtpruefung_offen = True        # falls der Lauf endet, ohne selbst zu prüfen
        return {"abgebrochen": True}
    return {"schaden": False, "aufgehoben": bool(vorher)}


async def wh_start(request):
    """Body {art, paare: [{ziel, quelle, von?, bis?, ersetzen?}], klasse_bestaetigt: [ziel, …]}. Prüft alles noch einmal und startet die Übernahme."""
    body = await request.json()
    token = os.environ.get("SUPERVISOR_TOKEN")
    if hindernis := await _wh_hindernis(token):
        return web.json_response({"fehler": hindernis}, status=409)
    try:
        art, paare = _wh_paare(body)
        geprueft = await asyncio.to_thread(_wh_vergleiche, art, paare)
    except wh.QuelleFehler as e:
        return web.json_response({"fehler": str(e)}, status=409)
    if gesperrt := [p for p in geprueft if p["sperre"]]:
        return web.json_response({"fehler": f"{gesperrt[0]['ziel']}: {gesperrt[0]['sperre']}"}, status=409)
    if offen := [p["ziel"] for p in geprueft if p["klassen"] and p["ziel"] not in (body.get("klasse_bestaetigt") or [])]:
        return web.json_response({"fehler": "Abweichende Geräteklasse, bitte eigens bestätigen: " + ", ".join(offen[:5])}, status=409)
    return await _wh_job(wh.Uebernahme(geprueft, lambda: _wh_oeffne(art), _db_pfad(), WIEDERHERSTELLUNG, SICHERUNGEN_WH, token,
                                       {"art": art, "backup": Z.auszug.get("backup") if art == "backup" else None}, _pruefe_db_uebernahme))


async def wh_rueckgaengig(request):
    """Body {start, ziel}: ersetzte Werte dieser Übernahme zurückschreiben."""
    body = await request.json()
    token = os.environ.get("SUPERVISOR_TOKEN")
    if hindernis := await _wh_hindernis(token):
        return web.json_response({"fehler": hindernis}, status=409)
    eintrag = wh.finde_eintrag(await asyncio.to_thread(wh.lade, WIEDERHERSTELLUNG), body.get("start"), body.get("ziel"))
    if eintrag is None:
        return web.json_response({"fehler": "Zu dieser Übernahme gibt es keine gesicherten Werte mehr."}, status=404)
    return await _wh_job(await asyncio.to_thread(wh.Rueckgaengig, body["start"], eintrag, _db_pfad(), WIEDERHERSTELLUNG, SICHERUNGEN_WH, token, _pruefe_db_uebernahme))


def _loesch_optionen():
    opt = optionen()
    return (bool(opt.get("loeschen_freigegeben")), int(opt.get("loeschen_max_zeilen") or 5_000_000),
            int(opt.get("loeschen_max_zeilen_b") or 2_000_000),     # Eigene Grenze für Stufe B
            int(opt.get("loeschen_max_zeilen_attr") or 2_000_000))  # Eigene Grenze fürs Abtrennen der Attribute


def _pkd_wirksam():
    """purge_keep_days aus der configuration.yaml. Die App-Option purge_keep_days (wirkte nur nach unten)
    entfällt – ein kleinerer Wert ließ Regeln zwischen beiden Werten unausgeführt, ohne dass HA früher löschte; ein gespeicherter
    Wert wird ignoriert."""
    return analyse.lies_purge_keep_days(f"{HA_CONFIG}/configuration.yaml")


def _aktuelle_pkd():
    """purge_keep_days, wie die nächste Analyse ihn nähme – nach der Regel."""
    return _pkd_wirksam()


_PLAN_LAUFEND = {}     # Laufende Plan-Berechnungen je Schlüssel


async def _loesch_plan(request_or_regel, ausnahme=None):
    """Löschplan: Fragen App-Oberfläche, Status der Integration und Start des Laufs gleichzeitig nach demselben Plan
    (gleiche Regel und Ausnahme, gleicher Stand von Analyse, Regeln, Optionen und Job), rechnet nur die erste Anfrage; die übrigen
    warten auf dasselbe Ergebnis und bekommen eine eigene Kopie. Bisher rechneten nach jeder Analyse zwei bis drei Berechnungen
    zu je 10–20 s gleichzeitig und bremsten sich gegenseitig."""
    regel = request_or_regel if isinstance(request_or_regel, (str, type(None))) else (request_or_regel.query.get("regel") or None)
    if ausnahme is None:   # Einmalige Ausnahme über der Obergrenze, vom Nutzer bestätigt
        ausnahme = not isinstance(request_or_regel, (str, type(None))) and request_or_regel.query.get("ausnahme") == "1"
    schl = (regel, bool(ausnahme), Z.mtime(CACHE), Z.mtime(ATTR), Z.mtime(REGELN), Z.mtime(OPTIONEN_PFAD), Z.mtime(DB_PRUEFUNG), (Z.job or {}).get("art"), bool(Z.lauf))
    laufend = _PLAN_LAUFEND.get(schl)
    if laufend is not None:
        laufend["mit"] += 1
        p = await asyncio.shield(laufend["aufgabe"])
        return copy.deepcopy(p)     # eigene Kopie: Aufrufer ergänzen den Plan teils (z. B. analyse_vorher)
    eintrag = {"aufgabe": asyncio.ensure_future(_loesch_plan_rechnen(regel, ausnahme)), "mit": 0}
    _PLAN_LAUFEND[schl] = eintrag
    eintrag["aufgabe"].add_done_callback(lambda _t: _PLAN_LAUFEND.pop(schl, None) if _PLAN_LAUFEND.get(schl) is eintrag else None)
    p = await asyncio.shield(eintrag["aufgabe"])
    # Haben andere mitgewartet, bekommt auch die erste Anfrage eine Kopie – das Original bleibt für deren Kopien unverändert
    return copy.deepcopy(p) if eintrag["mit"] else p


async def _loesch_plan_rechnen(regel, ausnahme):
    uhr = _Stoppuhr("Plan")                                   # Langsame Schritte ins Log
    pl = await asyncio.to_thread(Z.probelauf, None, False)   # ohne passive Regeln, Zeitraum = purge_keep_days
    uhr("Probelauf")
    if not pl:
        return None
    frei, grenze, grenze_b, grenze_attr = _loesch_optionen()
    stufe_b = await asyncio.to_thread(_integration_da)
    uhr("Integration prüfen (HA-API)")
    exakt = stufe_b and await asyncio.to_thread(_integration_exakt)
    try:   # Energie- und Helfer-Quellen: sie werden nie samt statistics_meta gelöscht
        ktx = await asyncio.to_thread(warnungen.kontext, HA_CONFIG)
    except Exception:  # noqa: BLE001 – ohne Kontext: keine Warnungen, aber auch kein Löschen samt Meta über Regeln
        _LOG.exception("Energie- und Helfer-Quellen nicht ermittelt")
        ktx = None
    uhr("Energie- und Helfer-Quellen")
    p = await asyncio.to_thread(loeschen.plan, pl, CACHE, grenze, regel, stufe_b, bool(ausnahme), grenze_b, exakt, grenze_attr,
                                _sperre_meta(ktx))
    uhr("Löschplan")
    p["freigegeben"] = frei
    pkd = await asyncio.to_thread(_aktuelle_pkd)
    p["sperren"] = loeschen.sperren(p, frei, Z.job, os.environ.get("SUPERVISOR_TOKEN"), pkd)
    # Läufe aus HA analysieren bei altem Stand vorher selbst – dafür keine Sperre wegen der Analyse
    p["sperren_auto"] = loeschen.sperren(p, frei, _job_fuer_ha(), os.environ.get("SUPERVISOR_TOKEN"), pkd, analyse_pruefen=False)
    # Recorder-Schema nicht freigegeben → jeder Löschlauf gesperrt (manuell, aus HA, Nachtlauf), Analysen laufen weiter
    p["schema"] = await asyncio.to_thread(_schema_befund)
    if p["schema"]["befund"]:
        p["sperren"].insert(0, p["schema"]["befund"]["text"])
        p["sperren_auto"].insert(0, p["schema"]["befund"]["text"])
    if schaden := await asyncio.to_thread(db_pruefung.schaden, DB_PRUEFUNG):
        p["sperren"].insert(0, db_pruefung.sperrtext(schaden))
        p["sperren_auto"].insert(0, db_pruefung.sperrtext(schaden))
    uhr("Recorder-Schema prüfen")
    # Mit Grenze lokale Mitternacht (exakt) gilt auch eine Analyse vom Vortag als veraltet
    p["analyse_veraltet"] = loeschen.analyse_veraltet(p["analyse_zeit"], p["purge_keep_days"], pkd, loeschen.ANALYSE_FRISCH_S, exakt=p.get("exakt", False))
    # Während eines Backups startet kein neuer Lauf (manuell und aus HA)
    bk = await asyncio.to_thread(loeschen.backup_laeuft, os.environ.get("SUPERVISOR_TOKEN"))
    uhr("Backup prüfen")
    p["backup"] = bk[1] if bk[0] else None
    if bk[0] and not Z.lauf:
        text = f"Backup läuft ({bk[1]}) – der Löschlauf startet erst danach."
        p["sperren"].append(text)
        p["sperren_auto"].append(text)
    regel_daten = rg.lade(REGELN, VORLAGE)
    p["regel_namen"] = {r["id"]: r["name"] for r in regel_daten["regeln"]}
    p["verwaist_ungedeckt"] = loeschen.verwaist_ungedeckt(pl, regel_daten)
    p["nicht_ausgefuehrt"] = _nicht_ausgefuehrt(pl, regel_daten, p["stufe_b"])
    try:   # Risiken dieses Laufs
        if ktx is None:
            raise RuntimeError("Energie- und Helfer-Quellen fehlen")
        p["risiken"] = warnungen.risiken_plan(p, pl, ktx)
    except Exception:  # noqa: BLE001 – Warnungen sind Zusatz, der Plan soll trotzdem kommen
        _LOG.exception("Risiken des Plans nicht ermittelt")
        p["risiken"] = []
    laeufe = await asyncio.to_thread(loeschen.protokolle, LAEUFE, 1, Z.lauf.start if Z.lauf else None)
    uhr("Löschprotokoll")
    # Prognose für den Status der Integration über den Zeitraum der Option prognose_jahre
    # (wie der Statusbericht), nicht über purge_keep_days; der Löschplan selbst bleibt bei purge_keep_days
    try:
        pp = await asyncio.to_thread(Z.probelauf, _prognose_ziel(), False) or pl
    except Exception:  # noqa: BLE001 – Prognose ist Zusatz, der Plan soll trotzdem kommen
        _LOG.exception("Prognose für den Status nicht berechnet")
        pp = pl
    uhr("Prognose (Zeitraum der Option)")
    p["prognose_bytes"] = (pp.get("summe") or {}).get("prognose_bytes")      # für den Status der Integration
    p["prognose_tage"] = (pp.get("stand") or {}).get("ziel_tage")
    p["letzter_lauf"] = {k: laeufe[0].get(k) for k in ("start", "ende", "status", "geloescht", "geplant_zeilen", "nur_regel", "fehler", "backup_warte_s")} if laeufe else None
    return p


async def loesch_plan(request):
    p = await _loesch_plan(request)
    if p is None:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    return web.json_response(p)


async def loesch_start(request):
    body = await request.json()
    p = await _loesch_plan(body.get("regel") or None, bool(body.get("ausnahme")))
    if p is None:
        return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=404)
    if p["sperren"]:
        return web.json_response({"fehler": " ".join(p["sperren"])}, status=409)
    if body.get("kennung") != p["kennung"]:
        return web.json_response({"fehler": "Der Plan hat sich seit der Anzeige geändert (Regeln oder Analyse) – bitte neu laden und erneut prüfen."}, status=409)
    if not await _starte_lauf(p, "manuell"):
        return web.json_response({"fehler": "Es läuft bereits ein Job"}, status=409)
    return web.json_response({"gestartet": True, "job": Z.job}, status=202)


def _sperre_meta(ktx):
    """statistic_ids, die nie samt statistics_meta gelöscht werden – Quellen des Energie-Dashboards und von Helfern.
    Ohne Kontext (Fehler beim Lesen) die Markierung SPERRE_ALLE: dann wird gar nichts samt Meta gelöscht."""
    if ktx is None:
        return {loeschen.SPERRE_ALLE}
    return set(ktx.get("energie") or ()) | set(ktx.get("helfer") or {})


async def _starte_lauf(p, ausgeloest):
    db = optionen().get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db")
    lauf = loeschen.Lauf(p, db, LAEUFE, os.environ.get("SUPERVISOR_TOKEN"), ausgeloest, attr_pfad=ATTR, cache_pfad=CACHE,
                         in_ha=lambda token: loeschen.entitaeten_in_ha(token, ENTITY_REGISTRY),
                         db_pruefung=_pruefe_db_ha if ausgeloest == "automatik" else _pruefe_db)

    async def danach():   # danach Protokoll aufräumen und frische Zahlen für Kacheln und Löschpotenzial
        Z.lauf = None
        await asyncio.to_thread(_protokoll_aufraeumen)
        if Z.letzter_job.get("schaden"):        # eine gelungene Analyse nähme die Meldung wieder weg
            return
        await starte_job("beide", **BEIDE)      # Auch die Attribut-Analyse, sonst bleibt sie bis zur nächsten Nacht stehen

    ok = await starte_job("loeschen", lauf.fuehre_aus, {"fortschritt": lauf.fortschritt, "nur_regel": p["nur_regel"]}, danach)
    if ok:
        Z.lauf = lauf
    return ok


# Automatik: Schnittstelle für die Integration

_AUTO = {"zeit": 0, "schl": None, "p": None, "rechnet": False}
LANGSAM_S = 5
WARNUNG_S = 10      # Erst ab hier WARNING; der Probelauf braucht nach jeder Analyse gut 5 s


def _langsam(dauer, text, *args):
    """Langsame Schritte ab LANGSAM_S als INFO, ab WARNUNG_S als WARNING ins Log."""
    if dauer > LANGSAM_S:
        _LOG.log(logging.WARNING if dauer > WARNUNG_S else logging.INFO, text, *args)


class _Stoppuhr:
    """Misst Schritte; was länger als LANGSAM_S dauert, steht mit Name und Dauer im Log
    (erst über WARNUNG_S als Warnung)."""

    def __init__(self, was):
        self.was, self.t = was, time.time()

    def __call__(self, schritt):
        jetzt = time.time()
        _langsam(jetzt - self.t, "%s: Schritt „%s“ dauerte %.1f s", self.was, schritt, jetzt - self.t)
        self.t = jetzt


async def _auto_plan_rechnen(schl):
    if _AUTO["rechnet"]:
        return
    _AUTO["rechnet"] = True
    t0 = time.time()
    try:
        p = await _loesch_plan(None)
        _AUTO.update(zeit=time.time(), schl=schl, p=p)
    except Exception:  # noqa: BLE001 – der alte Stand bleibt gültig
        _LOG.exception("Status für HA: Plan nicht berechnet")
    finally:
        _AUTO["rechnet"] = False
        dauer = time.time() - t0
        _langsam(dauer, "Status für HA: Plan neu berechnet in %.1f s (die Antworten kamen solange aus dem letzten Stand)", dauer)


async def _auto_plan():
    """Plan für den Status der Integration (fragt alle 30 s, im Lauf alle 5 s).

    Wartet die Abfrage nie auf die Neuberechnung: Ist der Stand älter als 15 s oder haben sich
    Analyse, Regeln, Optionen oder der Job geändert, rechnet ein Hintergrund-Task nach; geantwortet wird sofort mit dem
    letzten Stand. Nur ganz ohne Stand (erste Abfrage nach dem Start) wird gewartet."""
    schl = (Z.mtime(CACHE), Z.mtime(REGELN), Z.mtime(OPTIONEN_PFAD), Z.mtime(DB_PRUEFUNG), (Z.job or {}).get("art"))
    if _AUTO["p"] is None:
        await _auto_plan_rechnen(schl)
    elif _AUTO["schl"] != schl or time.time() - _AUTO["zeit"] > 15:
        asyncio.create_task(_auto_plan_rechnen(schl))
    return _AUTO["p"]


def _info(pfad):
    """Tabelle info eines Caches (Analyse oder Attribut-Analyse) als dict, leer wenn es ihn nicht gibt."""
    if not os.path.exists(pfad):
        return {}
    import sqlite3
    con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
    try:
        return dict(con.execute("SELECT schluessel, wert FROM info"))
    except sqlite3.Error:
        return {}
    finally:
        con.close()


def _job_fuer_ha():
    """Eine Datenbankprüfung hält Läufe aus HA nicht auf (sie weicht ihnen) und zählt für HA deshalb nicht als laufender Job."""
    return None if (Z.job or {}).get("art") == "pruefung" else Z.job


async def auto_status(request):
    _integration_kopf(request)
    uhr = _Stoppuhr("Status für HA")
    p = await _auto_plan()
    uhr("Plan (Zwischenspeicher)")
    info = _info(CACHE)
    db = optionen().get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db")
    db_bytes = await asyncio.to_thread(analyse.db_belegt_bytes, db) if os.path.exists(db) else None
    _BERICHT["db"] = (time.time(), db_bytes)       # Der Statusbericht nimmt diesen Wert, statt selbst zu messen
    await _bericht_zaehler_async()
    laeufe = await asyncio.to_thread(loeschen.protokolle, LAEUFE, 1, Z.lauf.start if Z.lauf else None)
    uhr("Löschprotokoll")
    repack = await asyncio.to_thread(struktur.repack_potenzial, STRUKTUR)
    schaden = await asyncio.to_thread(db_pruefung.schaden, DB_PRUEFUNG)
    zaehler = _bericht_zaehler()
    if schaden:         # der Bericht wird erst mit der nächsten Analyse neu gerechnet
        zaehler = {**(zaehler or {}), "ampel": "rot"}
    st = automatik.status(p, _job_fuer_ha(), Z.letzter_fehler, info, db_bytes, (p or {}).get("prognose_bytes"),
                          optionen(), laeufe, _info(ATTR), (p or {}).get("prognose_tage"), zaehler, repack, schaden)
    st["stand_alter_s"] = round(time.time() - _AUTO["zeit"], 1) if _AUTO["zeit"] else None
    return web.json_response(st)


# Statusbericht

_BERICHT = {"lock": None, "zaehler": None, "geladen": False, "task": None, "nochmal": False, "db": (0, None)}
STANDARD_BERICHT = (7, 5, "zahlen")
PROGNOSE_JAHRE = 1.0      # Prognosezeitraum von Bericht und Sensor, wie die Vorgabe der Oberfläche; nur dieser Aufruf speist die Zähler der Sensoren
DB_BYTES_ALTER_S = 600


def _bericht_lock():
    if _BERICHT["lock"] is None:
        _BERICHT["lock"] = asyncio.Lock()
    return _BERICHT["lock"]


def _zaehler_aus(b):
    if not isinstance(b, dict):
        return None
    return {"tote_muster": (b.get("drift") or {}).get("tote_muster"), "regelcheck_rot": (b.get("regelcheck") or {}).get("rot"),
            "neu_ohne_regel": (b.get("abdeckung") or {}).get("neu_ohne_regel"), "ampel": b.get("ampel")}


def _zaehler_laden():
    b = bericht.lies_json(BERICHT)
    return _zaehler_aus(b) if ((b or {}).get("stand") or {}).get("zeitraum_tage") == STANDARD_BERICHT[0] else None


async def _bericht_zaehler_async():
    """Einmalig nach dem Start den Zwischenspeicher aus bericht.json füllen (Dateizugriff im Thread)."""
    if not _BERICHT["geladen"]:
        _BERICHT["geladen"] = True
        z = await asyncio.to_thread(_zaehler_laden)
        if _BERICHT["zaehler"] is None:
            _BERICHT["zaehler"] = z


def _bericht_zaehler():
    """Zähler für den Status der Integration – billig: nur der Zwischenspeicher im Speicher, nie eine Rechnung."""
    return _BERICHT["zaehler"]


async def _bericht_speichern(b, standard):
    """Gelieferten Bericht als bericht.json ablegen; nur der Standardbericht stellt die Zähler (Zwischenspeicher)."""
    if standard:
        _BERICHT["zaehler"] = _zaehler_aus(b)
    try:
        await asyncio.to_thread(bericht.schreibe_json, BERICHT, b)
    except OSError:
        _LOG.exception("Statusbericht konnte nicht gespeichert werden")


def _vorschlaege_rechnen(pl):
    hist = optimierung.histogramme(CACHE, ATTR)
    ktx = warnungen.kontext(HA_CONFIG)
    liste = optimierung.vorschlaege(pl, rg.lade(REGELN, VORLAGE), hist, ktx, HA_CONFIG, optimierung.lies_ignoriert(DATA), None)
    # nur, was der Bericht braucht (keine Detaildaten der Vorschläge ablegen)
    return [{k: v.get(k) for k in ("titel", "art", "anzahl", "ersparnis_bytes", "ignoriert")} for v in liste]


def _prognose_ziel():
    """Prognosezeitraum von Statusbericht und Prognose-Sensor in Tagen aus der Option prognose_jahre (Vorgabe 1 Jahr wie das Feld
    „Prognosezeitraum“ der Oberfläche, gleiche Umrechnung Jahre × 365). Ungültige Werte: Vorgabe."""
    try:
        jahre = float(optionen().get("prognose_jahre", PROGNOSE_JAHRE))
    except (TypeError, ValueError):
        jahre = PROGNOSE_JAHRE
    if not 0.5 <= jahre <= 20:
        jahre = PROGNOSE_JAHRE
    return round(jahre * 365)


def _basis_stempel(pl):
    return {"analyse_zeit": (pl.get("stand") or {}).get("analyse_zeit"), "ziel_tage": (pl.get("stand") or {}).get("ziel_tage"), "regeln_mtime": Z.mtime(REGELN), "attr_mtime": Z.mtime(ATTR),
            "struktur_mtime": Z.mtime(STRUKTUR), "ignoriert": sorted(optimierung.lies_ignoriert(DATA)),
            "stichtag": probelauf.heute_lokal()}


async def _bericht_vorschlaege(pl, frisch=False):
    """Vorschläge aus bericht_basis.json, wenn der Stempel passt (Analyse, Regeln, Attribute, Struktur, Ignorier-Liste), sonst frisch
    (und neu abgelegt). Ein fehlgeschlagener Baustein (None) wird nie abgelegt und beim nächsten Mal neu versucht."""
    try:
        stempel = await asyncio.to_thread(_basis_stempel, pl)
        if not frisch:
            b = await asyncio.to_thread(bericht.lies_json, BERICHT_BASIS)
            if b and b.get("stempel") == stempel and b.get("vorschlaege") is not None:
                return b["vorschlaege"]
        vs = await asyncio.to_thread(_vorschlaege_rechnen, pl)
        await asyncio.to_thread(bericht.schreibe_json, BERICHT_BASIS, {"stempel": stempel, "vorschlaege": vs})
        return vs
    except Exception:  # noqa: BLE001 – der Bericht darf nie an einem Baustein scheitern
        _LOG.exception("Statusbericht: Vorschläge nicht berechnet")
        return None


def _lts_ohne_anzahl():
    if not os.path.exists(CACHE):
        return None
    import sqlite3
    con = sqlite3.connect(f"file:{CACHE}?mode=ro", uri=True)
    try:
        return con.execute("SELECT COUNT(*) FROM lts_ohne_entitaet").fetchone()[0]
    finally:
        con.close()


def _registry_lesen():
    with open(ENTITY_REGISTRY, encoding="utf-8") as f:
        return json.load(f)


async def _db_bytes_bericht():
    """Zuletzt von auto_status gemessener Wert (nicht älter als 10 min), sonst frisch messen."""
    zeit, wert = _BERICHT["db"]
    if wert is not None and time.time() - zeit < DB_BYTES_ALTER_S:
        return wert
    db = optionen().get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db")
    return await asyncio.to_thread(analyse.db_belegt_bytes, db) if os.path.exists(db) else None


def _vergleich_laden(zeitraum, monate=None):
    """Einmalig alten Stichtag übernehmen, dann den Vergleichsstand für den Zeitraum wählen (Dateizugriff, im Thread).
    Mit monate der letzte Stand vor dem Monatsbeginn (bericht.vergleich_waehlen)."""
    try:
        bericht.migriere_stichtag(BERICHT_STICHTAG, BERICHT_STAENDE)
    except Exception:  # noqa: BLE001 – eine kaputte Altdatei darf den Vergleich nicht verhindern
        _LOG.exception("Statusbericht: alter Stichtag nicht übernommen")
    return bericht.vergleich_waehlen(BERICHT_STAENDE, zeitraum, monate=monate)


async def _bericht_eingabe(pl, vorschlaege=None, frisch=False, zeitraum=None, monate=None):
    """Eingabe-Dict für bericht.baue. Jeder Baustein für sich: Fehler → Eintrag None, nie ein Abbruch.
    zeitraum bestimmt den Vergleichsstand, ohne Angabe der des Standardberichts."""
    e = {"probelauf": pl, "zuwachs_pfad": ZUWACHS, "app_version": APP["version"]}
    e["vorschlaege"] = vorschlaege if vorschlaege is not None else await _bericht_vorschlaege(pl, frisch)

    async def baustein(name, fn):
        try:
            e[name] = await fn()
        except Exception:  # noqa: BLE001 – ein fehlender Baustein darf den übrigen Bericht nicht verhindern
            _LOG.exception("Statusbericht: Baustein %s nicht berechnet", name)
            e[name] = None

    async def regelcheck_f():        # immer über den Zwischenspeicher mit Live-Stand – passt so zu den toten Mustern
        _r, _b, daten = await _regelcheck_daten()
        return (daten or {}).get("zusammenfassung")

    async def tote_f():
        bestand_, bz, _z, _da = await _tote_befund()
        return tote.finde(bestand_, bz)

    async def umbenannt_f():        # Dieselbe Erkennung wie Dialog und Regelwerk-Check (None = Registry nicht lesbar)
        return await asyncio.to_thread(_umbenennungen_oder_none)

    async def laeufe_f():
        return await asyncio.to_thread(loeschen.protokolle, LAEUFE, 1000, Z.lauf.start if Z.lauf else None)

    async def registry_f():
        return await asyncio.to_thread(_registry_lesen)

    async def regeln_f():
        return await asyncio.to_thread(rg.lade, REGELN, VORLAGE)

    async def lts_f():
        return await asyncio.to_thread(_lts_ohne_anzahl)

    async def stichtag_f():
        return await asyncio.to_thread(_vergleich_laden, zeitraum or STANDARD_BERICHT[0], monate)

    async def prog_b():
        return (pl.get("summe") or {}).get("prognose_bytes")

    async def vorlauf_f():         # Vorlauf der Löschgrenzen (quittierte zählen nicht für die Ampel)
        return await asyncio.to_thread(_vorlauf_rechnen, pl)

    async def schaden_f():
        return await asyncio.to_thread(db_pruefung.schaden, DB_PRUEFUNG)

    async def prog_t():
        return (pl.get("stand") or {}).get("ziel_tage")

    for name, fn in (("regelcheck", regelcheck_f), ("tote", tote_f), ("umbenannt", umbenannt_f), ("db_bytes", _db_bytes_bericht), ("laeufe", laeufe_f),
                     ("registry", registry_f), ("regeln", regeln_f), ("lts_ohne", lts_f), ("stichtag", stichtag_f),
                     ("prognose_bytes", prog_b), ("prognose_tage", prog_t), ("vorlauf", vorlauf_f), ("db_schaden", schaden_f)):
        await baustein(name, fn)
    return e


async def _standardbericht(pl, vorschlaege=None, e=None):
    """Standardbericht (7 Tage, nur Zahlen) rechnen und als Zähler-Quelle ablegen; ersetzt bericht.json nicht bei Fehlern."""
    if e is None:
        e = await _bericht_eingabe(pl, vorschlaege)
    sp = sprache(await asyncio.to_thread(ha_sprache) or "")       # Texte in der Systemsprache von HA
    b = await asyncio.to_thread(bericht.baue, e, *STANDARD_BERICHT, bericht.schwellen_aus_optionen(optionen()), None, sp)
    await _bericht_speichern(b, True)
    return b


async def _bericht_vorberechnung():
    """Hintergrund: teure Bausteine ablegen, danach Standardbericht für die Zähler. Wird eine Analyse während der Rechnung fertig
    (Flag „nochmal“), rechnet die Schleife erneut. Fehler werden nur geloggt."""
    try:
        while True:
            _BERICHT["nochmal"] = False
            try:
                pl = await asyncio.to_thread(Z.probelauf, _prognose_ziel(), False)
                if pl:
                    vs = await _bericht_vorschlaege(pl, True)
                    async with _bericht_lock():
                        e = await _bericht_eingabe(pl, vs)
                        try:
                            b = await _standardbericht(pl, e=e)
                        except Exception:  # noqa: BLE001 – Tagesstand trotzdem sichern, dann ohne Kennzahlen
                            _LOG.exception("Statusbericht: Standardbericht fehlgeschlagen")
                            b = None
                        # Tagesstand nach jeder erfolgreichen Analyse; die Vergleichsbasis (vor heute) ist schon gewählt.
                        # Erst nach dem Standardbericht, damit dessen Kennzahlen im Stand landen.
                        try:
                            await asyncio.to_thread(bericht.stand_sichern, BERICHT_STAENDE, bericht.stichtag_neu(e, b=b))
                        except Exception:  # noqa: BLE001 – ohne Tagesstand fehlt nur der spätere Vergleich
                            _LOG.exception("Statusbericht: Tagesstand nicht gespeichert")
            except Exception:  # noqa: BLE001 – Vorberechnung ist Zusatz, die Analyse bleibt gültig
                _LOG.exception("Statusbericht: Vorberechnung fehlgeschlagen")
            if not _BERICHT["nochmal"]:
                return
    finally:
        _BERICHT["task"] = None


def _bericht_vorberechnen():
    """Nach einer erfolgreichen Analyse oder Attribut-Analyse starten; läuft schon eine, rechnet sie danach noch einmal."""
    t = _BERICHT["task"]
    if t is not None and not t.done():
        _BERICHT["nochmal"] = True
        return
    _BERICHT["task"] = asyncio.create_task(_bericht_vorberechnung())      # Referenz merken, sonst kann die Task eingesammelt werden


def _bericht_parameter(q):
    """(zeitraum_tage, top_n, details, stichtag_setzen, vergleich_monate, anpassung) aus der Query; ValueError mit Text bei
    ungültigen Werten. stichtag_setzen wird nur noch geprüft und nicht mehr ausgewertet (still ignoriert,
    Kompatibilität; die Integration schickt ihn nicht mehr).
    vergleich_monate (1–24) vergleicht über Kalendermonate.
    zeitraum_tage zusammen mit vergleich_monate ist kein Fehler mehr – die Monate haben Vorrang,
    anpassung["zeitraum_ignoriert"] = angefragter Wert (Hinweis im Bericht, Warnung im Log).
    zeitraum_tage über bericht.TAGE_MAX (Tagesstände − 1) wird gekappt statt abgelehnt,
    anpassung["zeitraum_gekappt"] = angefragter Wert."""
    def zahl(name, vorgabe, lo, hi):
        roh = q.get(name)
        if roh is None or roh == "":
            return vorgabe
        try:
            w = int(roh)
        except ValueError:
            raise ValueError(f"{name} muss eine ganze Zahl sein") from None
        if not lo <= w <= hi:
            raise ValueError(f"{name} muss zwischen {lo} und {hi} liegen")
        return w
    details = q.get("details", "zahlen")
    if details not in ("zahlen", "ids"):
        raise ValueError("details muss zahlen oder ids sein")
    setzen = q.get("stichtag_setzen", "0")
    if setzen not in ("0", "1"):
        raise ValueError("stichtag_setzen muss 0 oder 1 sein")
    monate = zahl("vergleich_monate", None, 1, bericht.MONATE_MAX)
    anpassung = {}
    tage = zahl("zeitraum_tage", None, 1, 10 ** 6)
    if monate is not None and tage is not None:
        anpassung["zeitraum_ignoriert"] = tage
        _LOG.warning("Statusbericht: zeitraum_tage=%s ignoriert, weil vergleich_monate=%s gesetzt ist (Monate haben Vorrang)",
                     tage, monate)
        tage = None
    elif tage is not None and tage > bericht.TAGE_MAX:
        anpassung["zeitraum_gekappt"] = tage
        _LOG.warning("Statusbericht: zeitraum_tage=%s auf %s begrenzt (so weit reichen die Tagesstände)", tage, bericht.TAGE_MAX)
        tage = bericht.TAGE_MAX
    return (tage if tage is not None else STANDARD_BERICHT[0]), zahl("top_n", 5, 1, 50), details, setzen == "1", monate, anpassung


_SPRACHCODE = re.compile(r"^[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{1,8})*$")


async def _bericht_sprache(q):
    """Sprache des Berichts – Parameter sprache (z. B. de, en, en-GB), sonst die Systemsprache von HA (core.config).
    de* → Deutsch, jede andere Sprache → Englisch. ValueError bei einem Wert, der kein Sprachcode ist."""
    roh = q.get("sprache")
    if roh is None or roh == "":
        return sprache(await asyncio.to_thread(ha_sprache) or "")
    if not _SPRACHCODE.match(roh):
        raise ValueError("sprache muss ein Sprachcode wie de oder en sein")
    return sprache(roh.replace("_", "-"))


_LINK_ADRESSE = re.compile(r"^https?://[^\s/?#]+(?:/[^\s?#]*)?$")


def gui_link(opt=None, pfad=HA_CORE_CONFIG):
    """Adresse des App-Panels in HA für die Links der Statusmail, z. B. https://ha.example.org/95ad5907_rs_db_hygiene.
    HA öffnet Apps unter /<slug>; die App liest ?reiter=…&filter=… dort aus der Adresse des HA-Fensters (siehe index.html).
    Basis: App-Option bericht_link_adresse, sonst die interne URL aus core.config (bewusst nicht die externe: die Mail läuft über
    fremde Mailserver), sonst (interne URL in HA auf „Automatisch“, nichts gespeichert)
    IP des Hosts und Port von HA aus dem Supervisor (APP["host_adresse"], beim Start gelesen).
    None ohne Adresse oder ohne slug (außerhalb von HA) – dann keine Links."""
    slug = APP.get("slug")
    if not isinstance(slug, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", slug):
        return None
    opt = optionen() if opt is None else opt
    basis = opt.get("bericht_link_adresse")
    if not basis:
        try:
            with open(pfad, encoding="utf-8") as f:
                d = json.load(f).get("data") or {}
            basis = d.get("internal_url")
        except (OSError, ValueError, AttributeError):
            basis = None
    if not basis:
        basis = APP.get("host_adresse")
    if not isinstance(basis, str) or not _LINK_ADRESSE.match(basis.strip()):
        return None
    return basis.strip().rstrip("/") + "/" + slug


async def auto_bericht(request):
    """Statusbericht für die wöchentliche Mail der Integration (Schlüsselschutz über nur_ingress)."""
    try:
        zeitraum, top_n, details, _setzen, monate, anpassung = _bericht_parameter(request.query)   # _setzen ohne Wirkung
        sp = await _bericht_sprache(request.query)
    except ValueError as f:
        return web.json_response({"fehler": str(f)}, status=400)
    t = _BERICHT["task"]
    if t is not None and not t.done():       # läuft die Vorberechnung, nicht doppelt rechnen: auf sie warten (vor dem Lock)
        try:
            await asyncio.shield(t)
        except Exception:  # noqa: BLE001 – Fehler der Vorberechnung sind dort geloggt
            pass
    try:
        async with _bericht_lock():        # gleichzeitige Aufrufe rechnen nicht doppelt
            pl = await asyncio.to_thread(Z.probelauf, _prognose_ziel(), False)
            if not pl:
                return web.json_response({"fehler": "Noch keine Analyse vorhanden"}, status=409)
            if monate:                         # Zeitraum vom Monatsbeginn bis heute
                zeitraum = bericht.zeitraum_monate(monate)
            e = await _bericht_eingabe(pl, zeitraum=zeitraum, monate=monate)
            b = await asyncio.to_thread(bericht.baue, e, zeitraum, top_n, details, bericht.schwellen_aus_optionen(optionen()), None, sp,
                                        monate, anpassung)
            # Fertige Mail (Betreff, Text, HTML) – die Automation versendet sie nur noch: in der Sprache sp
            link = await asyncio.to_thread(gui_link)        # Links aus der Mail in die App
            b["mail"] = await asyncio.to_thread(bericht_mail.mail, b, sp, link)
            await _bericht_speichern(b, not monate and (zeitraum, top_n, details) == STANDARD_BERICHT)
    except Exception as f:  # noqa: BLE001 – klare Antwort statt 500 ohne Text
        _LOG.exception("Statusbericht fehlgeschlagen")
        return web.json_response({"fehler": f"Statusbericht fehlgeschlagen: {f}"}, status=500)
    # Die Listen der Sprung-Links (Entity-IDs) bleiben in der App, auch bei details=zahlen nicht in der Antwort
    return web.json_response({k: v for k, v in b.items() if k != "sprung"})


async def sprung(request):
    """Daten zu einer Sprung-ID aus einem Link der Statusmail, immer aus dem zuletzt gespeicherten Bericht
    (keine Archivierung älterer Berichte). stand = Erstellungsdatum dieses Berichts (JJJJ-MM-TT); die
    Oberfläche vergleicht es mit dem Datum im Link. seit = Datum des Vergleichsstands (für neu_ohne_regel). Für Listen
    (schreibrate_sprung) legt der Server die IDs wie POST /api/idliste ab und gibt den Schlüssel für den Filter f_liste zurück."""
    sid = bericht_mail.sprung_name(request.query.get("id") or "")   # Kurzcode oder alter Name
    b = await asyncio.to_thread(bericht.lies_json, BERICHT)
    if not isinstance(b, dict):
        return web.json_response({"id": sid, "stand": None, "fehler": "Noch kein Statusbericht vorhanden"})
    st = b.get("stand") or {}

    def datum(z):
        try:
            return datetime.date.fromtimestamp(z).isoformat() if isinstance(z, (int, float)) and not isinstance(z, bool) else None
        except (OverflowError, OSError, ValueError):
            return None
    out = {"id": sid, "stand": datum(st.get("erstellt")), "seit": datum(st.get("vergleich_zeit"))}
    liste = (b.get("sprung") or {}).get(sid)
    if isinstance(liste, list):
        ids = frozenset(str(i) for i in liste)
        schl = hashlib.md5("\n".join(sorted(ids)).encode()).hexdigest()[:12]
        _IDLISTEN.pop(schl, None)
        _IDLISTEN[schl] = ids
        while len(_IDLISTEN) > 20:
            del _IDLISTEN[next(iter(_IDLISTEN))]
        out.update(schluessel=schl, anzahl=len(ids))
    return web.json_response(out)


async def auto_loeschlauf(request):
    _integration_kopf(request)
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 – Aufruf ohne Body
        body = {}
    if not optionen().get("automatik_freigegeben"):
        return web.json_response({"gestartet": False, "sperren": [automatik.AUTOMATIK_AUS]}, status=409)
    Z.ha_laeufe += 1
    angenommen = False
    try:
        antwort = await _auto_lauf_annehmen(body.get("regel") or None)
        angenommen = antwort.status == 202
    finally:
        if not angenommen:
            Z.ha_laeufe -= 1
    return antwort


async def _auto_lauf_annehmen(regel):
    await _pruefung_weicht()
    p = await _loesch_plan(regel, False)
    if p is None:
        return web.json_response({"gestartet": False, "sperren": ["Noch keine Analyse vorhanden."]}, status=409)
    if p["sperren_auto"]:
        return web.json_response({"gestartet": False, "sperren": p["sperren_auto"]}, status=409)
    # Jeder Lauf aus HA analysiert unmittelbar vorher neu und löscht dann nach dem frischen Plan – nicht nur bei altem
    # Stand (älter als 6 h, purge_keep_days geändert, Analyse vom Vortag). Die Sperren oben prüfen nur, ob ein Lauf
    # überhaupt in Frage kommt; maßgeblich sind die Sperren des frischen Plans in _auto_lauf_nach_analyse.
    grund = p["analyse_veraltet"] or "Analyse unmittelbar vor jedem Lauf aus HA"
    if not await starte_job("analyse", danach=lambda: _auto_lauf_nach_analyse(regel, grund)):
        return web.json_response({"gestartet": False, "sperren": ["Es läuft bereits ein Job."]}, status=409)
    _AUTO["zeit"] = 0
    _LOG.info("Lauf aus HA: zuerst Analyse (%s)", grund)
    return web.json_response({"gestartet": True, "analyse_vorher": True, "grund": grund, "plan": None, "risiken": []}, status=202)


async def _auto_lauf_nach_analyse(regel, grund):
    try:
        await _auto_lauf_starten(regel, grund)
    finally:
        Z.ha_laeufe -= 1


async def _auto_lauf_starten(regel, grund):
    """Nach der vorgeschalteten Analyse den Lauf mit frischem Plan starten. Darf er nicht starten, steht das im
    Löschprotokoll (Status „nicht gestartet“) – die Integration meldet dann trotzdem rs_db_hygiene_lauf_beendet."""
    _AUTO["zeit"] = 0
    p, gruende = None, []
    if not (Z.letzter_job or {}).get("ok"):
        gruende = [f"Die vorgeschaltete Analyse ist fehlgeschlagen ({Z.letzter_fehler or 'ohne Meldung'})."]
    else:
        p = await _loesch_plan(regel, False)
        if p is None:
            gruende = ["Noch keine Analyse vorhanden."]
        elif p["sperren_auto"] or p["analyse_veraltet"]:
            gruende = p["sperren_auto"] or [p["analyse_veraltet"]]
    if not gruende:
        p["analyse_vorher"] = True
        if await _starte_lauf(p, "automatik"):
            return
        gruende = ["Es läuft bereits ein Job."]
    _LOG.warning("Lauf aus HA nach der Analyse (%s) nicht gestartet: %s", grund, " ".join(gruende))
    await asyncio.to_thread(loeschen.protokoll_nicht_gestartet, LAEUFE, "automatik", gruende, p)
    _AUTO["zeit"] = 0
    if not Z.letzter_job["ok"]:         # ein Schaden kann der Grund sein, und der Lauf hat ihn noch nicht geprüft
        await _starte_pruefung(_vollpruefung_an())


async def auto_analyse(_request):
    ok = await starte_job("analyse")
    _AUTO["zeit"] = 0
    return web.json_response({"gestartet": ok, "sperren": [] if ok else ["Es läuft bereits ein Job."]}, status=202 if ok else 409)


async def auto_attribut_analyse(_request):
    """Attribut-Analyse aus HA heraus (Knopf, Dienst, Automation) – lesend, ohne Automatik-Schalter."""
    ok = await starte_job("attribute")
    _AUTO["zeit"] = 0
    return web.json_response({"gestartet": ok, "sperren": [] if ok else ["Es läuft bereits ein Job."]}, status=202 if ok else 409)


async def auto_abbrechen(_request):
    if not Z.lauf:
        return web.json_response({"abbruch": False, "sperren": ["Kein Löschlauf aktiv."]}, status=409)
    Z.lauf.abbruch = True
    return web.json_response({"abbruch": True})


async def loesch_abbrechen(_request):
    if not Z.lauf:
        return web.json_response({"fehler": "Kein Löschlauf aktiv"}, status=409)
    Z.lauf.abbruch = True
    return web.json_response({"abbruch": True})


async def loesch_protokoll(_request):
    laufend = Z.lauf.start if Z.lauf else None
    return web.json_response(await asyncio.to_thread(loeschen.protokolle, LAEUFE, 100000, laufend))


async def loesch_summe(_request):
    return web.json_response(await asyncio.to_thread(loeschen.summe_liste, LAEUFE_SUMME))


def _protokoll_aufraeumen():
    """Monatssumme nachtragen und Läufe älter als protokoll_tage löschen."""
    try:
        tage = int(optionen().get("protokoll_tage", 365) or 0)
        weg = loeschen.aufraeumen(LAEUFE, LAEUFE_SUMME, tage, Z.lauf.start if Z.lauf else None)
        if weg:
            _LOG.info("Löschprotokoll: %d Läufe älter als %d Tage entfernt", weg, tage)
    except Exception:  # noqa: BLE001 – Aufräumen darf die App nicht stören
        _LOG.exception("Löschprotokoll aufräumen fehlgeschlagen")


_INTEGRATION = {"zeit": 0, "da": False, "exakt": False, "version": None, "version_zeit": 0,   # Version meldet die Integration im Kopf ihrer Anfragen
                "schema": None}           # Bereich freigegebener Schemas der Integration (im Kopf)
INTEGRATION_FRISCH_S = 300
_HA_VERSION = {"zeit": 0, "wert": None, "befund": ""}


def _integration_kopf(request):
    """Version und Schema-Bereich aus dem Kopf einer Anfrage der Integration merken."""
    v = request.headers.get("X-DBH-Integration-Version")
    if v:
        _INTEGRATION.update(version=v[:40], version_zeit=time.time(),
                            schema=kompat.bereich_aus_kopf(request.headers.get(kompat.KOPF_SCHEMA)))


def _ha_version():
    """HA-Version vom Supervisor (für die Meldungen zur Schema-Freigabe), 10 Minuten zwischengespeichert; ohne Supervisor None."""
    if time.time() - _HA_VERSION["zeit"] > 600:
        try:
            wert = automatik.supervisor_api("/core/info")["data"]["version"]
        except Exception:  # noqa: BLE001 – Testcontainer ohne Supervisor, HA nicht erreichbar
            wert = None
        _HA_VERSION.update(zeit=time.time(), wert=wert)
    return _HA_VERSION["wert"]


def _schema_befund():
    """{"schema", "quelle", "eigene_freigabe", "integration", "befund"} – befund None heißt: Löschen erlaubt."""
    db = optionen().get("db_pfad", f"{HA_CONFIG}/home-assistant_v2.db")
    k = kompat.lade(HA_CONFIG)
    schema = kompat.schema_der_db(db)
    frisch = time.time() - _INTEGRATION["version_zeit"] < INTEGRATION_FRISCH_S
    integ = _INTEGRATION["schema"] if frisch else None
    befund = kompat.bewerte(schema, k, integ, _ha_version())
    text = befund and befund["text"]
    if text != _HA_VERSION.get("befund"):       # nur bei Änderung ins Log, nicht bei jeder Statusabfrage
        _HA_VERSION["befund"] = text
        if befund:
            _LOG.warning("Löschen gesperrt: %s [%s]", befund["text"], befund["details"])
        else:
            _LOG.info("Recorder-Schema %s freigegeben (%s)", schema, k["quelle"])
    return {"schema": schema, "quelle": k["quelle"], "eigene_freigabe": k["quelle"] == "eigene",
            "app": (k["daten"] or {}).get("app"), "integration": integ, "befund": befund}


def _integration_abfragen():
    if time.time() - _INTEGRATION["zeit"] > 60:
        d = loeschen.integration_dienste(os.environ.get("SUPERVISOR_TOKEN"))
        _INTEGRATION.update(zeit=time.time(), da="purge" in d, exakt="purge_states" in d)


def _integration_da():
    """Ist die Mini-Integration (Dienst rs_db_hygiene.purge) aktiv? 60 s zwischengespeichert."""
    _integration_abfragen()
    return _INTEGRATION["da"]


def _integration_exakt():
    """Bietet die Integration purge_states – Löschen bis zur lokalen Mitternacht?"""
    _integration_abfragen()
    return _INTEGRATION["exakt"]


def _nicht_ausgefuehrt(pl, regel_daten, stufe_b=False):
    """Was ein Lauf nicht löscht: Attribute (Stufe C) – ohne Integration auch Langzeit, 5-Min-Statistik, Events."""
    aktiv = [r for r in regel_daten["regeln"] if r.get("aktiv", True)]
    su = pl["summe"]
    return {"langzeit_regeln": sum(1 for r in aktiv if r.get("langzeit") not in (None, "", "unbegrenzt")),
            "attribute_regeln": sum(1 for r in aktiv if r.get("attribute") not in (None, "", "wie_kurzzeit")),
            "lts_zeilen": su.get("loeschbar_lts", 0), "kurz_zeilen": su.get("loeschbar_kurz", 0),
            "attr_bytes": su.get("loeschbar_attr_bytes"), "events_zeilen": su.get("loeschbar_events", 0), "stufe_b": stufe_b}


# App-Optionen, die es nicht mehr gibt. Ein früher gespeicherter Wert bleibt sonst in der Konfiguration beim Supervisor
# stehen, und der meldet ihn bei jedem API-Aufruf der App als unbekannte Option (bei Läufen alle 5 s wegen /jobs/info).
VERALTETE_OPTIONEN = ("analyse_uhrzeit", "purge_keep_days", "sprache", "bericht_regelcheck_rot", "bericht_abdeckung_gelb_pct")


def veraltete_optionen(optionen):
    """(Namen der gespeicherten veralteten Optionen, Optionen ohne sie) – ohne Fund ([], None)."""
    if not isinstance(optionen, dict):
        return [], None
    alt = [k for k in VERALTETE_OPTIONEN if k in optionen]
    return (alt, {k: v for k, v in optionen.items() if k not in alt}) if alt else ([], None)


def _veraltete_optionen_entfernen(d):
    """Veraltete Optionen einmal beim Start aus der gespeicherten Konfiguration entfernen (POST /addons/self/options
    mit allen übrigen Werten unverändert). Wirkt wie einmal „Speichern“ in der App-Konfiguration; ein Fehler stört den Start nicht."""
    alt, neu = veraltete_optionen(d.get("options"))
    if not alt:
        return
    try:
        automatik.supervisor_api("/addons/self/options", {"options": neu})
        _LOG.info("Veraltete App-Option entfernt: %s", ", ".join(alt))
    except Exception as e:  # noqa: BLE001 – nur Aufräumen
        _LOG.info("Veraltete App-Option %s nicht entfernt (%s) – einmal die App-Konfiguration speichern behebt die Meldung des Supervisors",
                  ", ".join(alt), e)


def _app_info():
    try:
        d = automatik.supervisor_api("/addons/self/info")["data"]
        APP.update(name=d.get("name"), version=d.get("version"), slug=d.get("slug"))   # Slug für die Links der Mail
        _veraltete_optionen_entfernen(d)
    except Exception as e:  # noqa: BLE001 – nur Anzeige
        _LOG.warning("Name und Version der App nicht lesbar: %s", e)
    try:   # Rückfall für die Links der Mail, wenn in HA keine interne URL gespeichert ist
        APP["host_adresse"] = host_adresse(automatik.supervisor_api("/core/info")["data"],
                                           automatik.supervisor_api("/network/info")["data"])
    except Exception as e:  # noqa: BLE001 – ohne Adresse nur keine Links
        _LOG.info("Adresse des Hosts für die Links der Statusmail nicht lesbar: %s", e)


def host_adresse(core, netz):
    """http(s)://<IPv4 des Hosts>:<Port von HA> aus Supervisor /core/info (port, ssl) und /network/info (erste IPv4
    der primären, verbundenen Schnittstelle, z. B. „192.168.1.5/24“). So erreicht man HA im Heimnetz auch bei interner URL
    „Automatisch“. None, wenn etwas fehlt."""
    try:
        port = core.get("port")
        if not isinstance(port, int) or isinstance(port, bool) or not 0 < port < 65536:
            return None
        schnitt = [i for i in netz.get("interfaces") or [] if isinstance(i, dict) and i.get("connected") is not False]
        schnitt.sort(key=lambda i: not i.get("primary"))
        for i in schnitt:
            for a in ((i.get("ipv4") or {}).get("address") or []):
                ip = str(a).split("/")[0]
                if re.fullmatch(r"(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)", ip) and not ip.startswith("127."):
                    return f"{'https' if core.get('ssl') is True else 'http'}://{ip}:{port}"
    except (AttributeError, TypeError):
        pass
    return None


async def beim_start(app):
    await asyncio.to_thread(_protokoll_aufraeumen)
    await asyncio.to_thread(_auszug_loeschen)          # Rest einer Wiederherstellung vor dem Neustart
    await asyncio.to_thread(bytewerte.messwerte_setzen, STRUKTUR)   # Gemessene Zeilengrößen ab dem Start
    try:   # Prüfung bei jedem Start (die GUI zeigt sie als Banner)
        for w in (await asyncio.to_thread(pkd_pruefung))["warnungen"]:
            _LOG.warning("%s %s", w.get("titel", ""), w["text"])
    except Exception:  # noqa: BLE001 – die Prüfung darf den Start nicht verhindern
        _LOG.exception("Prüfung purge_keep_days fehlgeschlagen")
    SCHLUESSEL["wert"] = await asyncio.to_thread(automatik.schluessel, DATA)
    if os.environ.get("SUPERVISOR_TOKEN"):   # nur im Add-on: Name/Version
        await asyncio.to_thread(_app_info)
    if os.environ.get("SUPERVISOR_TOKEN"):   # nur im Add-on: bei HA anmelden (Discovery)
        app["discovery"] = asyncio.create_task(asyncio.to_thread(automatik.melde_discovery, SCHLUESSEL["wert"]))
    app["nachtlauf"] = asyncio.create_task(nachtlauf())


def erstelle_app():
    app = web.Application(middlewares=[nur_ingress], client_max_size=4 * 1024 * 1024)
    app.add_routes([
        web.get("/", index),
        web.get("/i18n.js", i18n_skript),
        web.get("/i18n/en.json", i18n_en),
        web.get("/api/sprache", sprache_lesen),
        web.get("/api/status", status),
        web.post("/api/job/{art}", job_starten),
        web.get("/api/probelauf", probelauf_summe),
        web.get("/api/prognose_verlauf", prognose_verlauf),
        web.get("/api/zuwachs", zuwachs_tage),
        web.get("/api/werte", werte_lesen),
        web.get("/api/events/aufschluesselung", events_aufschluesselung),
        web.get("/api/zuwachs/events", zuwachs_events),
        web.get("/api/struktur", struktur_lesen),
        web.get("/api/struktur/verlauf", struktur_verlauf),
        web.get("/api/entitaeten", entitaeten),
        web.get("/api/klassen", klassen),
        web.get("/api/plattformen", plattformen),
        web.get("/api/geraete", geraete),
        web.get("/api/sprung", sprung),
        web.get("/api/pareto", pareto),
        web.get("/api/verursacher", verursacher_lesen),
        web.get("/api/verursacher/baum", verursacher_baum),
        web.get("/api/prognose/vorhaltung", prognose_vorhaltung),
        web.get("/api/verlauf", verlauf_lesen),
        web.get("/api/export.csv", export_csv),
        web.post("/api/export.csv", export_csv),
        web.get("/api/regeln", regeln_lesen),
        web.put("/api/regeln", regeln_schreiben),
        web.post("/api/regeln/vorschau", regel_vorschau),
        web.post("/api/regeln/pruefen", regel_pruefen),
        web.get("/api/optimierungen", optimierungen),
        web.post("/api/optimierungen/ignorieren", optimierung_ignorieren),
        web.post("/api/vorlauf/quittieren", vorlauf_quittieren),
        web.post("/api/vorlauf/vorschau", vorlauf_vorschau),
        web.post("/api/idliste", idliste_ablegen),
        web.get("/api/regelcheck", regelcheck_lesen),
        web.post("/api/regelcheck/vorschau", regelcheck_vorschau),
        web.post("/api/regelcheck/uebernehmen", regelcheck_uebernehmen),
        web.get("/api/regeln/tote", regeln_tote),
        web.post("/api/regeln/tote/entfernen", regeln_tote_entfernen),
        web.post("/api/regeln/tote/ersetzen", regeln_tote_ersetzen),
        web.post("/api/regeln/entitaeten_entfernen", regeln_entitaeten_entfernen),
        web.post("/api/regeln/passende", regeln_passende),
        web.post("/api/regeln/entitaeten_hinzufuegen", regeln_entitaeten_hinzufuegen),
        web.post("/api/muster/verdichten", muster_verdichten),
        web.get("/api/entitaet_liste", entitaet_liste),
        web.get("/api/regeln/verwalten", regeln_verwalten),
        web.post("/api/regeln/zuruecksetzen", regeln_zuruecksetzen),
        web.post("/api/regeln/wiederherstellen", regeln_wiederherstellen),
        web.get("/api/regeln/export", regeln_export),
        web.post("/api/regeln/import", regeln_import),
        web.get("/api/lts_ohne_entitaet", lts_ohne),
        web.post("/api/lts_ohne_entitaet/loeschen", lts_loeschen),
        web.get("/api/loeschen/plan", loesch_plan),
        web.post("/api/loeschen/start", loesch_start),
        web.post("/api/loeschen/abbrechen", loesch_abbrechen),
        web.get("/api/loeschen/protokoll", loesch_protokoll),
        web.get("/api/loeschen/summe", loesch_summe),
        web.get("/api/wiederherstellung", wh_stand),
        web.get("/api/wiederherstellung/backups", wh_backups),
        web.post("/api/wiederherstellung/lesen", wh_lesen),
        web.post("/api/wiederherstellung/abbrechen", wh_abbrechen),
        web.post("/api/wiederherstellung/fertig", wh_fertig),
        web.post("/api/wiederherstellung/ziele", wh_ziele),
        web.get("/api/wiederherstellung/weitere", wh_weitere),
        web.get("/api/wiederherstellung/suche", wh_suche),
        web.post("/api/wiederherstellung/vergleich", wh_vergleich),
        web.post("/api/wiederherstellung/vorschau", wh_vorschau),
        web.post("/api/wiederherstellung/start", wh_start),
        web.post("/api/wiederherstellung/rueckgaengig", wh_rueckgaengig),
        web.get("/api/auto/status", auto_status),
        web.get("/api/auto/bericht", auto_bericht),
        web.post("/api/auto/loeschlauf", auto_loeschlauf),
        web.post("/api/auto/analyse", auto_analyse),
        web.post("/api/auto/attribut_analyse", auto_attribut_analyse),
        web.post("/api/auto/abbrechen", auto_abbrechen),
    ])
    app.on_startup.append(beim_start)
    return app


if __name__ == "__main__":
    os.makedirs(DATA, exist_ok=True)
    web.run_app(erstelle_app(), host="0.0.0.0", port=int(os.environ.get("DBH_PORT", 8099)), access_log=None)
