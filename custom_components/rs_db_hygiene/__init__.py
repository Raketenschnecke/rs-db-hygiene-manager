"""RS DB Hygiene Manager – Mini-Integration für die App „RS DB Hygiene Manager“.

Zusätzlich Brücke zur App: Die App meldet sich per Supervisor-Discovery an (Host, Port, Schlüssel);
die Integration fragt ihren Status ab und stellt Entitäten (Gerät „RS DB Hygiene Manager“), die Dienste
loeschlauf_starten / analyse_starten / attribut_analyse_starten und das Event rs_db_hygiene_lauf_beendet für Automationen bereit.

Stellt den Dienst rs_db_hygiene.purge bereit. Er löscht in 5-Min-Statistik, Langzeitstatistik und Events (mit
tabelle states_attribute zusätzlich: Attribute alter States abtrennen, die States bleiben),
wofür HA keinen eigenen Dienst je Entität bzw. Event-Typ hat. Dazu rs_db_hygiene.purge_states:
States einzelner Entitäten vor einem exakten Zeitpunkt (z. B. lokale Mitternacht) über HAs PurgeEntitiesTask. Die Arbeit läuft als Aufgabe in der Warteschlange
des Recorders – wie HAs eigener Purge –, damit es keine Sperrkonflikte gibt und die Caches des Recorders stimmen.

winkel_importieren übernimmt Stundenwerte von Winkeln (Windrichtung) samt Gewichtung. HAs WebSocket-Befehl recorder/import_statistics
nimmt die Gewichtung nicht an, ohne sie wären die Tages- und Monatsmittel falsch.

Schutz: Die Integration arbeitet nur mit SQLite und nur bei Recorder-Schemas, die in kompatibilitaet.json freigegeben sind.
Sie nutzt interne Schnittstellen des Recorders und muss nach HA-Updates geprüft werden.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import partial
import logging
import time
from typing import Any

import voluptuous as vol
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from homeassistant.components.recorder import Recorder, statistics as rec_statistics
from homeassistant.components.recorder.const import SupportedDialect
from homeassistant.components.recorder.db_schema import SCHEMA_VERSION
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.tasks import RecorderTask
from homeassistant.components.recorder.util import get_instance, session_scope

try:   # HAs eigene Purge-Aufgabe hinter recorder.purge_entities – nimmt einen exakten Zeitpunkt
    from homeassistant.components.recorder.tasks import PurgeEntitiesTask
except ImportError:   # Andere HA-Version: purge_states wird nicht angeboten, die App löscht States mit ganzen Tagen
    PurgeEntitiesTask = None
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, valid_entity_id
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType

from homeassistant.const import Platform
from homeassistant.loader import async_get_integration

from . import kern, kompatibilitaet
from .const import ALTER_TITEL, DOMAIN, KOPF_SCHEMA, KOPF_VERSION, NAME
from .coordinator import ISSUE_SCHADEN, DbhCoordinator, DbhDaten

_LOGGER = logging.getLogger(__name__)
SERVICE = "purge"
SERVICE_STATES = "purge_states"
SERVICE_WINKEL = "winkel_importieren"
PLATTFORMEN = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
SCHEMA_START = vol.Schema({vol.Optional("regel"): cv.string})
# Statusbericht der App als Antwortdaten der Aktion bericht_erstellen.
# zeitraum_tage ohne Standardwert: Ohne Angabe gilt die Vorgabe der App (7 Tage).
# zeitraum_tage und vergleich_monate zusammen sind kein Fehler: Die App nimmt vergleich_monate und schreibt
# einen Hinweis in den Bericht – ein abgelehnter Aufruf käme in der Mail nur als Ersatztext ohne Ursache an.
# zeitraum_tage ohne Obergrenze: Die App kappt auf die Zahl ihrer Tagesstände und nennt das im Bericht.
# sprache ohne Angabe: Systemsprache von HA.
# stichtag_setzen hat keine Wirkung, wird aber still angenommen, damit bestehende Automationen weiterlaufen.
SPRACHCODE = r"^[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{1,8})*$"
SCHEMA_BERICHT = vol.Schema({
    vol.Optional("zeitraum_tage"): vol.All(vol.Coerce(int), vol.Range(min=1)),
    vol.Optional("vergleich_monate"): vol.All(vol.Coerce(int), vol.Range(min=1, max=24)),
    vol.Optional("sprache"): vol.All(cv.string, vol.Match(SPRACHCODE)),
    vol.Optional("top_n", default=5): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
    vol.Optional("details", default="zahlen"): vol.In(["zahlen", "ids"]),
    vol.Optional("stichtag_setzen"): cv.boolean,
})
ISSUE_SCHEMA = "schema_nicht_freigegeben"   # Reparaturmeldung in HA
TAG = 86400
WARTEN_S = 900
_stichtag_gewarnt = False

SCHEMA = vol.Schema({
    vol.Required("tabelle"): vol.In(kern.TABELLEN),
    vol.Required("namen"): vol.All(cv.ensure_list, [cv.string], vol.Length(min=1)),
    vol.Optional("keep_days"): vol.All(vol.Coerce(int), vol.Range(min=1, max=7300)),
    # Exakter Zeitpunkt (Unix-Zeit, z. B. lokale Mitternacht) statt keep_days; hat Vorrang
    vol.Optional("vor_ts"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Optional("alle", default=False): cv.boolean,
    vol.Optional("mit_meta", default=False): cv.boolean,
    vol.Optional("max_zeilen", default=100_000): vol.All(vol.Coerce(int), vol.Range(min=1, max=1_000_000)),
    vol.Optional("nur_zaehlen", default=False): cv.boolean,
})
# States bestimmter Entitäten vor einem exakten Zeitpunkt löschen (wie recorder.purge_entities,
# aber ohne Rundung auf „jetzt minus ganze Tage“). Immer eine explizite, nicht leere Entitätsliste.
SCHEMA_STATES = vol.Schema({
    vol.Required("entity_id"): vol.All(cv.ensure_list, [cv.entity_id], vol.Length(min=1)),
    vol.Required("vor_ts"): vol.All(vol.Coerce(float), vol.Range(min=0)),
})
_ZAHL = vol.Any(None, vol.Coerce(float))
SCHEMA_WINKEL = vol.Schema({
    vol.Required("statistic_id"): cv.string,
    vol.Required("name"): vol.Any(None, cv.string),
    vol.Required("unit_class"): vol.Any(None, cv.string),
    vol.Required("unit_of_measurement"): vol.Any(None, cv.string),
    vol.Required("stats"): vol.All([vol.Schema({
        vol.Required("start"): cv.datetime,
        vol.Required("mean"): vol.Coerce(float),
        vol.Optional("min"): _ZAHL,
        vol.Optional("max"): _ZAHL,
        vol.Optional("mean_weight"): _ZAHL,
    })], vol.Length(min=1)),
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
                    # statistics_meta nur ohne 5-Min-Zeilen entfernen – clear_statistics löscht sie sonst
                    # per ON DELETE CASCADE ungezählt mit; der Eintrag bleibt, bis die Kurzzeit-Regel sie entfernt hat
                    behalten = kern.mit_kurzzeit(_Db(session), a["namen"])
            frei = set(erg.pop("freie_data_ids"))
            if frei:
                # wie HAs eigener Purge: gelöschte event_data aus dem Cache nehmen, sonst zeigen neue Events darauf
                instance.event_data_manager.evict_purged(frei)
            frei_attr = set(erg.pop("freie_attr_ids", ()))
            if frei_attr:
                # Ebenso gelöschte state_attributes (sonst verweisen neue States auf eine gelöschte Zeile)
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
            _LOGGER.info("Purge %s: %s Zeilen gelöscht, Rest %s (%s s)", a["tabelle"], erg["geloescht"], erg["rest"], erg["dauer_s"])
            self.hass.loop.call_soon_threadsafe(_setze, self.future, erg, None)
        except Exception as e:  # noqa: BLE001 – Fehler an den Dienstaufruf zurückgeben
            _LOGGER.exception("Purge %s fehlgeschlagen", a["tabelle"])
            self.hass.loop.call_soon_threadsafe(_setze, self.future, None, e)


@dataclass(slots=True)
class GewichtTask(RecorderTask):
    """Trägt die Gewichtung nach: HAs Import setzt sie nur bei neuen Stunden, beim Überschreiben bliebe die alte stehen."""

    hass: HomeAssistant
    statistic_id: str
    gewichte: list[dict[str, float | None]]
    future: asyncio.Future[None]

    def run(self, instance: Recorder) -> None:
        try:
            with session_scope(session=instance.get_session()) as session:
                session.execute(text("UPDATE statistics SET mean_weight = :gewicht WHERE start_ts = :start AND mean_weight IS NOT :gewicht "
                                     "AND metadata_id = (SELECT id FROM statistics_meta WHERE statistic_id = :sid)"),
                                [{**g, "sid": self.statistic_id} for g in self.gewichte])
        except SQLAlchemyError as e:
            _LOGGER.exception("Gewichtung für %s nicht geschrieben", self.statistic_id)
            self.hass.loop.call_soon_threadsafe(_setze, self.future, None, e)
        else:
            self.hass.loop.call_soon_threadsafe(_setze, self.future, None, None)


def _setze(future, ergebnis, fehler):
    if future.done():
        return
    if fehler is not None:
        future.set_exception(fehler)
    else:
        future.set_result(ergebnis)


async def _pruefe_recorder(hass: HomeAssistant):
    # Freigabe bei jedem Aufruf frisch lesen statt aus dem Eintrag: Die App erkennt die Löschdienste an ihrer
    # Registrierung und muss sie auch nutzen können, solange der Eintrag nicht geladen ist (Setup-Wiederholung, Reload)
    k = await hass.async_add_executor_job(kompatibilitaet.lade, hass.config.path(kompatibilitaet.EIGENE))
    instance = get_instance(hass)
    if instance.dialect_name != SupportedDialect.SQLITE:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="nur_sqlite",
                                 translation_placeholders={"dialekt": str(instance.dialect_name)})
    # Freigegebener Bereich aus kompatibilitaet.json statt einer festen Zahl; Code- und DB-Schema müssen drin sein
    if not (kompatibilitaet.freigegeben(k, SCHEMA_VERSION) and kompatibilitaet.freigegeben(k, instance.schema_version)):
        frei = f"{k['von']}–{k['bis']}" if k.get("von") is not None else f"– ({k.get('fehler')})"
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="schema_nicht_freigegeben",
                                 translation_placeholders={"schema": f"{instance.schema_version}/{SCHEMA_VERSION}", "freigegeben": frei})
    return instance


async def _schema_pruefen(hass: HomeAssistant) -> dict[str, Any]:
    """Freigabe laden und beim Start prüfen; ohne Freigabe eine Reparaturmeldung in HA anlegen, sonst entfernen."""
    k = await hass.async_add_executor_job(kompatibilitaet.lade, hass.config.path(kompatibilitaet.EIGENE))
    try:
        schema = get_instance(hass).schema_version
    except Exception:  # noqa: BLE001 – Recorder noch nicht bereit: Prüfung beim Dienstaufruf genügt
        return k
    if kompatibilitaet.freigegeben(k, SCHEMA_VERSION) and kompatibilitaet.freigegeben(k, schema):
        ir.async_delete_issue(hass, DOMAIN, ISSUE_SCHEMA)
        return k
    # Grund als eigener Übersetzungsschlüssel statt deutschem Text im Platzhalter; Kennung der Meldung bleibt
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
    return k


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
    instance = await _pruefe_recorder(hass)
    future = hass.loop.create_future()
    instance.queue_task(PurgeTask(hass, a, future))
    try:
        return await asyncio.wait_for(future, WARTEN_S)
    except TimeoutError as e:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recorder_timeout",
                                 translation_placeholders={"sekunden": str(WARTEN_S)}) from e


async def _purge_states(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Reiht HAs PurgeEntitiesTask mit exaktem Zeitpunkt ein – dieselbe Arbeit wie recorder.purge_entities
    (States paketweise, nicht mehr benutzte Attribute, old_state_id). Kehrt sofort zurück; HA löscht in der Warteschlange."""
    ids = list(dict.fromkeys(call.data["entity_id"]))
    vor_ts = call.data["vor_ts"]
    if not ids:          # niemals ohne Entitäten (das Schema verlangt mindestens eine; doppelte Sicherung)
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="purge_states_leer")
    if vor_ts > time.time():
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="vor_ts_zukunft")
    instance = await _pruefe_recorder(hass)
    ziel = frozenset(ids)
    vor = datetime.fromtimestamp(vor_ts, tz=timezone.utc)
    instance.queue_task(PurgeEntitiesTask(lambda eid: eid in ziel, vor))
    _LOGGER.info("Purge_states: %d Entitäten, States vor %s", len(ids), vor.isoformat())
    return {"entitaeten": len(ids), "vor": vor.isoformat()} if call.return_response else None


