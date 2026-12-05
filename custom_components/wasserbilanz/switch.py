"""Schalter „Automatik“: an = Ventil wird geschaltet, aus = nur simulieren."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import WasserbilanzEntry
from .entity import WasserbilanzEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WasserbilanzEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([Automatik(entry, entry.runtime_data, "automatik")])


class Automatik(WasserbilanzEntity, SwitchEntity, RestoreEntity):
    """Standardmäßig aus, damit nichts doppelt bewässert wird."""

    _attr_icon = "mdi:sprinkler-variant"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        letzter = await self.async_get_last_state()
        self.steuerung.automatik = bool(letzter and letzter.state == STATE_ON)

    @property
    def is_on(self) -> bool:
        return self.steuerung.automatik

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.steuerung.setze_automatik(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.steuerung.setze_automatik(False)
