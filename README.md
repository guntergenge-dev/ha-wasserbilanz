<img src="custom_components/wasserbilanz/brand/icon.png" alt="" width="96" align="right">

# Wasserbilanz-Bewässerung für Home Assistant

Bewässert den Garten nach einer einfachen Wasserbilanz: Die Integration rechnet laufend aus, wie viel Wasser durch Verdunstung fehlt, zieht den Regen ab, den der Boden aufnehmen kann, und öffnet das Ventil nur, wenn wirklich Bedarf besteht.

Die Logik stammt aus einem bewährten Node-RED-Flow („Sprinklersteuerung“) und rechnet identisch.

## Funktionsweise

| Schritt | Wann | Was passiert |
|---|---|---|
| Verdunstung | alle *Rechenintervall* Minuten (Standard 10) | Aus Temperatur, Luftfeuchte, Sonnenhöhe und UV-Index wird die Verdunstung berechnet und zum **Wasserdefizit** addiert. |
| Regenanrechnung | bei jedem Intervall | Vom Tagesregen zählt pro gleitender Stunde höchstens, was der Boden aufnehmen kann – je nach **Bodenart** (Standard: eigener Wert 3 l/m² pro Stunde); der Rest fließt ab. |
| Abendbewässerung | Beginn der Goldenen Stunde minus *Versatz* (Standard 30 min) | Bewässert *Dauer* Minuten (Standard 10), wenn Defizit − Regen heute − anrechenbarer Regen der nächsten 24 h größer als die *Schwelle* ist (Standard 10 mm). Danach sinkt das Defizit um die *Gutschrift* (Standard 10 mm). |
| Trockenheit | zu jeder vollen Stunde zwischen *von* und *bis* (Standard 13–17 Uhr) | Bei einem Defizit über der *Schwelle* (Standard 5 mm) kurz bewässern (Standard 90 s), danach Defizit − 1,5 mm. |
| Tagesabschluss | *Uhrzeit* (Standard 23:55) | Angerechneter Regen wird vom Defizit abgezogen; ein Überschuss ist auf den **Speicher** des Bodens begrenzt (siehe Bodenart; Standard 10 l/m²). |

### Starkregen

Bei Starkregen versickert nur ein Teil, der Rest fließt ab. Darum wird Regen **pro Stunde** höchstens bis zur Wasseraufnahme des Bodens angerechnet (siehe Bodenart):

- **Gemessen:** gleitendes 60-Minuten-Fenster über den Tageszähler. 25 mm Gewitter in 20 Minuten zählen bei Ton (3 l/m² pro Stunde) als 3 mm, 2 mm pro Stunde Landregen über fünf Stunden dagegen voll als 10 mm.
- **Mit Regenrate (optional):** Statt nur das Stundenfenster zu begrenzen, wird pro Moment gerechnet: Regnet es stärker als der Boden aufnimmt, fließt der Überschuss ab. 10 Minuten Wolkenbruch mit 18 mm/h (3 mm) zählen auf Ton (3 mm/h) dann nur 0,5 mm statt 3 mm. Die Menge selbst kommt weiter vom Tageszähler; Regen wird sofort angerechnet, nicht erst im nächsten Rechenintervall.
- **Vorhersage:** Ist eine Wetter-Entität mit Stundenvorhersage eingestellt, wird jede Stunde der nächsten 24 h einzeln begrenzt. Ein angesagtes Gewitter mit 20 mm verhindert so die Abendbewässerung nicht mehr. Der Vorhersage-Sensor bleibt Obergrenze. Ohne Stundenwerte zählt die 24-h-Summe höchstens mit 24 vollen Stunden.

### Regenstopp

Mit Regenrate startet ab *Regenstopp ab Regenrate* (Standard 0,5 mm/h) kein automatischer Lauf (Abend, Trockenheit). Fängt es während eines Laufs an zu regnen, schließt das Ventil sofort und das Defizit sinkt nur anteilig zur gelaufenen Zeit. „Jetzt bewässern“ startet immer. 0 schaltet den Regenstopp aus.

Verdunstungsformel (Stundenwert, auf das Intervall umgerechnet und mit dem *Verdunstungsfaktor* skaliert):

```
wl = max(0, (8,13 · T / 18,02) · ln(100 / rF) / 44)          Luft
ws = max(0, 2 · (2,64 · UV / 2) / 44 · sin(Sonnenhöhe))       Sonne
Verdunstung pro Intervall = (wl + ws) · Intervall / 60 · Faktor
```

## Entitäten

| Entität | Bedeutung |
|---|---|
| `number.<name>_wasserdefizit` | Fehlende Wassermenge in mm (positiv = zu trocken). Lässt sich von Hand setzen. |
| `switch.<name>_automatik` | **An:** Ventil wird geschaltet. **Aus (Standard):** Es wird nur simuliert – das Defizit wird fortgeschrieben, aber nichts geschaltet. |
| `button.<name>_jetzt_bewaessern` | Startet sofort einen Lauf mit den Abend-Einstellungen. |
| `sensor.<name>_verdunstung_heute` | Seit dem letzten Tagesabschluss verdunstet (mm). |
| `sensor.<name>_regen_angerechnet` | Heute angerechneter Regen (mm). |
| `sensor.<name>_regen_erwartet_anrechenbar_24_h` | Anrechenbarer Regen der nächsten 24 h (Stundenwerte begrenzt), alle 30 min aktualisiert. |
| `sensor.<name>_letzte_bewaesserung` / `_art_der_letzten_bewaesserung` | Zeitpunkt und Art (Abend, Trockenheit, Manuell; „simuliert“ bei Automatik aus). |
| `sensor.<name>_naechster_abendstart` | Geplanter Start der nächsten Abendbewässerung. |

