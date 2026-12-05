"""Tests der Wasserbilanz-Bewässerung in einer Home-Assistant-Testumgebung."""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.wasserbilanz.const import DOMAIN

VENTIL = "input_boolean.sprinkler"
DATEN = {
    "ventil": VENTIL,
    "temperatur": "sensor.temp",
    "luftfeuchte": "sensor.feuchte",
    "regen_heute": "sensor.regen",
    "sonnenhoehe": "sensor.sonne",
    "uv_index": "sensor.uv",
    "regen_vorhersage": "sensor.vorhersage",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


async def _messwerte(hass, temp=25, feuchte=40, regen=0, sonne=45, uv=6, vorhersage=0):
    for eid, wert in (
        ("sensor.temp", temp), ("sensor.feuchte", feuchte), ("sensor.regen", regen),
        ("sensor.sonne", sonne), ("sensor.uv", uv), ("sensor.vorhersage", vorhersage),
    ):
        hass.states.async_set(eid, str(wert))
    await hass.async_block_till_done()


async def _einrichten(hass: HomeAssistant, optionen: dict | None = None) -> MockConfigEntry:
    await async_setup_component(hass, "input_boolean", {"input_boolean": {"sprinkler": None}})
    await _messwerte(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="Garten", data=DATEN, options=optionen or {})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _eid(hass, schluessel: str) -> str:
    from homeassistant.helpers import entity_registry as er
    reg = er.async_get(hass)
    for e in reg.entities.values():
        if e.platform == DOMAIN and e.unique_id.endswith("_" + schluessel):
            return e.entity_id
    raise KeyError(schluessel)


def _defizit(hass) -> float:
    return float(hass.states.get(_eid(hass, "defizit")).state)


async def test_einrichtungsdialog(hass: HomeAssistant) -> None:
    await async_setup_component(hass, "input_boolean", {"input_boolean": {"sprinkler": None}})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Garten", **DATEN})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Garten"
    assert result["data"]["ventil"] == VENTIL


async def test_optionen(hass: HomeAssistant) -> None:
    entry = await _einrichten(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    ohne_uv = {k: v for k, v in DATEN.items() if k != "uv_index"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], ohne_uv)
    assert result["step_id"] == "parameter"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "intervall_min": 5, "verdunstungsfaktor": 1.2, "bodenart": "lehm", "boden_mm_pro_stunde": 4,
            "max_ueberschuss_mm": 8, "tagesabschluss_zeit": "23:50:00", "abend_aktiv": True,
            "abend_versatz_min": 30, "abend_schwelle_mm": 10, "abend_dauer_min": 10,
            "abend_gutschrift_mm": 10, "trocken_aktiv": False, "trocken_von_stunde": 13,
            "trocken_bis_stunde": 17, "trocken_schwelle_mm": 5, "trocken_dauer_s": 90,
            "trocken_gutschrift_mm": 1.5, "max_laufzeit_min": 20,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["uv_index"] is None  # geleertes optionales Feld
    assert entry.runtime_data.k["verdunstungsfaktor"] == 1.2
    assert entry.runtime_data.regen.max_pro_stunde == 15.0  # Lehm, eigener Wert ignoriert


def test_wasseraufnahme() -> None:
    from custom_components.wasserbilanz.const import STANDARD, wasseraufnahme

    assert wasseraufnahme(STANDARD) == 3.0  # Standard = bisheriges Verhalten
    assert wasseraufnahme({**STANDARD, "bodenart": "sand"}) == 30.0
    assert wasseraufnahme({**STANDARD, "boden_mm_pro_stunde": 8}) == 8.0
    assert wasseraufnahme({"boden_mm_pro_stunde": 4}) == 4.0  # alte Einträge ohne Bodenart


async def test_entitaeten_und_verdunstung(hass: HomeAssistant) -> None:
    await _einrichten(hass)
    assert hass.states.get(_eid(hass, "automatik")).state == "off"
    assert _defizit(hass) == 0
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=11))
    await hass.async_block_till_done()
    assert _defizit(hass) > 0


async def test_simulation_schaltet_nicht(hass: HomeAssistant) -> None:
    entry = await _einrichten(hass)
    await hass.services.async_call("number", "set_value", {"entity_id": _eid(hass, "defizit"), "value": 20}, blocking=True)
    await hass.services.async_call("button", "press", {"entity_id": _eid(hass, "jetzt_bewaessern")}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(VENTIL).state == "off"
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=11))
    await hass.async_block_till_done()
    assert entry.runtime_data.letzte_art == "Manuell (simuliert)"
    assert entry.runtime_data.laeuft is False


async def test_automatik_schaltet_und_schreibt_gut(hass: HomeAssistant) -> None:
    entry = await _einrichten(hass, {"intervall_min": 60})
    await hass.services.async_call("switch", "turn_on", {"entity_id": _eid(hass, "automatik")}, blocking=True)
    await hass.services.async_call("number", "set_value", {"entity_id": _eid(hass, "defizit"), "value": 20}, blocking=True)
    await entry.runtime_data.bewaessern(60, 10.0, "Test")
    await hass.async_block_till_done()
    assert hass.states.get(VENTIL).state == "on"
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()
    assert hass.states.get(VENTIL).state == "off"
    assert _defizit(hass) == pytest.approx(10.0, abs=0.01)
    assert hass.states.get(_eid(hass, "letzte_bewaesserung")).state not in ("unknown", None)


