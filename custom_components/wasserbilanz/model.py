"""Rechenlogik der Wasserbilanz – ohne Abhängigkeit von Home Assistant.

Übernommen aus dem Node-RED-Flow „Sprinklersteuerung“:
- Verdunstung („magic_calc“, Berechnung des Sprinklerbedarfs)
- Regenanrechnung („Regen anrechnen“: nur was der Boden aufnehmen kann)
- Tagesabschluss („Abzug der Regenmenge vom Sprinklerbedarf“)
- Entscheidungen für Abend- und Trockenheitsbewässerung
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

STUNDE_S = 3600.0


def verdunstung_mm(
    temperatur: float,
    luftfeuchte: float,
    sonnenhoehe_grad: float,
    uv_index: float,
    intervall_min: float,
    faktor: float = 1.0,
) -> float:
    """Verdunstung in mm für ein Intervall.

    Die Node-RED-Formel liefert einen Stundenwert (ws + wl), der alle
    10 Minuten zu einem Sechstel aufaddiert wird. Hier wird er auf das
    eingestellte Intervall umgerechnet und mit ``faktor`` skaliert.
    """
    if luftfeuchte is None or luftfeuchte <= 0:
        raise ValueError("Luftfeuchte muss größer als 0 sein")

    # Luftverdunstung
    t = 8.13 * temperatur / 18.02
    wl = t * math.log(100.0 / luftfeuchte) / 44.0
    wl = max(wl, 0.0)

    # Sonnenverdunstung (Node-RED rechnete mit pi = 3.14)
    e = 2.64 * uv_index / 2.0
    ws = 2.0 * e / 44.0 * math.sin(sonnenhoehe_grad * 3.14 / 180.0)
    ws = max(ws, 0.0)

    return (ws + wl) * intervall_min / 60.0 * faktor


@dataclass
class Regenanrechnung:
    """Rechnet vom Tagesregen nur an, was der Boden aufnehmen kann.

    Pro gleitender Stunde zählen höchstens ``max_pro_stunde`` mm; der Rest
    fließt ab. Der Tageszähler der Wetterstation wird um Mitternacht
    zurückgesetzt, das wird am Rückgang des Zählers erkannt.
    """

    max_pro_stunde: float = 3.0
    gesamt: float | None = None
    zeit: float | None = None
    summe: float = 0.0
    fenster: list[tuple[float, float]] = field(default_factory=list)

    def aktualisieren(self, gesamt_mm: float, jetzt_ts: float, stunde_des_tages: int) -> float:
        """Neuen Stand des Tagesregens verarbeiten; gibt die angerechnete Summe zurück."""
        if gesamt_mm is None or gesamt_mm < 0 or not math.isfinite(gesamt_mm):
            return self.summe

        if self.gesamt is None or self.zeit is None:
            # Nach einem Neustart fehlt der Verlauf: vorsichtig schätzen
            stunden = max(1, stunde_des_tages)
            self.summe = min(gesamt_mm, self.max_pro_stunde * stunden)
            self.fenster = []
        else:
            if gesamt_mm < self.gesamt:
                # Tageszähler wurde um Mitternacht zurückgesetzt
                self.gesamt = 0.0
                self.summe = 0.0
            neu = gesamt_mm - self.gesamt
            # Nach einer Messlücke darf entsprechend mehr versickert sein
            grenze = self.max_pro_stunde * max(1.0, (jetzt_ts - self.zeit) / STUNDE_S)
            self.fenster = [(z, mm) for z, mm in self.fenster if jetzt_ts - z < STUNDE_S]
            belegt = sum(mm for _, mm in self.fenster)
            mm = max(0.0, min(neu, grenze - belegt))
            if mm > 0:
                self.fenster.append((jetzt_ts, mm))
            self.summe += mm

        self.gesamt = gesamt_mm
        self.zeit = jetzt_ts
        return self.summe

    def angerechnet(self, tagesregen_mm: float | None) -> float:
        """Angerechneter Regen, nie mehr als tatsächlich gefallen ist."""
        regen = tagesregen_mm if tagesregen_mm is not None and tagesregen_mm > 0 else 0.0
        if self.gesamt is None:
            return regen
        return min(regen, self.summe)


def vorhersage_anrechenbar(stundenwerte: list[float | None], max_pro_stunde: float) -> float:
    """Erwarteten Regen anrechnen: je Vorhersagestunde höchstens ``max_pro_stunde`` mm.

    Bei Starkregen versickert nur, was der Boden pro Stunde aufnimmt; der Rest
    fließt ab und darf eine Bewässerung nicht verhindern.
    """
    summe = 0.0
    for mm in stundenwerte:
        if mm is None or not math.isfinite(mm) or mm <= 0:
            continue
        summe += min(mm, max_pro_stunde)
    return summe


def tagesabschluss(defizit: float, angerechneter_regen: float, max_ueberschuss: float) -> float:
    """Regen vom Defizit abziehen; ein Überschuss wird auf ``max_ueberschuss`` begrenzt."""
    wert = defizit - angerechneter_regen
    return max(wert, -abs(max_ueberschuss))


def abendbewaesserung_noetig(
    defizit: float, regen_heute: float, regen_erwartet: float, schwelle: float
) -> bool:
    """Bewässern, wenn das Defizit abzüglich Regen und Vorhersage über der Schwelle liegt."""
    return (defizit - (regen_erwartet + regen_heute)) > schwelle


def trockenheit_noetig(defizit: float, schwelle: float) -> bool:
    """Zusätzliche kurze Bewässerung bei extremer Trockenheit."""
    return defizit > schwelle
