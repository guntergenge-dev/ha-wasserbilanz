"""Taste „Jetzt bewässern“: einen Abendlauf sofort starten."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WasserbilanzEntry
from .const import CONF_ABEND_DAUER, CONF_ABEND_GUTSCHRIFT
from .entity import WasserbilanzEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WasserbilanzEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([JetztBewaessern(entry, entry.runtime_data, "jetzt_bewaessern")])


class JetztBewaessern(WasserbilanzEntity, ButtonEntity):
    _attr_icon = "mdi:sprinkler"

    async def async_press(self) -> None:
        k = self.steuerung.k
        await self.steuerung.bewaessern(
            int(k[CONF_ABEND_DAUER]) * 60, float(k[CONF_ABEND_GUTSCHRIFT]), "Manuell"
        )
