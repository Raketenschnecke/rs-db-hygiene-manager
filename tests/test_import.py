"""Aktion import_statistics: ergänzt nur fehlende Stunden und lehnt unpassende Quellen ab."""
from datetime import datetime, timedelta, timezone

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    get_metadata,
    statistics_during_period,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.rs_db_hygiene import DOMAIN, SERVICE_IMPORT

ZIEL = "sensor.neu"
BEGINN = datetime(2026, 3, 1, tzinfo=timezone.utc)
AUFRUF = {"statistic_id": ZIEL, "einheit": "°C", "mittelwertart": 1}


def stunde(n: int) -> datetime:
    return BEGINN + timedelta(hours=n)


def wert(n: int, mittel: float) -> list:
    return [stunde(n).timestamp(), mittel, mittel - 1, mittel + 1, None]


async def statistik(hass, **meta) -> None:
    """Langzeitstatistik des Ziels mit einer Stunde (Stunde 2, Mittel 20)."""
    zeile = {"start": stunde(2), "mean": 20.0, "min": 19.0, "max": 21.0}
    async_import_statistics(hass, {"source": "recorder", "statistic_id": ZIEL, "name": None, "has_sum": False, "mean_type": 1,
                                   "unit_class": "temperature", "unit_of_measurement": "°C", **meta}, [zeile])
    await async_wait_recording_done(hass)


@pytest.fixture
async def ziel(hass):
    """Integration geladen, Ziel-Entität vorhanden."""
    assert await async_setup_component(hass, DOMAIN, {})
    hass.states.async_set(ZIEL, "20")


async def uebernehme(hass, **daten) -> dict:
    return await hass.services.async_call(DOMAIN, SERVICE_IMPORT, {**AUFRUF, **daten}, blocking=True, return_response=True)


async def test_nur_fehlende_stunden(hass, ziel):
    """Die vorhandene Stunde behält ihren Wert, die Metadaten des Ziels bleiben gleich, ein zweiter Aufruf ändert nichts."""
    await statistik(hass)
    instanz = get_instance(hass)
    vorher = await instanz.async_add_executor_job(lambda: get_metadata(hass, statistic_ids={ZIEL}))
    werte = [wert(n, 10.0 + n) for n in range(4)]
    assert await uebernehme(hass, werte=werte) == {"ergaenzt": 3, "vorhanden": 1}
    assert await uebernehme(hass, werte=werte) == {"ergaenzt": 0, "vorhanden": 4}
    await async_wait_recording_done(hass)
    zeilen = await instanz.async_add_executor_job(
        statistics_during_period, hass, stunde(0), None, {ZIEL}, "hour", None, {"mean", "min", "max"})
    assert [(z["mean"], z["min"], z["max"]) for z in zeilen[ZIEL]] == [(10, 9, 11), (11, 10, 12), (20, 19, 21), (13, 12, 14)]
    assert await instanz.async_add_executor_job(lambda: get_metadata(hass, statistic_ids={ZIEL})) == vorher


async def test_winkel_mit_gewicht(hass, ziel):
    """Winkel (Windrichtung) behalten ihr Gewicht, das HA zum Mitteln über mehrere Stunden braucht."""
    await statistik(hass, mean_type=2, unit_class=None, unit_of_measurement="°")
    antwort = await uebernehme(hass, einheit="°", mittelwertart=2, werte=[[stunde(0).timestamp(), 350.0, None, None, 0.8]])
    assert antwort == {"ergaenzt": 1, "vorhanden": 0}
    await async_wait_recording_done(hass)
    from homeassistant.components.recorder.db_schema import Statistics
    from homeassistant.components.recorder.util import session_scope
    with session_scope(hass=hass) as sitzung:
        zeile = sitzung.query(Statistics.mean, Statistics.mean_weight).filter_by(start_ts=stunde(0).timestamp()).one()
    assert tuple(zeile) == (350.0, 0.8)


@pytest.mark.parametrize(("meta", "daten", "grund"), [
    pytest.param(None, {}, "ziel_ohne_statistik", id="ohne_statistik"),
    pytest.param({}, {"statistic_id": "sensor.gibt_es_nicht"}, "ziel_fehlt", id="entitaet_fehlt"),
    pytest.param({}, {"einheit": "%"}, "import_einheit", id="einheit"),
    pytest.param({}, {"mittelwertart": 2}, "import_mittelwertart", id="mittelwertart"),
    pytest.param({"has_sum": True, "mean_type": 0}, {}, "ziel_zaehler", id="zaehler"),
    pytest.param({}, {"werte": [[BEGINN.timestamp() + 60, 1.0, 1.0, 1.0, None]]}, "import_stunden", id="keine_volle_stunde"),
    pytest.param({}, {"werte": [wert(0, 1.0), wert(0, 2.0)]}, "import_stunden", id="stunde_doppelt"),
    pytest.param({}, {"werte": [[4102444800.0, 1.0, 1.0, 1.0, None]]}, "import_zu_neu", id="zukunft"),
    pytest.param({}, {"werte": [wert(0, float("nan"))]}, "import_werte", id="keine_zahl"),
])
async def test_abgelehnt(hass, ziel, meta, daten, grund):
    """Unpassende Quellen und Werte werden abgelehnt, geschrieben wird nichts."""
    if meta is not None:
        await statistik(hass, **meta)
    with pytest.raises(ServiceValidationError) as e:
        await uebernehme(hass, **{"werte": [wert(0, 1.0)], **daten})
    assert e.value.translation_key == grund
    await async_wait_recording_done(hass)
    zeilen = await get_instance(hass).async_add_executor_job(
        statistics_during_period, hass, stunde(0), stunde(1), None, "hour", None, {"mean"})
    assert not zeilen
