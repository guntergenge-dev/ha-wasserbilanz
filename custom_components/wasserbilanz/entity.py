"""Gemeinsame Basis der Entitäten."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, SIGNAL_UPDATE
from .steuerung import Wasserbilanz


class WasserbilanzEntity(Entity):
    """Entität, die bei jeder Änderung der Steuerung aktualisiert wird."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, steuerung: Wasserbilanz, schluessel: str) -> None:
        self.steuerung = steuerung
        self._attr_translation_key = schluessel
        self._attr_unique_id = f"{entry.entry_id}_{schluessel}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Wasserbilanz",
            model="Bewässerungssteuerung",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_UPDATE.format(self.steuerung.entry_id), self._aktualisiert
            )
        )

    @callback
    def _aktualisiert(self) -> None:
        self.async_write_ha_state()