async def test_max_laufzeit_begrenzt(hass: HomeAssistant) -> None:
    entry = await _einrichten(hass, {"max_laufzeit_min": 1, "intervall_min": 60})
    await hass.services.async_call("switch", "turn_on", {"entity_id": _eid(hass, "automatik")}, blocking=True)
    await entry.runtime_data.bewaessern(3600, 1.0, "Test")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
    await hass.async_block_till_done()
    assert hass.states.get(VENTIL).state == "off"


async def test_automatik_aus_schliesst_ventil(hass: HomeAssistant) -> None:
    entry = await _einrichten(hass)
    await hass.services.async_call("switch", "turn_on", {"entity_id": _eid(hass, "automatik")}, blocking=True)
    await entry.runtime_data.bewaessern(600, 10.0, "Test")
    await hass.async_block_till_done()
    assert hass.states.get(VENTIL).state == "on"
    await hass.services.async_call("switch", "turn_off", {"entity_id": _eid(hass, "automatik")}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(VENTIL).state == "off"


async def test_abendentscheidung(hass: HomeAssistant) -> None:
    entry = await _einrichten(hass, {"intervall_min": 60})
    s = entry.runtime_data
    s.setze_defizit(15)
    await _messwerte(hass, vorhersage=6)  # 15 − 6 = 9 ≤ 10: nicht bewässern
    await s._abend(dt_util.utcnow())
    assert s.laeuft is False
    await _messwerte(hass, vorhersage=2)  # 15 − 2 = 13 > 10: bewässern
    await s._abend(dt_util.utcnow())
    assert s.laeuft is True
    assert s.naechster_abendstart is not None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_tagesabschluss_und_unload(hass: HomeAssistant) -> None:
    entry = await _einrichten(hass, {"intervall_min": 60})
    s = entry.runtime_data
    s.setze_defizit(2)
    s.regen.gesamt, s.regen.summe = 30.0, 30.0  # 30 mm angerechnet, Überschuss max. 10
    await _messwerte(hass, regen=30)
    await s._tagesabschluss(dt_util.utcnow())
    assert _defizit(hass) == -10
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_starkregen_gemessen() -> None:
    """25 mm Gewitter in 20 Minuten: bei 3 l/m²·h zählen in dieser Stunde nur 3 mm."""
    from custom_components.wasserbilanz.model import Regenanrechnung

    r = Regenanrechnung(max_pro_stunde=3.0)
    t0 = 1_000_000.0
    r.aktualisieren(0.0, t0, 14)
    r.aktualisieren(12.0, t0 + 600, 14)
    r.aktualisieren(25.0, t0 + 1200, 14)
    assert r.summe == pytest.approx(3.0)
    r.aktualisieren(25.0, t0 + 3700, 15)  # danach kein Regen mehr: nichts kommt nach
    assert r.summe == pytest.approx(3.0)
    assert r.angerechnet(25.0) == pytest.approx(3.0)


def test_landregen_gemessen() -> None:
    """2 mm pro Stunde über 5 Stunden: alles versickert."""
    from custom_components.wasserbilanz.model import Regenanrechnung

    r = Regenanrechnung(max_pro_stunde=3.0)
    t0 = 1_000_000.0
    r.aktualisieren(0.0, t0, 8)
    for i in range(1, 31):  # alle 10 min
        r.aktualisieren(i * 2.0 / 6, t0 + i * 600, 8)
    assert r.summe == pytest.approx(10.0)


def test_vorhersage_anrechenbar() -> None:
    from custom_components.wasserbilanz.model import vorhersage_anrechenbar

    # Gewitter: 20 mm in einer Stunde, sonst trocken
    assert vorhersage_anrechenbar([0, 0, 20, 0, None], 3.0) == 3.0
    # Landregen 1 mm/h über 6 Stunden
    assert vorhersage_anrechenbar([1] * 6, 3.0) == 6.0


async def test_abend_starkregen_vorhersage(hass: HomeAssistant) -> None:
    """Angesagtes Gewitter (20 mm in 1 h) verhindert die Abendbewässerung nicht mehr."""
    from homeassistant.core import SupportsResponse

    stunde = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)

    async def vorhersage(call):
        return {
            "weather.test": {
                "forecast": [
                    {"datetime": (stunde + timedelta(hours=h)).isoformat(), "precipitation": 20 if h == 3 else 0}
                    for h in range(1, 30)
                ]
            }
        }

    hass.services.async_register("weather", "get_forecasts", vorhersage, supports_response=SupportsResponse.ONLY)
    hass.states.async_set("weather.test", "rainy")
    entry = await _einrichten(hass, {"intervall_min": 60, "wetter": "weather.test"})
    s = entry.runtime_data
    s.setze_defizit(15)
    await _messwerte(hass, vorhersage=20)  # Sensor meldet 20 mm in 24 h
    await s._abend(dt_util.utcnow())
    # 15 − 3 (Gewitterstunde auf 3 mm begrenzt) = 12 > 10: bewässern
    assert s.regen_erwartet == 3.0
    assert s.laeuft is True
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_speicher() -> None:
    from custom_components.wasserbilanz.const import STANDARD, speicher

    assert speicher(STANDARD) == 10.0  # Eigener Wert: bisheriges Verhalten
    assert speicher({**STANDARD, "bodenart": "sand"}) == 10.0  # 10 l/m² je 10 cm × 10 cm
    assert speicher({**STANDARD, "bodenart": "lehm", "wurzeltiefe_cm": 30}) == 54.0
    assert speicher({"max_ueberschuss_mm": 8}) == 8.0  # alte Einträge ohne Bodenart


