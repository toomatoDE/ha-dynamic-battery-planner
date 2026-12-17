# Dynamischer Akku-Ladeplaner für Home Assistant

[English version](README.md)

Ein **Automations-Blueprint** für Home Assistant, der das Laden eines Hausakkus aus dem Netz
bei einem **dynamischen Stromtarif** plant (zum Beispiel Tibber-Preise im 15-Minuten-Takt).
Alle 15 Minuten entscheidet er, ob der Akku

- **aus dem Netz laden** soll (günstige Zeitslots),
- seine Ladung **halten** soll (das Netz versorgt das Haus, der Akku wird für teure Slots aufgespart) oder
- im normalen **Eigenverbrauch** laufen soll (der Akku deckt den Hausverbrauch).

Der Planer spricht den Wechselrichter nicht selbst an. Du hinterlegst die Aktionen, die deinen
Akku in diese drei Modi schalten, dadurch funktioniert er mit jedem Wechselrichter bzw. jeder
Integration. Optional veröffentlicht er den geplanten Verlauf als JSON für einen Plan-Sensor
oder das Dashboard.

![Preisdiagramm mit geplantem Ladefenster](docs/preview_price_chart.png)

## So funktioniert die Planung

Jeder Lauf betrachtet die **ganze bekannte Preiskurve**: heute, und sobald die Preise für
morgen veröffentlicht sind (bei Day-Ahead-Märkten gegen 13 Uhr), auch morgen.

1. Der Akkuinhalt zwischen Mindest-SoC und Ziel-SoC wird in 0,1-kWh-Schritte aufgeteilt.
2. Für jeden Preis-Slot kann der Planer Eigenverbrauch, Halten oder Netzladen wählen.
   - *Eigenverbrauch*: Der Akku deckt die angenommene Hauslast.
   - *Halten*: Das Netz deckt die Hauslast, der Akku behält seine Energie.
   - *Netzladen*: Das Netz deckt die Hauslast **und** lädt den Akku mit der eingestellten
     Ladeleistung. Ladeverluste werden über den Wirkungsgrad eingerechnet, und jede geladene
     kWh bekommt die Mindest-Marge als Sicherheitsaufschlag.
3. Per **dynamischer Programmierung** wird rückwärts vom Ende der bekannten Preise für jeden
   Füllstand der günstigste Weg berechnet. Restenergie am Ende wird mit dem günstigsten Preis
   der letzten 3 Stunden bewertet, weil sie später mindestens so viel spart.
4. Für den aktuellen Slot wird die günstigste Möglichkeit gewählt. Bei Gleichstand gilt
   Eigenverbrauch.

Dadurch landet die Energie im Akku automatisch in den teuersten Slots, und aus dem Netz wird
nur geladen, wenn die späteren Preise über *Ladepreis / Wirkungsgrad + Marge* liegen.

Weitere Regeln:

- **Flache Preise**: Ist der Unterschied zwischen höchstem und niedrigstem bekannten Preis
  kleiner als die Marge, bleibt der Planer im Eigenverbrauch.
- **Verbrauchspuffer**: In teuren Slots (Preis über *günstigster Preis / Wirkungsgrad +
  Marge*) rechnet der Planer mit dem Puffer (kW) mehr Hauslast, dadurch lädt er in den
  günstigen Slots etwas mehr nach.
- **PV-Überschuss**: Liegt die PV-Leistung mehr als 200 W über der Hauslast, wird aus
  *Halten* Eigenverbrauch, damit der Überschuss den Akku laden kann.
- **Keine Preise / SoC nicht verfügbar**: Eigenverbrauch.
- **Wallbox-Regel (optional)**: Lädt eine Wallbox im Spar-/Solarmodus mit mehr als 1 kW
  (oder ist seit weniger als 5 Minuten an) und deckt die PV die Hauslast nicht, wird aus
  Eigenverbrauch *Halten*, damit das Auto nicht den Hausakku leert. Netzladen bleibt erlaubt.
- **Plan-Ausgabe**: Dieselben Entscheidungsregeln laufen vorwärts über alle Slots und ergeben
  den geplanten Verlauf (nur zur Anzeige).

## Installation

**Manuell (funktioniert auch bei diesem privaten Repository):**
[blueprints/automation/dynamic_battery_planner.yaml](blueprints/automation/dynamic_battery_planner.yaml)
nach `config/blueprints/automation/toomatoDE/dynamic_battery_planner.yaml` kopieren und die
Automationen neu laden (oder Home Assistant neu starten).

**Import per URL** (erst möglich, wenn das Repository öffentlich ist):

