"""Gemeinsame Basis der Entitäten: ein Gerät „RS DB Hygiene Manager“ (bis 0.5.6b29 „RS DB Hygiene“), Daten aus dem Coordinator, Attribute nicht im Recorder."""
from __future__ import annotations

from homeassistant.const import MATCH_ALL
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import bruecke
from .const import DOMAIN, NAME
from .coordinator import DbhCoordinator


class DbhEntitaet(CoordinatorEntity[DbhCoordinator]):
    _attr_has_entity_name = True
    PLATTFORM = ""      # Punkt 417: Domain der Entität (sensor, binary_sensor, button) für die feste Entity-ID
    # Das Werkzeug soll selbst keine Attribut-Datenflut erzeugen
    _unrecorded_attributes = frozenset({MATCH_ALL})

    def __init__(self, coordinator: DbhCoordinator, schluessel: str) -> None:
        super().__init__(coordinator)
        self.schluessel = schluessel
        self._attr_translation_key = schluessel
        self._attr_unique_id = f"{DOMAIN}_{schluessel}"
        # Punkt 417 (0.7.1b29, verallgemeinert aus Punkt 376): feste Entity-ID <plattform>.rs_db_hygiene_<schlüssel> statt einer ID
        # aus Gerätename („RS DB Hygiene Manager“) und übersetztem Namen in der Systemsprache. So bekommt jede Neuinstallation
        # dieselben IDs wie README und Beispiele. HA nimmt eine vorbelegte entity_id nur als Vorschlag für neue Registry-Einträge;
        # gibt es zur unique_id schon einen Eintrag, gilt dessen entity_id – bestehende Installationen behalten ihre IDs
        # (HA Core, helpers/entity_platform.py: „An entity may suggest the entity_id by setting entity_id itself“, und
        # helpers/entity_registry.py async_get_or_create: vorhandener Eintrag wird ohne neue entity_id zurückgegeben).
        # Die Schlüssel sind ASCII (z. B. loeschlauf_starten), die ID damit gültig.
        self.entity_id = f"{self.PLATTFORM}.{DOMAIN}_{schluessel}"
        # Punkt 297 (0.5.6): sw_version = Version dieser Integration, HA zeigt sie unter „Dienst-Informationen“
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, "app")}, name=NAME, manufacturer="RS",
                                            model="DB Hygiene Manager", sw_version=coordinator.version,
                                            entry_type=DeviceEntryType.SERVICE)

    def _wert(self):
        return bruecke.werte(self.coordinator.data or {}).get(self.schluessel, (None, {}))

    @property
    def extra_state_attributes(self):
        return self._wert()[1] or None
