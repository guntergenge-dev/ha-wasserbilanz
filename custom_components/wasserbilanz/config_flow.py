"""Einrichtung und Optionen der Wasserbilanz-Bewässerung."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    BODENARTEN,
    CONF_ABEND_AKTIV,
    CONF_ABEND_DAUER,
    CONF_ABEND_GUTSCHRIFT,
    CONF_ABEND_SCHWELLE,
    CONF_ABEND_VERSATZ,
    CONF_BODEN_MM_H,
    CONF_BODENART,
    CONF_INTERVALL,
    CONF_LUFTFEUCHTE,
    CONF_MAX_LAUFZEIT,
    CONF_MAX_UEBERSCHUSS,
    CONF_REGEN_HEUTE,
    CONF_REGEN_VORHERSAGE,
    CONF_REGENRATE,
    CONF_REGENSTOPP,
    CONF_SONNENHOEHE,
    CONF_TAGESABSCHLUSS,
    CONF_TEMPERATUR,
    CONF_TROCKEN_AKTIV,
    CONF_TROCKEN_BIS,
    CONF_TROCKEN_DAUER,
    CONF_TROCKEN_GUTSCHRIFT,
    CONF_TROCKEN_SCHWELLE,
    CONF_TROCKEN_VON,
    CONF_UV_INDEX,
    CONF_VENTIL,
    CONF_VERDUNSTUNGSFAKTOR,
    CONF_WETTER,
    CONF_WURZELTIEFE,
    DOMAIN,
    ENTITAETEN_OPTIONAL,
    STANDARD,
)


def _sensor() -> selector.EntitySelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))


def _zahl(minimum: float, maximum: float, schritt: float, einheit: str | None = None):
    konfig = selector.NumberSelectorConfig(
        min=minimum, max=maximum, step=schritt, mode=selector.NumberSelectorMode.BOX
    )
    if einheit:
        konfig["unit_of_measurement"] = einheit
    return selector.NumberSelector(konfig)


def _entitaeten_schema(werte: dict[str, Any]) -> dict:
    def opt(key: str) -> vol.Optional:
        # Leere optionale Felder dürfen kein "default" haben, sonst lassen sie sich nicht leeren
        if werte.get(key):
            return vol.Optional(key, description={"suggested_value": werte[key]})
        return vol.Optional(key)

    return {
        vol.Required(CONF_VENTIL, default=werte.get(CONF_VENTIL, vol.UNDEFINED)): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["switch", "valve", "input_boolean"])
        ),
        vol.Required(CONF_TEMPERATUR, default=werte.get(CONF_TEMPERATUR, vol.UNDEFINED)): _sensor(),
        vol.Required(CONF_LUFTFEUCHTE, default=werte.get(CONF_LUFTFEUCHTE, vol.UNDEFINED)): _sensor(),
        vol.Required(CONF_REGEN_HEUTE, default=werte.get(CONF_REGEN_HEUTE, vol.UNDEFINED)): _sensor(),
        opt(CONF_SONNENHOEHE): _sensor(),
        opt(CONF_UV_INDEX): _sensor(),
        opt(CONF_WETTER): selector.EntitySelector(selector.EntitySelectorConfig(domain="weather")),
        opt(CONF_REGEN_VORHERSAGE): _sensor(),
        opt(CONF_REGENRATE): _sensor(),
    }


def _parameter_schema(werte: dict[str, Any]) -> dict:
    def d(key: str) -> Any:
        return werte.get(key, STANDARD[key])

    return {
        vol.Required(CONF_INTERVALL, default=d(CONF_INTERVALL)): _zahl(1, 60, 1, "min"),
        vol.Required(CONF_VERDUNSTUNGSFAKTOR, default=d(CONF_VERDUNSTUNGSFAKTOR)): _zahl(0.1, 5, 0.05),
        vol.Required(CONF_BODENART, default=d(CONF_BODENART)): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=list(BODENARTEN),
                translation_key=CONF_BODENART,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Required(CONF_BODEN_MM_H, default=d(CONF_BODEN_MM_H)): _zahl(0.5, 100, 0.5, "l/m²·h"),
        vol.Required(CONF_WURZELTIEFE, default=d(CONF_WURZELTIEFE)): _zahl(5, 100, 5, "cm"),
        vol.Required(CONF_MAX_UEBERSCHUSS, default=d(CONF_MAX_UEBERSCHUSS)): _zahl(0, 100, 0.5, "l/m²"),
        vol.Required(CONF_TAGESABSCHLUSS, default=d(CONF_TAGESABSCHLUSS)): selector.TimeSelector(),
        vol.Required(CONF_ABEND_AKTIV, default=d(CONF_ABEND_AKTIV)): selector.BooleanSelector(),
        vol.Required(CONF_ABEND_VERSATZ, default=d(CONF_ABEND_VERSATZ)): _zahl(-180, 180, 5, "min"),
        vol.Required(CONF_ABEND_SCHWELLE, default=d(CONF_ABEND_SCHWELLE)): _zahl(0, 50, 0.5, "mm"),
        vol.Required(CONF_ABEND_DAUER, default=d(CONF_ABEND_DAUER)): _zahl(1, 120, 1, "min"),
        vol.Required(CONF_ABEND_GUTSCHRIFT, default=d(CONF_ABEND_GUTSCHRIFT)): _zahl(0, 50, 0.5, "mm"),
        vol.Required(CONF_TROCKEN_AKTIV, default=d(CONF_TROCKEN_AKTIV)): selector.BooleanSelector(),
        vol.Required(CONF_TROCKEN_VON, default=d(CONF_TROCKEN_VON)): _zahl(0, 23, 1, "h"),
        vol.Required(CONF_TROCKEN_BIS, default=d(CONF_TROCKEN_BIS)): _zahl(0, 23, 1, "h"),
        vol.Required(CONF_TROCKEN_SCHWELLE, default=d(CONF_TROCKEN_SCHWELLE)): _zahl(0, 50, 0.5, "mm"),
        vol.Required(CONF_TROCKEN_DAUER, default=d(CONF_TROCKEN_DAUER)): _zahl(10, 1800, 10, "s"),
        vol.Required(CONF_TROCKEN_GUTSCHRIFT, default=d(CONF_TROCKEN_GUTSCHRIFT)): _zahl(0, 20, 0.1, "mm"),
        vol.Required(CONF_MAX_LAUFZEIT, default=d(CONF_MAX_LAUFZEIT)): _zahl(1, 240, 1, "min"),
        vol.Required(CONF_REGENSTOPP, default=d(CONF_REGENSTOPP)): _zahl(0, 50, 0.1, "mm/h"),
    }


class WasserbilanzConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung: Name und Entitäten."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_VENTIL])
            self._abort_if_unique_id_configured()
            name = user_input.pop(CONF_NAME)
            return self.async_create_entry(title=name, data=user_input)

        schema = vol.Schema(
            {vol.Required(CONF_NAME, default="Bewässerung"): str, **_entitaeten_schema({})}
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return WasserbilanzOptionsFlow()


class WasserbilanzOptionsFlow(OptionsFlow):
    """Optionen: Entitäten anpassen, dann Parameter."""

    def __init__(self) -> None:
        self._entitaeten: dict[str, Any] = {}

    def _aktuell(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            # Nicht ausgefüllte optionale Felder ausdrücklich leeren
            self._entitaeten = {k: user_input.get(k) for k in ENTITAETEN_OPTIONAL} | user_input
            return await self.async_step_parameter()
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(_entitaeten_schema(self._aktuell()))
        )

    async def async_step_parameter(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={**self._entitaeten, **user_input})
        return self.async_show_form(
            step_id="parameter", data_schema=vol.Schema(_parameter_schema(self._aktuell()))
        )
