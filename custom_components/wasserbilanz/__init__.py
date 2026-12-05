"""Wasserbilanz-Bewässerung: bewässert nach Verdunstung und Regen."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .steuerung import Wasserbilanz

PLATFORMS = [Platform.NUMBER, Platform.SWITCH, Platform.SENSOR, Platform.BUTTON]

type WasserbilanzEntry = ConfigEntry[Wasserbilanz]


async def async_setup_entry(hass: HomeAssistant, entry: WasserbilanzEntry) -> bool:
    """Eintrag einrichten."""
    steuerung = Wasserbilanz(hass, entry.entry_id, {**entry.data, **entry.options})
    entry.runtime_data = steuerung
    # Erst die Entitäten (sie stellen Defizit und Automatik wieder her), dann die Zeitpläne
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await steuerung.async_start()
    entry.async_on_unload(entry.add_update_listener(_optionen_geaendert))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WasserbilanzEntry) -> bool:
    """Eintrag entladen."""
    await entry.runtime_data.async_stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _optionen_geaendert(hass: HomeAssistant, entry: WasserbilanzEntry) -> None:
    """Nach geänderten Optionen neu laden (das Defizit bleibt über die Entität erhalten)."""
    await hass.config_entries.async_reload(entry.entry_id)
