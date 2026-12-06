"""Einrichtung über die UI (Geräte & Dienste) und per Discovery der App – nur ein Eintrag."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.service_info.hassio import HassioServiceInfo

from .const import DOMAIN, NAME
from .coordinator import app_erreichbar

_LOGGER = logging.getLogger(__name__)


class RsDbHygieneFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._discovery: dict[str, Any] | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        # Gleiche unique_id wie die Discovery: parallele Einrichtungen brechen ab, die App findet den Eintrag später wieder
        await self.async_set_unique_id(DOMAIN)
        if user_input is not None:
            return self.async_create_entry(title=NAME, data={})
        return self.async_show_form(step_id="user")

    async def async_step_hassio(self, discovery_info: HassioServiceInfo) -> ConfigFlowResult:
        """Die App meldet Host, Port und Schlüssel. Vorhandenen Eintrag aktualisieren, sonst neu anlegen (mit Bestätigung).

        Bewusst ohne "single_config_entry" im Manifest: HA bricht dann jede Discovery ab, sobald ein Eintrag besteht,
        und neue Verbindungsdaten der App kämen nie an.
        """
        cfg = discovery_info.config
        try:
            self._discovery = {"host": str(cfg["host"]), "port": int(cfg["port"]), "schluessel": str(cfg["schluessel"])}
        except (KeyError, TypeError, ValueError):
            _LOGGER.warning("RS DB Hygiene: Discovery-Daten der App unvollständig oder ungültig – ignoriert")
            return self.async_abort(reason="discovery_ungueltig")
        await self.async_set_unique_id(DOMAIN)
        # Auch Einträge ohne unique_id (per UI angelegt, bevor sie eine bekamen) aktualisieren
        for eintrag in self._async_current_entries(include_ignore=False):
            if eintrag.data != self._discovery:
                self.hass.config_entries.async_update_entry(eintrag, data=self._discovery, unique_id=DOMAIN)
                self.hass.config_entries.async_schedule_reload(eintrag.entry_id)
            return self.async_abort(reason="already_configured")
        return await self.async_step_hassio_confirm()

    async def async_step_hassio_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            d = self._discovery
            if await app_erreichbar(self.hass, d["host"], d["port"], d["schluessel"]):
                return self.async_create_entry(title=NAME, data=d)
            errors["base"] = "cannot_connect"
        return self.async_show_form(step_id="hassio_confirm", errors=errors)