## Installation

**HACS:** Dieses Repository als benutzerdefiniertes Repository (Typ *Integration*) hinzufügen, „Wasserbilanz-Bewässerung“ installieren und Home Assistant neu starten.

**Manuell:** Den Ordner `custom_components/wasserbilanz` nach `config/custom_components/` kopieren und neu starten.

Danach: *Einstellungen → Geräte & Dienste → Integration hinzufügen → Wasserbilanz-Bewässerung*.

## Einrichtung

Bei der Einrichtung werden die Entitäten gewählt:

| Feld | Pflicht | Beispiel |
|---|---|---|
| Ventil oder Schalter | ja | `switch.…`, `valve.…` oder `input_boolean.…` |
| Außentemperatur | ja | °C |
| Relative Luftfeuchte | ja | % |
| Regenmenge heute | ja | Tageszähler in mm, der um Mitternacht auf 0 geht |
| Sonnenhöhe | nein | sonst `sun.sun` (Attribut `elevation`) |
| UV-Index lokal | nein | Wetterstation |
| Wetter-Entität | nein | Ersatz für den UV-Index (Attribut `uv_index`) und stündliche Regenvorhersage für Starkregen |
| Regenvorhersage 24 h | nein | mm |
| Regenrate | nein | mm/h der Wetterstation – macht die Regenanrechnung genauer und schneller, ermöglicht den Regenstopp |

### Bodenart

Die Bodenart bestimmt zwei Dinge:

1. **Wasseraufnahme:** wie viel Regen pro Stunde versickert. Mehr fließt ab, vor allem bei Starkregen.
2. **Speicher:** wie viel Regen der Wurzelraum als Vorrat hält, also wie weit das Defizit beim Tagesabschluss ins Minus gehen darf. Speicher = nutzbare Feldkapazität × **Wurzeltiefe** (Rasen 10–15 cm, Beete 20–30 cm, Sträucher 40–60 cm).

| Bodenart | Aufnahme (l/m² pro Stunde) | Speicher (l/m² je 10 cm) |
|---|---|---|
| Sand | 30 | 10 |
| Lehmiger Sand | 25 | 15 |
| Sandiger Lehm | 20 | 17 |
| Lehm | 15 | 18 |
| Schluffiger Lehm | 10 | 22 |
| Toniger Lehm | 7 | 16 |
| Lehmiger Ton | 5 | 14 |
| Ton | 3 | 13 |
| Verdichteter Boden / Rasen auf Ton | 1,5 | 10 |
| Eigener Wert | frei, Standard 3 | frei, Standard 10 l/m² gesamt |

Beispiel Lehm, Rasen 15 cm: Ein Gewitter mit 25 mm in 20 Minuten zählt nur 15 mm, und es werden höchstens 27 l/m² als Vorrat gespeichert.

Richtwerte für bewachsenen Gartenboden: Aufnahme nach FAO (*Irrigation Water Management*), Feldkapazität nach KA5. 1 l/m² = 1 mm Regen. Mit der Spatenprobe lässt sich die Bodenart grob bestimmen: Sand rieselt, Lehm lässt sich formen und bricht, Ton ist glänzend und knetbar. Wer es genau wissen will, gießt 10 l auf 1 m² und misst, wie lange es dauert, bis nichts mehr steht.

Alle Parameter aus der Tabelle oben lassen sich danach unter **Konfigurieren** ändern, ebenso die Entitäten. Zusätzlich gibt es eine **höchste Laufzeit** (Standard 20 min), die kein Lauf überschreitet.

## Dashboard

In [`dashboard/bewaesserung.yaml`](dashboard/bewaesserung.yaml) liegt eine fertige Vorlage (Sections-Ansicht): Wasserdefizit mit +/−-Tasten, Automatik, „Jetzt bewässern“ mit Rückfrage, nächster Abendstart, letzte Bewässerung, Wetter und ein 7-Tage-Verlauf.

Einfügen: *Einstellungen → Dashboards → Dashboard hinzufügen → Neues Dashboard von Grund auf*, dann im Dashboard *⋮ → Bearbeiten → ⋮ → Raw-Konfigurationseditor* und den Inhalt der Datei einfügen. Die Entitäts-IDs passen für den Gerätenamen „Bewässerung“ bei deutscher Systemsprache; die Wetter-Sensoren sind Platzhalter und müssen durch die eigenen ersetzt werden.

## Umstieg von Node-RED

1. Integration einrichten, **Automatik aus** lassen und ein paar Tage parallel laufen lassen. Das Wasserdefizit sollte dem bisherigen `input_number.missingwater` folgen.
2. Startwert übernehmen: aktuellen Wert von `input_number.missingwater` in das Wasserdefizit eintragen.
3. Node-RED-Flow deaktivieren, dann **Automatik einschalten**.

Nie beide gleichzeitig schalten lassen, sonst wird doppelt bewässert.

## Hinweise

- Startet Home Assistant neu, fehlt der Regenverlauf des Tages; wie im Node-RED-Flow wird dann vorsichtig geschätzt (höchstens *Boden mm/h* × vergangene Stunden).
- Wird die Automatik während eines Laufs ausgeschaltet, schließt das Ventil sofort.
- Tests: `pip install pytest-homeassistant-custom-component && pytest`
