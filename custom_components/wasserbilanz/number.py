"""Wasserdefizit als einstellbare Zahl (übernimmt input_number.missingwater)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import UnitOfPrecipitationDepth
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WasserbilanzEntry
from .entity import WasserbilanzEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WasserbilanzEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([Wasserdefizit(entry, entry.runtime_data, "defizit")])


class Wasserdefizit(WasserbilanzEntity, RestoreNumber):
    """Fehlende Wassermenge in mm; positiv = Boden zu trocken."""

    _attr_native_min_value = -50.0
    _attr_native_max_value = 200.0
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_icon = "mdi:water-minus"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        letzter = await self.async_get_last_number_data()
        if letzter is not None and letzter.native_value is not None:
            self.steuerung.defizit = float(letzter.native_value)

    @property
    def native_value(self) -> float:
        return round(self.steuerung.defizit, 2)

    async def async_set_native_value(self, value: float) -> None:
        self.steuerung.setze_defizit(value)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        s = self.steuerung
        return {
            "verdunstung_heute_mm": round(s.verdunstung_heute, 2),
            "regen_angerechnet_mm": round(s.angerechneter_regen, 2),
            "bewaesserung_laeuft": s.laeuft,
        }
