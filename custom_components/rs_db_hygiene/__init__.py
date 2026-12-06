"""RS DB Hygiene Manager (bis 0.5.6b29 „RS DB Hygiene“) – Mini-Integration für die App „RS DB Hygiene Manager“.

Ab 0.4.0 (Punkt 62) zusätzlich Brücke zur App: Die App meldet sich per Supervisor-Discovery an (Host, Port, Schlüssel);
die Integration fragt ihren Status ab und stellt Entitäten (Gerät „RS DB Hygiene Manager“), die Dienste
loeschlauf_starten / analyse_starten / attribut_analyse_starten (ab 0.4.1) und das Event rs_db_hygiene_lauf_beendet für Automationen bereit.

Stellt den Dienst rs_db_hygiene.purge bereit. Er löscht in 5-Min-Statistik, Langzeitstatistik und Events (ab 0.5.6b9 mit
tabelle states_attribute zusätzlich: Attribute alter States abtrennen, die States bleiben – Punkt 254),
wofür HA keinen eigenen Dienst je Entität bzw. Event-Typ hat. Ab 0.4.5 (Punkt 121) dazu rs_db_hygiene.purge_states:
States einzelner Entitäten vor einem exakten Zeitpunkt (z. B. lokale Mitternacht) über HAs PurgeEntitiesTask. Die Arbeit läuft als Aufgabe in der Warteschlange
des Recorders – wie HAs eigener Purge –, damit es keine Sperrkonflikte gibt und die Caches des Recorders stimmen.

Schutz: Die Integration arbeitet nur mit SQLite und nur bei Recorder-Schemas, die in kompatibilitaet.json freigegeben sind (Punkt 302).
Sie nutzt interne Schnittstellen des Recorders und muss nach HA-Updates geprüft werden.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import time
from typing import Any

import voluptuous as vol
from sqlalchemy import text

from homeassistant.components.recorder import statistics as rec_statistics
from homeassistant.components.recorder.const import SupportedDialect
from homeassistant.components.recorder.db_schema import SCHEMA_VERSION
from homeassistant.components.recorder.tasks import RecorderTask
from homeassistant.components.recorder.util import get_instance, session_scope

try:   # Punkt 121 (0.4.5): HAs eigene Purge-Aufgabe hinter recorder.purge_entities – nimmt einen exakten Zeitpunkt
    from homeassistant.components.recorder.tasks import PurgeEntitiesTask
except ImportError:   # andere HA-Version: purge_states wird nicht angeboten, die App löscht wie bisher mit ganzen Tagen
    PurgeEntitiesTask = None
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.service import async_register_admin_service

from homeassistant.const import Platform
from homeassistant.loader import async_get_integration

from . import kern, kompatibilitaet
from .const import ALTER_TITEL, DOMAIN, KOPF_SCHEMA, KOPF_VERSION, NAME

_LOGGER = logging.getLogger(__name__)
SERVICE = "purge"
SERVICE_STATES = "purge_states"   # Punkt 121 (0.4.5)
PLATTFORMEN = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]
DIENSTE_BRUECKE = ("loeschlauf_starten", "analyse_starten", "attribut_analyse_starten", "bericht_erstellen")
SCHEMA_START = vol.Schema({vol.Optional("regel"): cv.string})
# Punkt 376 (0.6.2b1): Statusbericht der App als Antwortdaten der Aktion bericht_erstellen
# Punkt 444 (0.7.1b39): vergleich_monate (Vergleich über Kalendermonate) schließt zeitraum_tage aus; ohne beide gilt die
# Vorgabe der App (7 Tage), daher hat zeitraum_tage hier keinen Standardwert mehr.
# Punkt 445 (0.7.1b40): Ausschluss im Dienst statt vol.Exclusive, damit die Meldung übersetzt erscheint (exceptions in translations/);
# neuer Parameter sprache (Sprachcode wie de, en, en-GB) für Bericht und Mail, ohne Angabe die Systemsprache von HA.
# Punkt 453 (0.7.3b1): zeitraum_tage und vergleich_monate zusammen sind kein Fehler mehr – die App nimmt vergleich_monate und
# schreibt einen Hinweis in den Bericht (ein abgelehnter Aufruf kam in der Mail nur als Ersatztext ohne Ursache an).
# Punkt 464 (0.7.3b1): zeitraum_tage ohne Obergrenze im Schema; die App kappt auf die Zahl ihrer Tagesstände (30) und schreibt
# einen Hinweis in den Bericht. Das Formular bietet 1–30 an (services.yaml).
# Punkt 455 (0.7.3b1): stichtag_setzen nicht mehr im Formular; im Schema still angenommen, damit bestehende Automationen
# weiterlaufen (Warnung einmal je HA-Start). Wird in einer späteren Version gestrichen.
SPRACHCODE = r"^[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{1,8})*$"
SCHEMA_BERICHT = vol.Schema({
    vol.Optional("zeitraum_tage"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("vergleich_monate"): vol.All(vol.Coerce(int), vol.Range(min=1, max=24)),
    vol.Optional("sprache"): vol.All(cv.string, vol.Match(SPRACHCODE)),
    vol.Optional("top_n", default=5): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
    vol.Optional("details", default="zahlen"): vol.In(["zahlen", "ids"]),
    vol.Optional("stichtag_setzen"): cv.boolean,
})
ISSUE_SCHEMA = "schema_nicht_freigegeben"   # Punkt 302: Reparaturmeldung in HA
TAG = 86400
WARTEN_S = 900

SCHEMA = vol.Schema({
    vol.Required("tabelle"): vol.In(kern.TABELLEN),
    vol.Required("namen"): vol.All(cv.ensure_list, [cv.string], vol.Length(min=1)),
    vol.Optional("keep_days"): vol.All(vol.Coerce(int), vol.Range(min=1, max=7300)),
    # Punkt 121 (0.4.5): exakter Zeitpunkt (Unix-Zeit, z. B. lokale Mitternacht) statt keep_days; hat Vorrang
    vol.Optional("vor_ts"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Optional("alle", default=False): cv.boolean,
    vol.Optional("mit_meta", default=False): cv.boolean,
    vol.Optional("max_zeilen", default=100_000): vol.All(vol.Coerce(int), vol.Range(min=1, max=1_000_000)),
    vol.Optional("nur_zaehlen", default=False): cv.boolean,
})
# Punkt 121 (0.4.5): States bestimmter Entitäten vor einem exakten Zeitpunkt löschen (wie recorder.purge_entities,
# aber ohne Rundung auf „jetzt minus ganze Tage“). Immer eine explizite, nicht leere Entitätsliste.
SCHEMA_STATES = vol.Schema({
    vol.Required("entity_id"): vol.All(cv.ensure_list, [cv.entity_id], vol.Length(min=1)),
    vol.Required("vor_ts"): vol.All(vol.Coerce(float), vol.Range(min=0)),
})


class _Db:
    """Adapter für kern.loesche auf eine SQLAlchemy-Session."""

    def __init__(self, session):
        self.s = session

    def query(self, sql, params=None):
        return self.s.execute(text(sql), params or {}).all()

    def execute(self, sql, params=None):
        return self.s.execute(text(sql), params or {}).rowcount

    def commit(self):
        self.s.commit()


@dataclass(slots=True)
class PurgeTask(RecorderTask):
    """Läuft im Thread des Recorders; meldet das Ergebnis über ein Future an den Dienst zurück."""

    hass: HomeAssistant
    auftrag: dict[str, Any]
    future: asyncio.Future

    def run(self, instance) -> None:
        a = self.auftrag
        try:
            beginn = time.time()
            grenze = None if a["alle"] else (a["vor_ts"] if a.get("vor_ts") is not None else time.time() - a["keep_days"] * TAG)
            behalten = []
            with session_scope(session=instance.get_session()) as session:
                erg = kern.loesche(_Db(session), a["tabelle"], a["namen"], grenze, a["max_zeilen"], a["nur_zaehlen"], a["alle"])
                if a["mit_meta"] and not a["nur_zaehlen"] and erg["rest"] == 0:
                    # Punkt 399 (0.7.3b7): statistics_meta nur ohne 5-Min-Zeilen entfernen – clear_statistics löscht sie sonst
                    # per ON DELETE CASCADE ungezählt mit; der Eintrag bleibt, bis die Kurzzeit-Regel sie entfernt hat
                    behalten = kern.mit_kurzzeit(_Db(session), a["namen"])
            frei = set(erg.pop("freie_data_ids"))
            if frei:
                # wie HAs eigener Purge: gelöschte event_data aus dem Cache nehmen, sonst zeigen neue Events darauf
                instance.event_data_manager.evict_purged(frei)
            frei_attr = set(erg.pop("freie_attr_ids", ()))
            if frei_attr:
                # Punkt 254: ebenso gelöschte state_attributes (sonst verweisen neue States auf eine gelöschte Zeile)
                instance.state_attributes_manager.evict_purged(frei_attr)
            if a["mit_meta"] and not a["nur_zaehlen"] and erg["rest"] == 0:
                # Langzeit „keine“ für Verwaiste / Statistik ohne Entität: samt statistics_meta (HA-Funktion)
                weg = [n for n in a["namen"] if n not in behalten]
                if weg:
                    rec_statistics.clear_statistics(instance, weg)
                    erg["meta_geloescht"] = True
                if behalten:
                    erg["meta_behalten"] = behalten
            erg["dauer_s"] = round(time.time() - beginn, 2)
            _LOGGER.info("purge %s: %s Zeilen gelöscht, Rest %s (%s s)", a["tabelle"], erg["geloescht"], erg["rest"], erg["dauer_s"])
            self.hass.loop.call_soon_threadsafe(_setze, self.future, erg, None)
        except Exception as e:  # noqa: BLE001 – Fehler an den Dienstaufruf zurückgeben
            _LOGGER.exception("purge %s fehlgeschlagen", a.get("tabelle"))
            self.hass.loop.call_soon_threadsafe(_setze, self.future, None, e)


def _setze(future, ergebnis, fehler):
    if future.done():
        return
    if fehler is not None:
        future.set_exception(fehler)
    else:
        future.set_result(ergebnis)


def _pruefe_recorder(hass):
    instance = get_instance(hass)
    if instance.dialect_name != SupportedDialect.SQLITE:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="nur_sqlite",
                                 translation_placeholders={"dialekt": str(instance.dialect_name)})
    # Punkt 302 (0.6.2b1): freigegebener Bereich aus kompatibilitaet.json statt einer festen Zahl; Code- und DB-Schema müssen drin sein
    k = hass.data.get(DOMAIN, {}).get("kompat") or {}
    if not (kompatibilitaet.freigegeben(k, SCHEMA_VERSION) and kompatibilitaet.freigegeben(k, instance.schema_version)):
        frei = f"{k['von']}–{k['bis']}" if k.get("von") is not None else f"– ({k.get('fehler')})"
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="schema_nicht_freigegeben",
                                 translation_placeholders={"schema": f"{instance.schema_version}/{SCHEMA_VERSION}", "freigegeben": frei})
    return instance


async def _schema_pruefen(hass: HomeAssistant) -> None:
    """Punkt 302: Freigabe laden und beim Start prüfen; ohne Freigabe eine Reparaturmeldung in HA anlegen, sonst entfernen."""
    k = await hass.async_add_executor_job(kompatibilitaet.lade, hass.config.path(kompatibilitaet.EIGENE))
    hass.data.setdefault(DOMAIN, {})["kompat"] = k
    try:
        schema = get_instance(hass).schema_version
    except Exception:  # noqa: BLE001 – Recorder noch nicht bereit: Prüfung beim Dienstaufruf genügt
        return
    if kompatibilitaet.freigegeben(k, SCHEMA_VERSION) and kompatibilitaet.freigegeben(k, schema):
        ir.async_delete_issue(hass, DOMAIN, ISSUE_SCHEMA)
        return
    # Punkt 445 (0.7.1b40): Grund als eigener Übersetzungsschlüssel statt deutschem Text im Platzhalter; Kennung der Meldung bleibt
    platz = {"schema": str(schema), "freigegeben": f"{k['von']}–{k['bis']}" if k.get("von") is not None else "–",
             "fehler": str(k.get("fehler") or "–"), "mindest": "–"}
    if k.get("von") is None:
        schluessel = "schema_datei_ungueltig"
        grund = f"Freigabe-Datei ungültig ({k.get('fehler')})"
    elif max(schema or 0, SCHEMA_VERSION) > k["bis"]:
        schluessel = ISSUE_SCHEMA
        grund = "HA hat den Aufbau der Datenbank geändert, Integration dafür noch nicht freigegeben"
    else:
        schluessel = "schema_ha_zu_alt"
        platz["mindest"] = str(k["ha_version"].get(k["von"]) or "–")
        grund = f"Integration braucht ein neueres Home Assistant (mindestens {platz['mindest']})"
    _LOGGER.warning("RS DB Hygiene: Recorder-Schema %s/%s nicht freigegeben – Löschen pausiert. %s", schema, SCHEMA_VERSION, grund)
    ir.async_create_issue(hass, DOMAIN, ISSUE_SCHEMA, is_fixable=False, severity=ir.IssueSeverity.ERROR,
                          translation_key=schluessel, translation_placeholders=platz)


async def _purge(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    a = dict(call.data)
    if not a["alle"] and "keep_days" not in a and "vor_ts" not in a:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="keep_days_fehlt")
    if a.get("vor_ts") is not None and a["vor_ts"] > time.time():
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="vor_ts_zukunft")
    if a["alle"] and a["tabelle"] == "events":
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="alle_events")
    if a["mit_meta"] and not (a["alle"] and a["tabelle"] == "statistics"):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="mit_meta")
    instance = _pruefe_recorder(hass)
    future = hass.loop.create_future()
    instance.queue_task(PurgeTask(hass, a, future))
    try:
        return await asyncio.wait_for(future, WARTEN_S)
    except TimeoutError as e:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recorder_timeout",
                                 translation_placeholders={"sekunden": str(WARTEN_S)}) from e


async def _purge_states(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Punkt 121 (0.4.5): reiht HAs PurgeEntitiesTask mit exaktem Zeitpunkt ein – dieselbe Arbeit wie recorder.purge_entities
    (States paketweise, nicht mehr benutzte Attribute, old_state_id). Kehrt sofort zurück; HA löscht in der Warteschlange."""
    ids = list(dict.fromkeys(call.data["entity_id"]))
    vor_ts = call.data["vor_ts"]
    if not ids:          # niemals ohne Entitäten (das Schema verlangt mindestens eine; doppelte Sicherung)
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="purge_states_leer")
    if vor_ts > time.time():
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="vor_ts_zukunft")
    instance = _pruefe_recorder(hass)
    ziel = frozenset(ids)
    vor = datetime.fromtimestamp(vor_ts, tz=timezone.utc)
    instance.queue_task(PurgeEntitiesTask(lambda eid: eid in ziel, vor))
    _LOGGER.info("purge_states: %d Entitäten, States vor %s", len(ids), vor.isoformat())
    return {"entitaeten": len(ids), "vor": vor.isoformat()} if call.return_response else None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    await _schema_pruefen(hass)      # Punkt 302
    if entry.title == ALTER_TITEL:
        # Punkt 298 (0.5.6): gespeicherten Titel einmal angleichen; einen vom Nutzer gewählten Titel nicht anfassen
        hass.config_entries.async_update_entry(entry, title=NAME)

    async def handler(call: ServiceCall) -> ServiceResponse:
        return await _purge(hass, call)

    # Löschdienste nur für Administratoren (wie die Recorder-Dienste im Core)
    async_register_admin_service(hass, DOMAIN, SERVICE, handler, schema=SCHEMA, supports_response=SupportsResponse.ONLY)
    if PurgeEntitiesTask is not None:
        async def handler_states(call: ServiceCall) -> ServiceResponse:
            return await _purge_states(hass, call)

        async_register_admin_service(hass, DOMAIN, SERVICE_STATES, handler_states, schema=SCHEMA_STATES, supports_response=SupportsResponse.OPTIONAL)
    else:
        _LOGGER.warning("RS DB Hygiene: PurgeEntitiesTask fehlt in dieser HA-Version – purge_states nicht verfügbar, "
                        "die App löscht States wie bisher mit ganzen Tagen")

    # Brücke zur App (Punkt 62) – erst, wenn die App sich per Discovery gemeldet hat
    if not entry.data.get("host"):
        _LOGGER.warning("RS DB Hygiene: noch keine Verbindungsdaten der App – App auf ≥ 0.4.0 aktualisieren und starten (Discovery)")
        return True
    from .coordinator import DbhCoordinator

    coordinator = DbhCoordinator(hass, entry)
    coordinator.version = str((await async_get_integration(hass, DOMAIN)).version)
    coordinator.kopf[KOPF_VERSION] = coordinator.version     # Punkt 272
    sk = kompatibilitaet.kopf(hass.data[DOMAIN]["kompat"])
    if sk:
        coordinator.kopf[KOPF_SCHEMA] = sk                   # Punkt 302: die App unterscheidet damit „Integration veraltet“
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    async def starten(call: ServiceCall) -> ServiceResponse:
        antwort = await coordinator.befehl("loeschlauf", {"regel": call.data.get("regel")} if call.data.get("regel") else {})
        return antwort if call.return_response else None

    async def analyse(call: ServiceCall) -> None:
        await coordinator.befehl("analyse")

    async def attribut_analyse(call: ServiceCall) -> None:
        await coordinator.befehl("attribut_analyse")

    stichtag_gewarnt = [False]

    async def bericht(call: ServiceCall) -> ServiceResponse:
        if "stichtag_setzen" in call.data and not stichtag_gewarnt[0]:      # Punkt 455: einmal je HA-Start
            stichtag_gewarnt[0] = True
            _LOGGER.warning("RS DB Hygiene: stichtag_setzen hat seit 0.7.0 keine Wirkung und wird in einer späteren Version "
                            "entfernt – bitte aus der Automation löschen (Aktion bericht_erstellen)")
        return await coordinator.bericht(dict(call.data))

    async_register_admin_service(hass, DOMAIN, "loeschlauf_starten", starten, schema=SCHEMA_START, supports_response=SupportsResponse.OPTIONAL)
    async_register_admin_service(hass, DOMAIN, "analyse_starten", analyse)
    async_register_admin_service(hass, DOMAIN, "attribut_analyse_starten", attribut_analyse)
    async_register_admin_service(hass, DOMAIN, "bericht_erstellen", bericht, schema=SCHEMA_BERICHT, supports_response=SupportsResponse.ONLY)
    await hass.config_entries.async_forward_entry_setups(entry, PLATTFORMEN)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = True
    # Ab 0.4.1 (Punkt 64): danach richten, ob die Brücke wirklich eingerichtet war – nicht nach entry.data. Beim Reload
    # durch die Discovery stehen dort schon die neuen Verbindungsdaten, Plattformen und Dienste gab es aber noch nicht.
    if getattr(entry, "runtime_data", None) is not None:
        ok = await hass.config_entries.async_unload_platforms(entry, PLATTFORMEN)
        for s in DIENSTE_BRUECKE:
            hass.services.async_remove(DOMAIN, s)
        if ok:
            entry.runtime_data = None
    hass.services.async_remove(DOMAIN, SERVICE)
    if hass.services.has_service(DOMAIN, SERVICE_STATES):
        hass.services.async_remove(DOMAIN, SERVICE_STATES)
    return ok
