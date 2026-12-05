"""Konstanten der Wasserbilanz-Bewässerung."""

from __future__ import annotations

DOMAIN = "wasserbilanz"

# Entitäten (Einrichtung)
CONF_VENTIL = "ventil"
CONF_TEMPERATUR = "temperatur"
CONF_LUFTFEUCHTE = "luftfeuchte"
CONF_REGEN_HEUTE = "regen_heute"
CONF_SONNENHOEHE = "sonnenhoehe"
CONF_UV_INDEX = "uv_index"
CONF_WETTER = "wetter"
CONF_REGEN_VORHERSAGE = "regen_vorhersage"
CONF_REGENRATE = "regenrate"

ENTITAETEN_PFLICHT = (CONF_VENTIL, CONF_TEMPERATUR, CONF_LUFTFEUCHTE, CONF_REGEN_HEUTE)
ENTITAETEN_OPTIONAL = (
    CONF_SONNENHOEHE, CONF_UV_INDEX, CONF_WETTER, CONF_REGEN_VORHERSAGE, CONF_REGENRATE,
)

# Parameter (Optionen) mit Standardwerten aus dem Node-RED-Flow
CONF_INTERVALL = "intervall_min"
CONF_VERDUNSTUNGSFAKTOR = "verdunstungsfaktor"
CONF_BODENART = "bodenart"
CONF_BODEN_MM_H = "boden_mm_pro_stunde"
CONF_MAX_UEBERSCHUSS = "max_ueberschuss_mm"
CONF_WURZELTIEFE = "wurzeltiefe_cm"
CONF_TAGESABSCHLUSS = "tagesabschluss_zeit"

CONF_ABEND_AKTIV = "abend_aktiv"
CONF_ABEND_VERSATZ = "abend_versatz_min"
CONF_ABEND_SCHWELLE = "abend_schwelle_mm"
CONF_ABEND_DAUER = "abend_dauer_min"
CONF_ABEND_GUTSCHRIFT = "abend_gutschrift_mm"

CONF_TROCKEN_AKTIV = "trocken_aktiv"
CONF_TROCKEN_VON = "trocken_von_stunde"
CONF_TROCKEN_BIS = "trocken_bis_stunde"
CONF_TROCKEN_SCHWELLE = "trocken_schwelle_mm"
CONF_TROCKEN_DAUER = "trocken_dauer_s"
CONF_TROCKEN_GUTSCHRIFT = "trocken_gutschrift_mm"

CONF_MAX_LAUFZEIT = "max_laufzeit_min"
CONF_REGENSTOPP = "regenstopp_mm_h"

STANDARD = {
    CONF_INTERVALL: 10,
    CONF_VERDUNSTUNGSFAKTOR: 1.0,
    CONF_BODENART: "eigener_wert",
    CONF_BODEN_MM_H: 3.0,
    CONF_MAX_UEBERSCHUSS: 10.0,
    CONF_WURZELTIEFE: 10,
    CONF_TAGESABSCHLUSS: "23:55:00",
    CONF_ABEND_AKTIV: True,
    CONF_ABEND_VERSATZ: 30,
    CONF_ABEND_SCHWELLE: 10.0,
    CONF_ABEND_DAUER: 10,
    CONF_ABEND_GUTSCHRIFT: 10.0,
    CONF_TROCKEN_AKTIV: True,
    CONF_TROCKEN_VON: 13,
    CONF_TROCKEN_BIS: 17,
    CONF_TROCKEN_SCHWELLE: 5.0,
    CONF_TROCKEN_DAUER: 90,
    CONF_TROCKEN_GUTSCHRIFT: 1.5,
    CONF_MAX_LAUFZEIT: 20,
    CONF_REGENSTOPP: 0.5,
}

# Bodenarten: (Wasseraufnahme in l/m² pro Stunde = mm/h,
#              nutzbare Feldkapazität in l/m² je 10 cm Boden = mm/dm).
# Richtwerte für bewachsenen Gartenboden: Aufnahme nach FAO (Irrigation Water
# Management, Training Manual 1), Feldkapazität nach KA5. "eigener_wert" nimmt
# boden_mm_pro_stunde und max_ueberschuss_mm unverändert.
BODENARTEN: dict[str, tuple[float, float] | None] = {
    "eigener_wert": None,
    "sand": (30.0, 10.0),
    "lehmiger_sand": (25.0, 15.0),
    "sandiger_lehm": (20.0, 17.0),
    "lehm": (15.0, 18.0),
    "schluffiger_lehm": (10.0, 22.0),
    "toniger_lehm": (7.0, 16.0),
    "lehmiger_ton": (5.0, 14.0),
    "ton": (3.0, 13.0),
    "verdichtet": (1.5, 10.0),
}


def _bodenwerte(konfig: dict) -> tuple[float, float] | None:
    return BODENARTEN.get(konfig.get(CONF_BODENART) or "eigener_wert")


def wasseraufnahme(konfig: dict) -> float:
    """Wirksame Wasseraufnahme des Bodens in mm/h (l/m² pro Stunde)."""
    werte = _bodenwerte(konfig)
    return float(werte[0] if werte else konfig[CONF_BODEN_MM_H])


def speicher(konfig: dict) -> float:
    """Wie viel Regen der Wurzelraum als Vorrat hält, in mm (l/m²)."""
    werte = _bodenwerte(konfig)
    if werte is None:
        return abs(float(konfig[CONF_MAX_UEBERSCHUSS]))
    tiefe_dm = float(konfig.get(CONF_WURZELTIEFE, 10)) / 10.0
    return round(werte[1] * tiefe_dm, 1)


SIGNAL_UPDATE = f"{DOMAIN}_update_{{}}"