[![Blueprint importieren](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FtoomatoDE%2Fha-dynamic-battery-planner%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fdynamic_battery_planner.yaml)

Danach eine neue Automation aus dem Blueprint *Dynamic battery planner* anlegen
(Einstellungen → Automationen & Szenen → Blueprints). Benötigt Home Assistant 2024.10 oder neuer.

## Eingaben

### Preise

| Eingabe | Standard | Beschreibung |
|---|---|---|
| `price_sensor` | – (Pflicht) | Sensor, dessen Attribute die Preis-Slots als Listen aus `{"start_time": "...", "price": 0.25}` enthalten (Preis pro kWh). |
| `price_attribute_today` | `prices` | Attribut mit den Preisen für heute. |
| `price_attribute_tomorrow` | `prices_morgen` | Attribut mit den Preisen für morgen. Leer lassen, wenn es keins gibt. |

Die Slot-Länge (15 min, 60 min, ...) wird aus den Zeitstempeln erkannt.

### Akku

| Eingabe | Standard | Beschreibung |
|---|---|---|
| `battery_soc_sensor` | – (Pflicht) | Ladestand des Akkus in %. Nimm den Wert, den der Wechselrichter mit seinem Mindest-SoC vergleicht. |
| `battery_capacity` | 10 kWh | Kapazität des Akkus. |
| `charge_power` | 3 kW | Leistung beim Laden aus dem Netz. |
| `efficiency` | 0.95 | Wirkungsgrad (Round-Trip, 0,95 = 95 %). |
| `min_soc` | 10 % | Mindest-SoC (fester Wert). |
| `min_soc_sensor` | – | Optionaler Sensor/Helfer mit dem Mindest-SoC, überschreibt den festen Wert. |
| `target_soc` | 100 % | Obergrenze des SoC fürs Netzladen. |
| `target_soc_entity` | – | Optionaler input_number/Sensor mit dem Ziel-SoC, überschreibt den festen Wert. |

### Planung

| Eingabe | Standard | Beschreibung |
|---|---|---|
| `house_load` | 1,2 kW | Angenommene durchschnittliche Hauslast, die der Akku decken soll. |
| `house_load_entity` | – | Optionale Entität mit der Hauslast in kW. |
| `margin` | 5 ct/kWh | Mindest-Marge, die auf jede aus dem Netz geladene kWh aufgeschlagen wird. |
| `margin_entity` | – | Optionale Entität mit der Marge in **EUR/kWh** (z. B. 0,05). |
| `buffer` | 0 kW | Verbrauchspuffer für teure Slots, 0 = aus. |
| `buffer_entity` | – | Optionale Entität mit dem Puffer in kW. |
| `pv_power_sensor` | – | Optionale aktuelle PV-Leistung in W (für die PV-Überschuss-Erkennung). |
| `load_power_sensor` | – | Optionale aktuelle Hauslast in W. |

### Schalter und Übersteuerungen (optional)

| Eingabe | Beschreibung |
|---|---|
| `enable_entity` | Wenn gesetzt und aus: Der Planer führt die Eigenverbrauch-Aktionen aus und stoppt. |
| `pause_entities` | Ist eine davon an, pausiert der Planer und führt die „pausiert“-Aktionen aus. |
| `immediate_charge_entity` | Solange an, pausiert der Planer komplett und ändert nichts. 10 s nach dem Ausschalten läuft er wieder. |
| `wallbox_charging_entity`, `wallbox_power_sensor`, `wallbox_eco_entity` | Wallbox-Regel (siehe oben). Leer lassen, um sie abzuschalten. |

### Aktionen

| Eingabe | Beschreibung |
|---|---|
| `action_charge` | Akku auf Zwangsladen aus dem Netz schalten (und „Halten“ beenden). |
| `action_hold` | Entladen des Akkus stoppen (und Netzladen beenden). |
| `action_self_consumption` | Zurück zum normalen Eigenverbrauch (Netzladen und „Halten“ beenden). |
| `action_paused` | Wird ausgeführt, wenn eine Pause-Entität an ist. |
| `action_publish_plan` | Wird nach jedem Planer-Lauf ausgeführt. Die Variable `plan_json` enthält den Plan als JSON. |
| `text_language` | Sprache der Plan-Texte: `en` oder `de`. |

Jede Aktion läuft bei **jedem** Planer-Lauf, sie sollte also idempotent sein (einen Schalter
einschalten, der schon an ist, ist in Ordnung). Die drei Modus-Aktionen sollten außerdem den
jeweils anderen Modus beenden, z. B. sollte „Netzladen starten“ auch „Halten“ ausschalten,
falls deine Steuerung das nicht selbst macht.

## Beispiele

| Datei | Inhalt |
|---|---|
| [examples/sungrow_tibber_automation.yaml](examples/sungrow_tibber_automation.yaml) | Blueprint-Automation mit den Einstellungen des ursprünglichen Sungrow- + Tibber-Setups. |
| [examples/sungrow_modbus_control.yaml](examples/sungrow_modbus_control.yaml) | Optionale Automation, die die Helfer-Schalter in Sungrow-Modbus-Befehle übersetzt. |
| [examples/direct_switch_automation.yaml](examples/direct_switch_automation.yaml) | Minimales Setup, das den Akku direkt über Schalter steuert. |
| [examples/tibber_price_sensor.yaml](examples/tibber_price_sensor.yaml) | Preis-Sensor `sensor.electricity_price` mit `prices` / `prices_morgen` aus `tibber.get_prices` (MQTT). |
| [examples/charge_plan_sensor.yaml](examples/charge_plan_sensor.yaml) | MQTT-Sensor `sensor.battery_charge_plan` für den veröffentlichten Plan. |

### Beispiel Sungrow + Tibber

Ursprüngliche Einstellungen: Kapazität 9,6 kWh, Netzladeleistung 3 kW, Wirkungsgrad 0,95,
Hauslast 1,2 kW, Mindest-SoC 10 % (vom Wechselrichter), Ziel-SoC 95 %, Marge 5 ct, Puffer 0,8 kW.

Das ursprüngliche Setup nutzt zwei Helfer-Schalter:

- `input_boolean.battery_grid_charge`: an = Zwangsladen aus dem Netz
- `input_boolean.battery_hold`: an = Akku entlädt nicht
- beide aus = Eigenverbrauch

Der Planer schaltet nur diese Helfer; eine separate Automation
(`examples/sungrow_modbus_control.yaml`) schreibt die Sungrow-Register:

| Modus | 13049 (EMS-Modus) | 13050 (Befehl) | 13051 (Leistung) |
|---|---|---|---|
| Netzladen | 2 (Zwangsmodus) | 170 (Laden) | 3000 W |
| Halten | 2 (Zwangsmodus) | 204 (Stopp) | – |
| Eigenverbrauch | 0 | 204 (Stopp) | – |

Die Registernummern gelten für Sungrow-Hybridwechselrichter der SH-RT-Serie; prüfe die
Modbus-Dokumentation deines Modells.

### Plan-JSON

`plan_json` enthält z. B.:

~~~json
{
  "status": "geplant",
  "text": "lädt 03:00–05:45",
  "chip": "03:00",
  "modus": "eigen",
  "plan": "EEE...LLL...",
  "start": "2026-12-07T15:00:00+01:00",
  "slot_min": 15,
  "fenster": [{"von": "2026-12-08T03:00:00+01:00", "bis": "2026-12-08T05:45:00+01:00"}],
  "naechste_ladung_start": "...",
  "naechste_ladung_ende": "...",
  "laden_bis": "",
  "geplant_kwh": 8.5
}
~~~

`status`: `active` (lädt gerade), `geplant` (Laden geplant), `keins` (kein Laden
geplant), `sofort` (Sofort-Laden aktiv), `pausiert` (pausiert), `aus` (Planer aus).
`plan` enthält einen Buchstaben pro Slot: `L` = laden, `H` = halten, `E` = Eigenverbrauch.

## Grenzen

- Die Hauslast ist eine feste Annahme (plus Puffer), keine Prognose. Der Plan ist eine
  Vorhersage und ändert sich bei jedem Lauf, besonders wenn die Preise für morgen kommen.
- Es wird keine PV-Prognose verwendet. PV beeinflusst nur die aktuelle Entscheidung
  (Überschuss → Eigenverbrauch statt Halten) und die Wallbox-Regel.
- Geplant wird nur Netzladen für späteren Eigenverbrauch; Einspeisung oder Verkauf von
  Akkuenergie wird nicht berücksichtigt.
- Die Aktionen müssen für sich sicher sein: Der Planer setzt keine Zeitlimits (zum Beispiel
  eine maximale Ladedauer) durch. Ergänze Sicherheitsgrenzen bei Bedarf in deiner Akku-Steuerung.
- Getestet durch Vergleich der Template-Logik mit der ursprünglichen Automation (siehe
  `tests/`); der Blueprint selbst wurde in einer separaten Home-Assistant-Testinstanz (2026.2.3) getestet.

## Tests

~~~bash
pip install pyyaml jinja2
python3 -m unittest discover -s tests -v
~~~

Die Tests rendern die Blueprint-Templates mit einem kleinen Jinja-Harness und vergleichen sie
mit dem ursprünglichen Planer (`tests/data/live_planner_reference.yaml`, Entity-IDs durch
generische Namen ersetzt) mit zufälligen Preiskurven und Einstellungen.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
