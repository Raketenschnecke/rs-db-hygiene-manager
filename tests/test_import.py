"""Schreibweg der Wiederherstellung: Die App übergibt fehlende Stunden über den WebSocket-Befehl recorder/import_statistics an HA."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

from aiohttp import ClientWebSocketResponse
import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    get_metadata,
    statistics_during_period,
)
from homeassistant.components.recorder.util import session_scope
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parents[1] / "rs_db_hygiene" / "app"))

import wiederherstellung as wh  # noqa: E402

ZIEL = "sensor.neu"
BEGINN = datetime(2026, 3, 1, tzinfo=timezone.utc)


def stunde(n: int) -> datetime:
    return BEGINN + timedelta(hours=n)


async def statistik(hass, **meta) -> None:
    """Langzeitstatistik des Ziels mit einer Stunde (Stunde 2, Mittel 20)."""
    zeile = {"start": stunde(2), "mean": 20.0, "min": 19.0, "max": 21.0}
    async_import_statistics(hass, {"source": "recorder", "statistic_id": ZIEL, "name": None, "has_sum": False, "mean_type": 1,
                                   "unit_class": "temperature", "unit_of_measurement": "°C", **meta}, [zeile])
    await async_wait_recording_done(hass)


async def lies(hass) -> tuple[list, dict]:
    """Stundenwerte und Metadaten des Ziels."""
    instanz = get_instance(hass)
    zeilen = await instanz.async_add_executor_job(
        statistics_during_period, hass, stunde(0), None, {ZIEL}, "hour", None, {"mean", "min", "max"})
    return ([(z["start"], z.get("mean"), z.get("min"), z.get("max")) for z in zeilen.get(ZIEL, [])],
            await instanz.async_add_executor_job(lambda: get_metadata(hass, statistic_ids={ZIEL})))


@pytest.fixture
async def ws(hass, recorder_mock, hass_client_no_auth):
    """Offene, noch nicht angemeldete WebSocket-Verbindung, wie die App sie über den Supervisor bekommt."""
    assert await async_setup_component(hass, "websocket_api", {})
    client = await hass_client_no_auth()
    async with client.ws_connect("/api/websocket") as verbindung:
        yield verbindung


async def test_stunden_kommen_an(hass, ws, hass_access_token):
    """HA nimmt den Aufruf an, die vorhandene Stunde und die Metadaten des Ziels bleiben gleich."""
    await statistik(hass)
    _, vorher = await lies(hass)
    await wh.importiere(ws, hass_access_token, ZIEL, "°C", [[stunde(0).timestamp(), 10.0, 9.0, 11.0], [stunde(3).timestamp(), 13.0, None, None]])
    await async_wait_recording_done(hass)
    zeilen, nachher = await lies(hass)
    assert zeilen == [(stunde(0).timestamp(), 10, 9, 11), (stunde(2).timestamp(), 20, 19, 21), (stunde(3).timestamp(), 13, None, None)]
    assert nachher == vorher


@pytest.mark.parametrize(("meta", "einheit"), [
    pytest.param(None, "°C", id="ohne_statistik"),
    pytest.param({}, "°F", id="einheit"),
    pytest.param({"mean_type": 2, "unit_class": None, "unit_of_measurement": "°"}, "°", id="winkel"),
    pytest.param({"has_sum": True, "mean_type": 0}, "°C", id="zaehler"),
])
async def test_unpassendes_ziel_wird_abgelehnt(hass, ws, hass_access_token, meta, einheit):
    """Die Prüfung unmittelbar vor dem Schreiben greift, geschrieben wird nichts."""
    if meta is not None:
        await statistik(hass, **meta)
    vorher = await lies(hass)
    with pytest.raises(wh.QuelleFehler, match="hat sich seit der Prüfung geändert"):
        await wh.importiere(ws, hass_access_token, ZIEL, einheit, [[stunde(0).timestamp(), 1.0, 1.0, 1.0]])
    await async_wait_recording_done(hass)
    assert await lies(hass) == vorher


async def test_meldung_von_ha_kommt_durch(hass, ws, hass_access_token):
    """Lehnt HA den Aufruf ab, steht dessen Begründung in der Meldung."""
    await statistik(hass)
    with pytest.raises(wh.QuelleFehler, match="Home Assistant hat die Übernahme abgelehnt: "):
        await wh.importiere(ws, hass_access_token, ZIEL, "°C", [[stunde(0).timestamp() + 60, 1.0, 1.0, 1.0]])


WINKEL = {"mean_type": 2, "unit_class": None, "unit_of_measurement": "°"}


async def gewichte(hass: HomeAssistant, statistic_id: str) -> list[tuple[float, float, float | None]]:
    """(Beginn, Mittel, Gewichtung) aller Stunden, direkt aus der Datenbank."""
    instanz = get_instance(hass)

    def frage() -> list[tuple[float, float, float | None]]:
        with session_scope(hass=hass, read_only=True) as session:
            return [tuple(z) for z in session.execute(text(
                "SELECT s.start_ts, s.mean, s.mean_weight FROM statistics s JOIN statistics_meta m ON s.metadata_id = m.id "
                "WHERE m.statistic_id = :sid ORDER BY s.start_ts"), {"sid": statistic_id})]
    return await instanz.async_add_executor_job(frage)


async def test_winkel_mit_gewichtung(hass: HomeAssistant, ws: ClientWebSocketResponse, hass_access_token: str) -> None:
    """Neue und überschriebene Stunden bekommen die Gewichtung der Quelle, die Metadaten bleiben."""
    await statistik(hass, **WINKEL)
    assert await async_setup_component(hass, "rs_db_hygiene", {})
    _, vorher = await lies(hass)
    await wh.importiere(ws, hass_access_token, ZIEL, "°", [[stunde(0).timestamp(), 350.0, None, None, 3600.0], [stunde(2).timestamp(), 10.0, None, None, 1800.0]], wh.WINKEL)
    assert await gewichte(hass, ZIEL) == [(stunde(0).timestamp(), 350.0, 3600.0), (stunde(2).timestamp(), 10.0, 1800.0)]
    assert (await lies(hass))[1] == vorher


async def test_winkel_nicht_in_normale_statistik(hass: HomeAssistant) -> None:
    """Die Aktion wandelt eine Statistik mit normalen Mittelwerten nicht um."""
    await statistik(hass)
    assert await async_setup_component(hass, "rs_db_hygiene", {})
    vorher = await lies(hass)
    with pytest.raises(ServiceValidationError) as e:
        await hass.services.async_call("rs_db_hygiene", "winkel_importieren", {
            "statistic_id": ZIEL, "name": None, "unit_class": None, "unit_of_measurement": "°",
            "stats": [{"start": stunde(0).isoformat(), "mean": 1.0, "mean_weight": 1.0}]}, blocking=True)
    assert e.value.translation_key == "kein_winkel" and await lies(hass) == vorher


@pytest.mark.parametrize(("ziel", "quelle"), [
    pytest.param("sensor.weg", "recorder", id="geloeschte_entitaet"),
    pytest.param("tibber:verbrauch", "tibber", id="extern"),
])
async def test_ohne_entitaet_wird_angelegt(hass: HomeAssistant, ws: ClientWebSocketResponse, hass_access_token: str, ziel: str, quelle: str) -> None:
    """HA legt die Statistik mit den Metadaten der Quelle an."""
    neu = {"statistic_id": ziel, "source": quelle, "name": "Verbrauch", "has_sum": True, "mean_type": 0, "unit_class": "energy", "statistics_unit_of_measurement": "kWh"}
    await wh.importiere(ws, hass_access_token, ziel, "kWh", [[stunde(0).timestamp(), 1.0, 5.0, None]], wh.ZAEHLER, neu=neu)
    await async_wait_recording_done(hass)
    meta = (await get_instance(hass).async_add_executor_job(lambda: get_metadata(hass, statistic_ids={ziel})))[ziel][1]
    assert (meta["source"], meta["name"], meta["has_sum"], meta["unit_of_measurement"]) == (quelle, "Verbrauch", True, "kWh")
