"""Einrichtung per UI und per Discovery der App."""
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.hassio import HassioServiceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "rs_db_hygiene"
DATEN = {"host": "a", "port": 1, "schluessel": "k"}
ERREICHBAR = "custom_components.rs_db_hygiene.config_flow.app_erreichbar"


def info(cfg):
    return HassioServiceInfo(config=cfg, name="x", slug="x", uuid="u")


@pytest.fixture(autouse=True)
def kein_setup():
    """Nur den Flow testen, den Eintrag nicht wirklich laden."""
    with patch("custom_components.rs_db_hygiene.async_setup_entry", return_value=True):
        yield


async def test_user_nur_ein_eintrag(hass):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] is FlowResultType.FORM
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert hass.config_entries.async_entries(DOMAIN)[0].unique_id == DOMAIN
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["reason"] == "single_instance_allowed"


async def test_hassio_neu(hass):
    with patch(ERREICHBAR, AsyncMock(return_value=True)):
        r = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_HASSIO}, data=info({"host": "a", "port": "1", "schluessel": "k"}))
        assert r["step_id"] == "hassio_confirm"
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["data"] == DATEN


async def test_hassio_app_nicht_erreichbar(hass):
    """Fehler cannot_connect, danach klappt die Einrichtung im zweiten Anlauf."""
    with patch(ERREICHBAR, AsyncMock(return_value=False)):
        r = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_HASSIO}, data=info(DATEN))
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] is FlowResultType.FORM and r["errors"] == {"base": "cannot_connect"}
    assert not hass.config_entries.async_entries(DOMAIN)
    with patch(ERREICHBAR, AsyncMock(return_value=True)):
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] is FlowResultType.CREATE_ENTRY and r["data"] == DATEN


@pytest.mark.parametrize("unique_id", [pytest.param(None, id="alt_ohne_uid"), pytest.param(DOMAIN, id="mit_uid")])
async def test_hassio_aktualisiert_eintrag(hass, unique_id):
    e = MockConfigEntry(domain=DOMAIN, data={}, unique_id=unique_id)
    e.add_to_hass(hass)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_HASSIO}, data=info(DATEN))
    assert r["reason"] == "already_configured"
    assert e.data == DATEN and e.unique_id == DOMAIN


@pytest.mark.parametrize("cfg", [
    pytest.param({"host": "a", "port": 1}, id="schluessel_fehlt"),
    pytest.param({"host": "a", "port": "x", "schluessel": "k"}, id="port_kaputt"),
    pytest.param({"host": "a", "port": None, "schluessel": "k"}, id="port_none"),
])
async def test_hassio_ungueltig(hass, cfg):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_HASSIO}, data=info(cfg))
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "discovery_ungueltig"
