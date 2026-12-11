"""„läuft“ – ob die App gerade einen Löschlauf oder eine Analyse ausführt."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from .entity import DbhEntitaet


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([DbhLaeuft(entry.runtime_data.coordinator, "laeuft")])


class DbhLaeuft(DbhEntitaet, BinarySensorEntity):
    PLATTFORM = "binary_sensor"      # Feste ID binary_sensor.rs_db_hygiene_laeuft
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    @property
    def is_on(self):
        return self._wert()[0]
