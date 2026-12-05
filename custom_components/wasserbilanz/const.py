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

ENTITAETEN_PFLICHT = (CONF_VENTIL, CONF_TEMPERATUR, CONF_LUFTFEUCHTE, CONF_REGEN_HEUTE)
ENTITAETEN_OPTIONAL = (CONF_SONNENHOEHE, CONF_UV_INDEX, CONF_WETTER, CONF_REGEN_VORHERSAGE)

# Parameter (Optionen) mit Standardwerten aus dem Node-RED-Flow
CONF_INTERVALL = "intervall_min"
CONF_VERDUNSTUNGSFAKTOR = "verdunstungsfaktor"
CONF_BODENART = "bodenart"
CONF_BODEN_MM_H = "boden_mm_pro_stunde"
CONF_MAX_UEBERSCHUSS = "max_ueberschuss_mm"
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

STANDARD = {
    CONF_INTERVALL: 10,
    CONF_VERDUNSTUNGSFAKTOR: 1.0,
    CONF_BODENART: "eigener_wert",
    CONF_BODEN_MM_H: 3.0,
    CONF_MAX_UEBERSCHUSS: 10.0,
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
}

# Wasseraufnahme (Infiltration) je Bodenart in l/m² pro Stunde (= mm/h).
# Richtwerte für bewachsenen Gartenboden nach FAO (Irrigation Water Management,
# Training Manual 1) und KA5; "eigener_wert" nimmt den Wert aus boden_mm_pro_stunde.
BODENARTEN: dict[str, float | None] = {
    "eigener_wert": None,
    "sand": 30.0,
    "lehmiger_sand": 25.0,
    "sandiger_lehm": 20.0,
    "lehm": 15.0,
    "schluffiger_lehm": 10.0,
    "toniger_lehm": 7.0,
    "lehmiger_ton": 5.0,
    "ton": 3.0,
    "verdichtet": 1.5,
}


def wasseraufnahme(konfig: dict) -> float:
    """Wirksame Wasseraufnahme des Bodens in mm/h (l/m² pro Stunde)."""
    wert = BODENARTEN.get(konfig.get(CONF_BODENART) or "eigener_wert")
    return float(wert if wert is not None else konfig[CONF_BODEN_MM_H])


SIGNAL_UPDATE = f"{DOMAIN}_update_{{}}"