async def _winkel_importieren(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Stundenwerte eines Winkels über HAs eigenen Import schreiben, danach die Gewichtung überschriebener Stunden."""
    a = call.data
    sid = a["statistic_id"]
    instance = await _pruefe_recorder(hass)
    vorhanden = await instance.async_add_executor_job(partial(rec_statistics.get_metadata, hass, statistic_ids={sid}))
    if sid in vorhanden and vorhanden[sid][1]["mean_type"] is not StatisticMeanType.CIRCULAR:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="kein_winkel", translation_placeholders={"statistik": sid})
    intern = valid_entity_id(sid)
    importiere = rec_statistics.async_import_statistics if intern else rec_statistics.async_add_external_statistics
    importiere(hass, {"statistic_id": sid, "source": "recorder" if intern else sid.partition(":")[0], "name": a["name"], "has_sum": False,
                      "mean_type": StatisticMeanType.CIRCULAR, "unit_class": a["unit_class"], "unit_of_measurement": a["unit_of_measurement"]},
               [dict(s) for s in a["stats"]])
    future: asyncio.Future[None] = hass.loop.create_future()
    instance.queue_task(GewichtTask(hass, sid, [{"start": s["start"].timestamp(), "gewicht": s.get("mean_weight")} for s in a["stats"]], future))
    try:
        await asyncio.wait_for(future, WARTEN_S)
    except TimeoutError as e:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="recorder_timeout",
                                 translation_placeholders={"sekunden": str(WARTEN_S)}) from e
    return {"stunden": len(a["stats"])} if call.return_response else None


def _eintrag(hass: HomeAssistant) -> ConfigEntry[DbhDaten]:
    """Geladener Eintrag für die Aktionen der App-Brücke; sie brauchen seinen Coordinator."""
    eintraege = hass.config_entries.async_loaded_entries(DOMAIN)
    if not eintraege:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="nicht_geladen")
    return eintraege[0]


def _coordinator(hass: HomeAssistant) -> DbhCoordinator:
    coordinator = _eintrag(hass).runtime_data.coordinator
    if coordinator is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="app_nicht_verbunden")
    return coordinator


async def _starten(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    coordinator = _coordinator(hass)
    antwort = await coordinator.befehl("loeschlauf", {"regel": call.data.get("regel")} if call.data.get("regel") else {})
    return antwort if call.return_response else None


async def _analyse(hass: HomeAssistant, call: ServiceCall) -> None:
    await _coordinator(hass).befehl("analyse")


async def _attribut_analyse(hass: HomeAssistant, call: ServiceCall) -> None:
    await _coordinator(hass).befehl("attribut_analyse")


async def _bericht(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    coordinator = _coordinator(hass)
    global _stichtag_gewarnt
    if "stichtag_setzen" in call.data and not _stichtag_gewarnt:      # Einmal je HA-Start
        _stichtag_gewarnt = True
        _LOGGER.warning("RS DB Hygiene: stichtag_setzen hat seit 0.7.0 keine Wirkung und wird in einer späteren Version "
                        "entfernt – bitte aus der Automation löschen (Aktion bericht_erstellen)")
    return await coordinator.bericht(dict(call.data))


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    # Dienste hier statt im Eintrag registrieren: sie bleiben beim Entladen/Neuladen des Eintrags bestehen
    # und melden dann selbst, dass kein Eintrag geladen ist. Löschdienste nur für Administratoren (wie die Recorder-Dienste im Core)
    async def purge(call: ServiceCall) -> ServiceResponse:
        return await _purge(hass, call)

    async def starten(call: ServiceCall) -> ServiceResponse:
        return await _starten(hass, call)

    async def analyse(call: ServiceCall) -> None:
        await _analyse(hass, call)

    async def attribut_analyse(call: ServiceCall) -> None:
        await _attribut_analyse(hass, call)

    async def bericht(call: ServiceCall) -> ServiceResponse:
        return await _bericht(hass, call)

    async def winkel(call: ServiceCall) -> ServiceResponse:
        return await _winkel_importieren(hass, call)

    async_register_admin_service(hass, DOMAIN, SERVICE, purge, schema=SCHEMA, supports_response=SupportsResponse.ONLY)
    async_register_admin_service(hass, DOMAIN, SERVICE_WINKEL, winkel, schema=SCHEMA_WINKEL, supports_response=SupportsResponse.OPTIONAL)
    if PurgeEntitiesTask is not None:
        async def purge_states(call: ServiceCall) -> ServiceResponse:
            return await _purge_states(hass, call)

        async_register_admin_service(hass, DOMAIN, SERVICE_STATES, purge_states, schema=SCHEMA_STATES, supports_response=SupportsResponse.OPTIONAL)
    else:
        _LOGGER.warning("RS DB Hygiene: PurgeEntitiesTask fehlt in dieser HA-Version – purge_states nicht verfügbar, "
                        "die App löscht States mit ganzen Tagen")
    async_register_admin_service(hass, DOMAIN, "loeschlauf_starten", starten, schema=SCHEMA_START, supports_response=SupportsResponse.OPTIONAL)
    async_register_admin_service(hass, DOMAIN, "analyse_starten", analyse)
    async_register_admin_service(hass, DOMAIN, "attribut_analyse_starten", attribut_analyse)
    async_register_admin_service(hass, DOMAIN, "bericht_erstellen", bericht, schema=SCHEMA_BERICHT, supports_response=SupportsResponse.ONLY)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[DbhDaten]) -> bool:
    kompat = await _schema_pruefen(hass)
    if entry.title == ALTER_TITEL:
        # Gespeicherten Titel einmal angleichen; einen vom Nutzer gewählten Titel nicht anfassen
        hass.config_entries.async_update_entry(entry, title=NAME)

    # Brücke zur App – erst, wenn die App sich per Discovery gemeldet hat. Der Eintrag bleibt ohne sie
    # geladen, damit die Löschdienste für die App-Löschläufe zur Verfügung stehen.
    if not entry.data.get("host"):
        _LOGGER.warning("RS DB Hygiene: noch keine Verbindungsdaten der App – App auf ≥ 0.4.0 aktualisieren und starten (Discovery)")
        entry.runtime_data = DbhDaten(kompat)
        return True

    coordinator = DbhCoordinator(hass, entry)
    coordinator.version = str((await async_get_integration(hass, DOMAIN)).version)
    coordinator.kopf[KOPF_VERSION] = coordinator.version
    sk = kompatibilitaet.kopf(kompat)
    if sk:
        coordinator.kopf[KOPF_SCHEMA] = sk                   # Die App unterscheidet damit „Integration veraltet“
    # Wirft ConfigEntryNotReady, wenn die App nicht antwortet; HA versucht das Setup dann erneut
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = DbhDaten(kompat, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATTFORMEN)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[DbhDaten]) -> bool:
    # Nach dem Coordinator richten, nicht nach entry.data: Beim Reload durch die Discovery stehen dort schon
    # die neuen Verbindungsdaten, Plattformen gab es aber noch nicht. Schlägt das Entladen fehl, bleibt alles stehen.
    if entry.runtime_data.coordinator is None:
        return True
    entladen = await hass.config_entries.async_unload_platforms(entry, PLATTFORMEN)
    if entladen:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_SCHADEN)
    return entladen
