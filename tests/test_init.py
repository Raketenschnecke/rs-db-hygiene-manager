"""Aktionen, Laden und Entladen des Eintrags."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rs_db_hygiene import DOMAIN, SERVICE, SERVICE_STATES, SERVICE_WINKEL, async_unload_entry
from custom_components.rs_db_hygiene.coordinator import ISSUE_SCHADEN, DbhCoordinator, DbhDaten

ALLE = (SERVICE, SERVICE_STATES, SERVICE_WINKEL, "loeschlauf_starten", "analyse_starten", "attribut_analyse_starten", "bericht_erstellen")


async def test_aktionen_ohne_eintrag(hass):
    """Aktionen kommen aus async_setup und melden ohne Eintrag einen klaren Fehler."""
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    assert all(hass.services.has_service(DOMAIN, s) for s in ALLE)
    with pytest.raises(ServiceValidationError) as e:
        await hass.services.async_call(DOMAIN, "analyse_starten", {}, blocking=True)
    assert e.value.translation_key == "nicht_geladen"


async def test_eintrag_ohne_app(hass):
    """Ohne Verbindungsdaten lädt der Eintrag ohne Coordinator; Aktionen bleiben nach dem Entladen."""
    e = MockConfigEntry(domain=DOMAIN, data={}, unique_id=DOMAIN)
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    assert e.state is ConfigEntryState.LOADED
    assert isinstance(e.runtime_data, DbhDaten) and e.runtime_data.coordinator is None
    with pytest.raises(ServiceValidationError) as x:
        await hass.services.async_call(DOMAIN, "analyse_starten", {}, blocking=True)
    assert x.value.translation_key == "app_nicht_verbunden"
    assert await hass.config_entries.async_unload(e.entry_id)
    assert e.state is ConfigEntryState.NOT_LOADED
    assert all(hass.services.has_service(DOMAIN, s) for s in ALLE)


async def test_setup_wiederholen_wenn_app_weg(hass):
    """App nicht erreichbar: HA versucht das Setup später erneut."""
    e = MockConfigEntry(domain=DOMAIN, data={"host": "a", "port": 1, "schluessel": "k"}, unique_id=DOMAIN)
    e.add_to_hass(hass)
    with patch("custom_components.rs_db_hygiene.coordinator.DbhCoordinator._async_update_data",
               AsyncMock(side_effect=UpdateFailed("weg"))):
        await hass.config_entries.async_setup(e.entry_id)
        await hass.async_block_till_done()
    assert e.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.parametrize("ok", [pytest.param(False, id="entladen_fehlgeschlagen"), pytest.param(True, id="entladen_ok")])
async def test_unload(hass, ok):
    """Ergebnis des Entladens wird durchgereicht, die Aktionen bleiben in jedem Fall."""
    assert await async_setup_component(hass, DOMAIN, {})
    e = MockConfigEntry(domain=DOMAIN, data={})
    e.add_to_hass(hass)
    e.runtime_data = DbhDaten({}, MagicMock())
    with patch.object(hass.config_entries, "async_unload_platforms", AsyncMock(return_value=ok)):
        assert await async_unload_entry(hass, e) is ok
    assert all(hass.services.has_service(DOMAIN, s) for s in ALLE)


async def test_reparaturmeldung_bei_schaden(hass: HomeAssistant) -> None:
    """Die Meldung kommt mit dem Schaden und geht mit ihm; eine ältere App ohne das Feld liefert None."""
    ziel, registry = SimpleNamespace(hass=hass), ir.async_get(hass)
    DbhCoordinator._melde_schaden(ziel, {"text": "Tree 5 page 7", "zeit": 1.0})
    issue = registry.async_get_issue(DOMAIN, ISSUE_SCHADEN)
    assert issue.severity is ir.IssueSeverity.CRITICAL and issue.translation_placeholders == {"meldung": "Tree 5 page 7"}
    DbhCoordinator._melde_schaden(ziel, None)
    assert registry.async_get_issue(DOMAIN, ISSUE_SCHADEN) is None
