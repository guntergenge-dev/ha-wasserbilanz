"""Sensoren zur Wasserbilanz."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfPrecipitationDepth
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WasserbilanzEntry
from .entity import WasserbilanzEntity
from .steuerung import Wasserbilanz


@dataclass(frozen=True, kw_only=True)
class WasserbilanzSensorBeschreibung(SensorEntityDescription):
    wert: Callable[[Wasserbilanz], float | str | datetime | None]


SENSOREN = (
    WasserbilanzSensorBeschreibung(
        key="verdunstung_heute",
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        icon="mdi:weather-sunny",
        wert=lambda s: round(s.verdunstung_heute, 3),
    ),
    WasserbilanzSensorBeschreibung(
        key="regen_angerechnet",
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        icon="mdi:weather-pouring",
        wert=lambda s: round(s.angerechneter_regen, 2),
    ),
    WasserbilanzSensorBeschreibung(
        key="regen_erwartet",
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        device_class=SensorDeviceClass.PRECIPITATION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        icon="mdi:weather-rainy",
        wert=lambda s: s.regen_erwartet,
    ),
    WasserbilanzSensorBeschreibung(
        key="letzte_bewaesserung",
        device_class=SensorDeviceClass.TIMESTAMP,
        wert=lambda s: s.letzte_bewaesserung,
    ),
    WasserbilanzSensorBeschreibung(
        key="letzte_art",
        icon="mdi:information-outline",
        wert=lambda s: s.letzte_art,
    ),
    WasserbilanzSensorBeschreibung(
        key="naechster_abendstart",
        device_class=SensorDeviceClass.TIMESTAMP,
        wert=lambda s: s.naechster_abendstart,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: WasserbilanzEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        WasserbilanzSensor(entry, entry.runtime_data, beschreibung) for beschreibung in SENSOREN
    )


class WasserbilanzSensor(WasserbilanzEntity, SensorEntity):
    entity_description: WasserbilanzSensorBeschreibung

    def __init__(self, entry, steuerung, beschreibung: WasserbilanzSensorBeschreibung) -> None:
        super().__init__(entry, steuerung, beschreibung.key)
        self.entity_description = beschreibung

    @property
    def native_value(self):
        return self.entity_description.wert(self.steuerung)
