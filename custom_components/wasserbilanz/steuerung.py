"""Laufzeitsteuerung: Zeitpläne, Zustände lesen, Ventil schalten."""

from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from typing import Any

import voluptuous as vol
from homeassistant.const import STATE_ON, STATE_OPEN, STATE_OPENING
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_call_later,
    async_track_point_in_utc_time,
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

from . import model
from .const import (
    CONF_ABEND_AKTIV,
    CONF_ABEND_DAUER,
    CONF_ABEND_GUTSCHRIFT,
    CONF_ABEND_SCHWELLE,
    CONF_ABEND_VERSATZ,
    CONF_INTERVALL,
    CONF_LUFTFEUCHTE,
    CONF_MAX_LAUFZEIT,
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
    SIGNAL_UPDATE,
    STANDARD,
    speicher,
    wasseraufnahme,
)

_LOGGER = logging.getLogger(__name__)


class Wasserbilanz:
    """Hält das Wasserdefizit und steuert das Ventil."""

    def __init__(self, hass: HomeAssistant, entry_id: str, konfig: dict[str, Any]) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.k = {**STANDARD, **konfig}

        self.defizit: float = 0.0
        self.automatik: bool = False
        self.regen = model.Regenanrechnung(max_pro_stunde=wasseraufnahme(self.k))
        self.intensitaet = model.Regenintensitaet(max_pro_stunde=wasseraufnahme(self.k))
        self.verdunstung_heute: float = 0.0
        self.angerechneter_regen: float = 0.0
        self.letzte_bewaesserung: datetime | None = None
        self.letzte_art: str | None = None
        self.naechster_abendstart: datetime | None = None
        self.regen_erwartet: float | None = None
        self._erwartet_zeit: datetime | None = None
        self.laeuft: bool = False

        self._abmelden: list[CALLBACK_TYPE] = []
        self._abend_handle: CALLBACK_TYPE | None = None
        self._ende_handle: CALLBACK_TYPE | None = None
        self._lauf_gutschrift: float = 0.0
        self._lauf_start: datetime | None = None
        self._lauf_dauer_s: int = 0
        self._ventil_von_uns: bool = False

    # ------------------------------------------------------------------ Start/Stopp
    async def async_start(self) -> None:
        """Zeitpläne anlegen."""
        self._abmelden.append(
            async_track_time_interval(
                self.hass, self._intervall, timedelta(minutes=int(self.k[CONF_INTERVALL]))
            )
        )
        t = _zeit(self.k[CONF_TAGESABSCHLUSS])
        self._abmelden.append(
            async_track_time_change(
                self.hass, self._tagesabschluss, hour=t.hour, minute=t.minute, second=t.second
            )
        )
        if self.k[CONF_TROCKEN_AKTIV]:
            von, bis = int(self.k[CONF_TROCKEN_VON]), int(self.k[CONF_TROCKEN_BIS])
            stunden = list(range(von, bis + 1)) if von <= bis else []
            if stunden:
                self._abmelden.append(
                    async_track_time_change(
                        self.hass, self._trockenheit, hour=stunden, minute=0, second=0
                    )
                )
        if self.k[CONF_ABEND_AKTIV]:
            self._abend_planen()
        # Regen sofort verarbeiten, nicht erst im nächsten Rechenintervall
        beobachten = [self.k[CONF_REGEN_HEUTE]]
        if self.k.get(CONF_REGENRATE):
            beobachten.append(self.k[CONF_REGENRATE])
            self.intensitaet.messen(self._wert(self.k[CONF_REGENRATE]), dt_util.utcnow().timestamp())
        self._abmelden.append(
            async_track_state_change_event(self.hass, beobachten, self._regen_ereignis)
        )
        # Ausgangsstand des Tagesregens sofort übernehmen
        self._regen_aktualisieren(dt_util.utcnow())
        self.hass.async_create_task(self._vorhersage_anzeigen())

    async def async_stop(self) -> None:
        """Zeitpläne entfernen; ein laufendes, selbst geöffnetes Ventil schließen."""
        for abmelden in self._abmelden:
            abmelden()
        self._abmelden.clear()
        if self._abend_handle:
            self._abend_handle()
            self._abend_handle = None
        if self._ende_handle:
            self._ende_handle()
            self._ende_handle = None
        if self._ventil_von_uns:
            await self._ventil(False)

    # ------------------------------------------------------------------ Hilfen
    def _wert(self, entity_id: str | None, attribut: str | None = None) -> float | None:
        if not entity_id:
            return None
        zustand = self.hass.states.get(entity_id)
        if zustand is None:
            return None
        roh = zustand.attributes.get(attribut) if attribut else zustand.state
        try:
            wert = float(roh)
        except (TypeError, ValueError):
            return None
        return wert

    def _sonnenhoehe(self) -> float | None:
        wert = self._wert(self.k.get(CONF_SONNENHOEHE))
        if wert is None:
            wert = self._wert("sun.sun", "elevation")
        return wert

    def _uv_index(self) -> float:
        # Lokaler UV-Index der Wetterstation, Vorhersage nur als Ersatz, sonst 0
        lokal = self._wert(self.k.get(CONF_UV_INDEX))
        if lokal is not None and lokal >= 0:
            return lokal
        vorhersage = self._wert(self.k.get(CONF_WETTER), "uv_index")
        if vorhersage is not None and vorhersage >= 0:
            return vorhersage
        return 0.0

    async def _stundenvorhersage(self) -> list[float | None] | None:
        """Stündliche Regenmengen der nächsten 24 h aus der Wetter-Entität, sonst None."""
        wetter = self.k.get(CONF_WETTER)
        if not wetter or self.hass.states.get(wetter) is None:
            return None
        try:
            antwort = await self.hass.services.async_call(
                "weather", "get_forecasts", {"entity_id": wetter, "type": "hourly"},
                blocking=True, return_response=True,
            )
        except (HomeAssistantError, vol.Invalid) as err:  # keine Stundenvorhersage o. Ä.
            _LOGGER.debug("Keine Stundenvorhersage von %s: %s", wetter, err)
            return None
        eintraege = ((antwort or {}).get(wetter) or {}).get("forecast") or []
        jetzt = dt_util.utcnow()
        werte: list[float | None] = []
        for eintrag in eintraege:
            zeit = dt_util.parse_datetime(str(eintrag.get("datetime", "")))
            if zeit is None or not (jetzt - timedelta(hours=1) < zeit <= jetzt + timedelta(hours=24)):
                continue
            werte.append(eintrag.get("precipitation"))
        return werte or None

    async def _regen_erwartet_berechnen(self) -> float:
        """Erwarteten Regen der nächsten 24 h, je Stunde auf die Wasseraufnahme begrenzt."""
        grenze = self.regen.max_pro_stunde
        sensor = self._wert(self.k.get(CONF_REGEN_VORHERSAGE))
        stunden = await self._stundenvorhersage()
        if stunden is not None:
            erwartet = model.vorhersage_anrechenbar(stunden, grenze)
            if sensor is not None and sensor >= 0:
                # Der Vorhersage-Sensor ist die Obergrenze: nie mehr anrechnen als er erwartet
                erwartet = min(erwartet, sensor)
        elif sensor is not None and sensor >= 0:
            # Nur eine 24-h-Summe: Verteilung unbekannt, höchstens 24 volle Stunden
            erwartet = min(sensor, grenze * 24)
        else:
            erwartet = 0.0
        self.regen_erwartet = round(erwartet, 2)
        self._erwartet_zeit = dt_util.utcnow()
        return erwartet

    async def _vorhersage_anzeigen(self) -> None:
        await self._regen_erwartet_berechnen()
        self.melden()

    def _regen_heute_angerechnet(self) -> float:
        return self.regen.angerechnet(self._wert(self.k[CONF_REGEN_HEUTE]))

    @callback
    def melden(self) -> None:
        """Entitäten aktualisieren."""
        async_dispatcher_send(self.hass, SIGNAL_UPDATE.format(self.entry_id))

    def setze_defizit(self, wert: float) -> None:
        self.defizit = round(float(wert), 3)
        self.melden()

    async def setze_automatik(self, an: bool) -> None:
        self.automatik = an
        if not an and self._ventil_von_uns:
            # Automatik während eines Laufs ausgeschaltet: Ventil schließen
            await self._ventil(False)
        self.melden()

    def regnet(self) -> bool:
        """Regnet es laut Regenrate gerade stärker als die Regenstopp-Schwelle?"""
        schwelle = float(self.k.get(CONF_REGENSTOPP) or 0)
        rate = self._wert(self.k.get(CONF_REGENRATE))
        return schwelle > 0 and rate is not None and rate >= schwelle

    def _regen_aktualisieren(self, jetzt: datetime) -> None:
        gesamt = self._wert(self.k[CONF_REGEN_HEUTE])
        if gesamt is None:
            return
        anteil = None
        if self.k.get(CONF_REGENRATE):
            self.intensitaet.messen(self._wert(self.k[CONF_REGENRATE]), jetzt.timestamp())
            anteil = self.intensitaet.anteil()
        vorher = self.regen.gesamt
        self.angerechneter_regen = self.regen.aktualisieren(
            gesamt, jetzt.timestamp(), dt_util.as_local(jetzt).hour, anteil
        )
        if vorher is None or gesamt != vorher:
            self.intensitaet.abschliessen()

    @callback
    def _regen_ereignis(self, ereignis: Event[EventStateChangedData]) -> None:
        jetzt = dt_util.utcnow()
        if ereignis.data["entity_id"] == self.k.get(CONF_REGENRATE):
            self.intensitaet.messen(self._wert(self.k[CONF_REGENRATE]), jetzt.timestamp())
            if self.laeuft and self.regnet():
                self.hass.async_create_task(self._lauf_abbrechen("Regen"))
        else:
            self._regen_aktualisieren(jetzt)
        self.melden()

    # ------------------------------------------------------------------ Zeitpläne
    async def _intervall(self, jetzt: datetime) -> None:
        if self._erwartet_zeit is None or jetzt - self._erwartet_zeit >= timedelta(minutes=30):
            await self._regen_erwartet_berechnen()
        self._regen_aktualisieren(jetzt)

        temperatur = self._wert(self.k[CONF_TEMPERATUR])
        feuchte = self._wert(self.k[CONF_LUFTFEUCHTE])
        hoehe = self._sonnenhoehe()
        if temperatur is None or feuchte is None or feuchte <= 0 or hoehe is None:
            _LOGGER.debug(
                "Verdunstung übersprungen, Werte fehlen: T=%s, rF=%s, Sonne=%s",
                temperatur, feuchte, hoehe,
            )
            self.melden()
            return

        mm = model.verdunstung_mm(
            temperatur,
            feuchte,
            hoehe,
            self._uv_index(),
            float(self.k[CONF_INTERVALL]),
            float(self.k[CONF_VERDUNSTUNGSFAKTOR]),
        )
        self.verdunstung_heute += mm
        self.setze_defizit(self.defizit + mm)

    async def _tagesabschluss(self, jetzt: datetime) -> None:
        regen = self._regen_heute_angerechnet()
        neu = model.tagesabschluss(self.defizit, regen, speicher(self.k))
        _LOGGER.info(
            "Tagesabschluss: Defizit %.2f mm − Regen %.2f mm = %.2f mm (Verdunstung heute %.2f mm)",
            self.defizit, regen, neu, self.verdunstung_heute,
        )
        self.verdunstung_heute = 0.0
        self.setze_defizit(neu)

    async def _trockenheit(self, jetzt: datetime) -> None:
        if model.trockenheit_noetig(self.defizit, float(self.k[CONF_TROCKEN_SCHWELLE])):
            await self.bewaessern(
                int(self.k[CONF_TROCKEN_DAUER]),
                float(self.k[CONF_TROCKEN_GUTSCHRIFT]),
                "Trockenheit",
            )

    def _abendstart_berechnen(self, tag: date) -> datetime | None:
        """Beginn der Goldenen Stunde am Abend minus Versatz (wie suncron in Node-RED)."""
        versatz = timedelta(minutes=int(self.k[CONF_ABEND_VERSATZ]))
        try:
            from astral import Observer, SunDirection
            from astral.sun import golden_hour

            # Ohne Höhenkorrektur, wie suncron in Node-RED
            ort = Observer(self.hass.config.latitude, self.hass.config.longitude, 0.0)
            beginn, _ende = golden_hour(
                ort, date=tag, direction=SunDirection.SETTING, tzinfo=dt_util.UTC
            )
            return beginn - versatz
        except (ImportError, ValueError, AttributeError) as err:
            _LOGGER.debug("Goldene Stunde nicht berechenbar (%s), nehme Sonnenuntergang", err)
        untergang = get_astral_event_date(self.hass, "sunset", tag)
        if untergang is None:
            return None
        return untergang - timedelta(hours=1) - versatz

    @callback
    def _abend_planen(self) -> None:
        if self._abend_handle:
            self._abend_handle()
            self._abend_handle = None
        jetzt = dt_util.utcnow()
        heute = dt_util.as_local(jetzt).date()
        for tag in (heute, heute + timedelta(days=1), heute + timedelta(days=2)):
            start = self._abendstart_berechnen(tag)
            if start and start > jetzt + timedelta(seconds=5):
                self.naechster_abendstart = start
                self._abend_handle = async_track_point_in_utc_time(
                    self.hass, self._abend, start
                )
                self.melden()
                return
        _LOGGER.warning("Kein Abendstart berechenbar")

    async def _abend(self, jetzt: datetime) -> None:
        try:
            regen = self._regen_heute_angerechnet()
            erwartet = await self._regen_erwartet_berechnen()
            if model.abendbewaesserung_noetig(
                self.defizit, regen, erwartet, float(self.k[CONF_ABEND_SCHWELLE])
            ):
                await self.bewaessern(
                    int(self.k[CONF_ABEND_DAUER]) * 60,
                    float(self.k[CONF_ABEND_GUTSCHRIFT]),
                    "Abend",
                )
            else:
                _LOGGER.info(
                    "Abend: keine Bewässerung (Defizit %.2f, Regen %.2f, erwartet %.2f mm)",
                    self.defizit, regen, erwartet,
                )
        finally:
            self._abend_planen()

    # ------------------------------------------------------------------ Bewässern
    async def bewaessern(self, dauer_s: int, gutschrift_mm: float, art: str) -> None:
        """Ventil für ``dauer_s`` öffnen und danach das Defizit verringern.

        Ist die Automatik aus, wird nur simuliert: kein Schalten, das Defizit
        wird aber wie in Node-RED nach Ablauf verringert.
        """
        if self.laeuft:
            _LOGGER.debug("%s übersprungen, es läuft bereits eine Bewässerung", art)
            return
        if art != "Manuell" and self.regnet():
            _LOGGER.info("%s übersprungen, es regnet", art)
            return
        max_s = int(self.k[CONF_MAX_LAUFZEIT]) * 60
        dauer_s = max(1, min(int(dauer_s), max_s))
        self.laeuft = True
        self._lauf_gutschrift = gutschrift_mm
        self._lauf_start = dt_util.utcnow()
        self._lauf_dauer_s = dauer_s
        self.letzte_art = art if self.automatik else f"{art} (simuliert)"
        _LOGGER.info("Bewässerung %s für %s s", self.letzte_art, dauer_s)
        if self.automatik:
            await self._ventil(True)
        self._ende_handle = async_call_later(self.hass, dauer_s, self._lauf_ende)
        self.melden()

    async def _lauf_ende(self, _jetzt: datetime) -> None:
        self._ende_handle = None
        if self._ventil_von_uns:
            await self._ventil(False)
        self.laeuft = False
        self.letzte_bewaesserung = dt_util.utcnow()
        self.setze_defizit(self.defizit - self._lauf_gutschrift)

    async def _lauf_abbrechen(self, grund: str) -> None:
        """Laufende Bewässerung vorzeitig beenden, Gutschrift anteilig."""
        if not self.laeuft:
            return
        if self._ende_handle:
            self._ende_handle()
            self._ende_handle = None
        gelaufen = (dt_util.utcnow() - self._lauf_start).total_seconds() if self._lauf_start else 0
        anteil = max(0.0, min(1.0, gelaufen / self._lauf_dauer_s)) if self._lauf_dauer_s else 0.0
        if self._ventil_von_uns:
            await self._ventil(False)
        self.laeuft = False
        self.letzte_bewaesserung = dt_util.utcnow()
        self.letzte_art = f"{self.letzte_art}, abgebrochen ({grund})"
        _LOGGER.info("Bewässerung abgebrochen (%s) nach %.0f s", grund, gelaufen)
        self.setze_defizit(self.defizit - self._lauf_gutschrift * anteil)

    async def _ventil(self, auf: bool) -> None:
        entity_id = self.k[CONF_VENTIL]
        domain = entity_id.split(".", 1)[0]
        if domain == "valve":
            service = "open_valve" if auf else "close_valve"
        else:
            service = "turn_on" if auf else "turn_off"
        try:
            await self.hass.services.async_call(
                domain, service, {"entity_id": entity_id}, blocking=True
            )
            self._ventil_von_uns = auf
        except Exception:
            _LOGGER.exception("Ventil %s konnte nicht %s werden", entity_id,
                              "geöffnet" if auf else "geschlossen")

    def ventil_offen(self) -> bool:
        zustand = self.hass.states.get(self.k[CONF_VENTIL])
        return bool(zustand and zustand.state in (STATE_ON, STATE_OPEN, STATE_OPENING))


def _zeit(wert: str | time) -> time:
    if isinstance(wert, time):
        return wert
    teile = [int(x) for x in str(wert).split(":")]
    while len(teile) < 3:
        teile.append(0)
    return time(teile[0], teile[1], teile[2])