async def test_tagesabschluss_bodenart(hass: HomeAssistant) -> None:
    """Lehm, Rasen 15 cm: 27 l/m² Vorrat; 40 mm Landregen über den Tag bleiben bis −27."""
    entry = await _einrichten(hass, {"intervall_min": 60, "bodenart": "lehm", "wurzeltiefe_cm": 15})
    s = entry.runtime_data
    s.setze_defizit(0)
    s.regen.gesamt, s.regen.summe = 40.0, 40.0
    await _messwerte(hass, regen=40)
    await s._tagesabschluss(dt_util.utcnow())
    assert _defizit(hass) == -27
    assert s.regen.max_pro_stunde == 15.0
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_intensitaet_wolkenbruch() -> None:
    """10 Minuten mit 18 mm/h (3 mm) auf Ton (3 mm/h): nur ein Sechstel versickert."""
    from custom_components.wasserbilanz.model import Regenanrechnung, Regenintensitaet

    i = Regenintensitaet(max_pro_stunde=3.0)
    r = Regenanrechnung(max_pro_stunde=3.0)
    t0 = 1_000_000.0
    r.aktualisieren(0.0, t0, 14)
    i.messen(0.0, t0)
    i.messen(18.0, t0 + 60)
    i.messen(0.0, t0 + 660)
    assert i.anteil() == pytest.approx(1 / 6)
    r.aktualisieren(3.0, t0 + 700, 14, i.anteil())
    assert r.summe == pytest.approx(0.5)


def test_intensitaet_landregen() -> None:
    """2 mm/h bleibt unter der Aufnahme: alles versickert."""
    from custom_components.wasserbilanz.model import Regenintensitaet

    i = Regenintensitaet(max_pro_stunde=3.0)
    i.messen(2.0, 0.0)
    i.messen(2.0, 3600.0)
    assert i.anteil() == pytest.approx(1.0)
    i.abschliessen()
    assert i.anteil() is None


async def test_regenrate_sofort_angerechnet(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.rate", "0")
    entry = await _einrichten(hass, {"intervall_min": 60, "regenrate": "sensor.rate", "bodenart": "lehm"})
    s = entry.runtime_data
    t0 = dt_util.utcnow()
    hass.states.async_set("sensor.rate", "30")  # Wolkenbruch, Lehm nimmt 15 mm/h auf
    await hass.async_block_till_done()
    s.intensitaet.messen(30.0, t0.timestamp())
    s.intensitaet.messen(30.0, t0.timestamp() + 600)  # 10 Minuten
    hass.states.async_set("sensor.regen", "5")
    await hass.async_block_till_done()
    # ohne Rechenintervall sofort angerechnet, nur die Hälfte versickert
    assert s.angerechneter_regen == pytest.approx(2.5, abs=0.1)
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_regenstopp(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.rate", "0")
    entry = await _einrichten(hass, {"intervall_min": 60, "regenrate": "sensor.rate"})
    s = entry.runtime_data
    await hass.services.async_call("switch", "turn_on", {"entity_id": _eid(hass, "automatik")}, blocking=True)
    s.setze_defizit(20)
    await s.bewaessern(600, 10.0, "Abend")
    await hass.async_block_till_done()
    assert hass.states.get(VENTIL).state == "on"
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=1))
    hass.states.async_set("sensor.rate", "2")  # es fängt an zu regnen
    await hass.async_block_till_done()
    assert hass.states.get(VENTIL).state == "off"
    assert s.laeuft is False
    assert "abgebrochen" in s.letzte_art
    assert 10.0 <= s.defizit <= 20.0  # nur anteilig gutgeschrieben
    # solange es regnet: kein automatischer Start, manuell schon
    await s.bewaessern(600, 10.0, "Trockenheit")
    assert s.laeuft is False
    await s.bewaessern(60, 1.0, "Manuell")
    assert s.laeuft is True
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_vorhersage_gleich_beim_start(hass: HomeAssistant) -> None:
    entry = await _einrichten(hass, {"intervall_min": 60})
    assert entry.runtime_data.regen_erwartet == 0.0  # nicht erst nach dem ersten Intervall
    assert await hass.config_entries.async_unload(entry.entry_id)
