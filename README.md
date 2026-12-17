# Dynamic Battery Planner for Home Assistant

[Deutsche Version](README.de.md)

A Home Assistant **automation blueprint** that plans grid charging of a home battery on a
**dynamic electricity tariff** (for example Tibber 15-minute prices). It decides every
15 minutes whether the battery should

- **charge from the grid** (cheap slots),
- **hold** its charge (grid covers the house, battery is saved for expensive slots), or
- run in normal **self-consumption** (battery covers the house).

The planner does not talk to the inverter directly. You provide the actions that switch your
battery into these three modes, so it works with any inverter or integration. Optionally it
publishes the planned schedule as JSON for a plan sensor or dashboard.

![Price chart with planned charging window](docs/preview_price_chart.png)

## How the planning works

Every run looks at the **whole known price curve**: today, plus tomorrow once tomorrow's
prices are published (around 13:00 for day-ahead markets).

1. The battery content between minimum SoC and target SoC is split into 0.1 kWh steps.
2. For every price slot the planner can choose self-consumption, hold or grid charging.
   - *Self-consumption*: the battery covers the assumed house load.
   - *Hold*: the grid covers the house load, the battery keeps its energy.
   - *Grid charging*: the grid covers the house load **and** charges the battery with the
     configured charge power. Charging losses are included via the efficiency, and every
     charged kWh gets the minimum margin as a safety surcharge.
3. With **dynamic programming** it calculates, backwards from the end of the known prices,
   the cheapest way for every fill level. Energy left at the end is valued at the cheapest
   price of the last 3 hours, because it will save at least that much later.
4. For the current slot it picks the cheapest option. On a tie, self-consumption wins.

As a result the energy in the battery is automatically used in the most expensive slots, and
the battery is only charged from the grid if the later prices are higher than
*charge price / efficiency + margin*.

Additional rules:

- **Flat prices**: if the difference between the highest and lowest known price is smaller
  than the margin, the planner stays in self-consumption.
- **Consumption buffer**: in expensive slots (price above *cheapest price / efficiency +
  margin*) the planner assumes the buffer (kW) more house load, so it charges a bit more in
  the cheap slots.
- **PV surplus**: if PV production exceeds the house load by more than 200 W, *hold* is
  replaced by self-consumption so the surplus can charge the battery.
- **No prices / SoC unavailable**: self-consumption.
- **Wallbox rule (optional)**: while a wallbox charges in eco/solar mode with more than 1 kW
  (or started less than 5 minutes ago) and PV does not cover the house load,
  self-consumption becomes *hold*, so the car does not drain the house battery. Grid charging
  is still allowed.
- **Plan output**: the same decision rules are run forwards over all slots to produce the
  planned schedule (display only).

## Installation

**Manual (works for this private repository):** copy
[blueprints/automation/dynamic_battery_planner.yaml](blueprints/automation/dynamic_battery_planner.yaml)
to `config/blueprints/automation/toomatoDE/dynamic_battery_planner.yaml` and reload
automations (or restart Home Assistant).

**Import by URL** (only possible once the repository is public):

[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FtoomatoDE%2Fha-dynamic-battery-planner%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fdynamic_battery_planner.yaml)

Then create a new automation from the blueprint *Dynamic battery planner*
(Settings → Automations & scenes → Blueprints). Requires Home Assistant 2024.10 or newer.

## Inputs

### Prices

| Input | Default | Description |
|---|---|---|
| `price_sensor` | – (required) | Sensor whose attributes hold the price slots as lists of `{"start_time": "...", "price": 0.25}` (price per kWh). |
| `price_attribute_today` | `prices` | Attribute with today's prices. |
| `price_attribute_tomorrow` | `prices_morgen` | Attribute with tomorrow's prices. Leave empty if there is none. |

The slot length (15 min, 60 min, ...) is detected from the timestamps.

### Battery

| Input | Default | Description |
|---|---|---|
| `battery_soc_sensor` | – (required) | Battery state of charge in %. Use the value the inverter compares with its minimum SoC. |
| `battery_capacity` | 10 kWh | Battery capacity. |
| `charge_power` | 3 kW | Power used for charging from the grid. |
| `efficiency` | 0.95 | Round-trip efficiency (0.95 = 95 %). |
| `min_soc` | 10 % | Minimum SoC (fixed value). |
| `min_soc_sensor` | – | Optional sensor/helper with the minimum SoC, overrides the fixed value. |
| `target_soc` | 100 % | Upper SoC limit for grid charging. |
| `target_soc_entity` | – | Optional input_number/sensor with the target SoC, overrides the fixed value. |

### Planning

| Input | Default | Description |
|---|---|---|
| `house_load` | 1.2 kW | Assumed average house load the battery has to cover. |
| `house_load_entity` | – | Optional entity with the house load in kW. |
| `margin` | 5 ct/kWh | Minimum margin added to every kWh charged from the grid. |
| `margin_entity` | – | Optional entity with the margin in **EUR/kWh** (e.g. 0.05). |
| `buffer` | 0 kW | Consumption buffer for expensive slots, 0 = off. |
| `buffer_entity` | – | Optional entity with the buffer in kW. |
| `pv_power_sensor` | – | Optional current PV power in W (for PV surplus detection). |
| `load_power_sensor` | – | Optional current house load in W. |

### Switches and overrides (optional)

| Input | Description |
|---|---|
| `enable_entity` | If set and off, the planner runs the self-consumption actions and stops. |
| `pause_entities` | If any of these is on, the planner pauses and runs the "paused" actions. |
| `immediate_charge_entity` | While on, the planner pauses completely and changes nothing. It runs again 10 s after the switch turns off. |
| `wallbox_charging_entity`, `wallbox_power_sensor`, `wallbox_eco_entity` | Wallbox rule (see above). Leave empty to disable it. |

### Actions

| Input | Description |
|---|---|
| `action_charge` | Switch the battery to forced grid charging (and end "hold"). |
| `action_hold` | Stop the battery from discharging (and end grid charging). |
| `action_self_consumption` | Back to normal self-consumption (end grid charging and "hold"). |
| `action_paused` | Run when a pause entity is on. |
| `action_publish_plan` | Run after every planner run. The variable `plan_json` contains the plan as JSON. |
| `text_language` | Language of the plan texts: `en` or `de`. |

Each action runs on **every** planner run, so make them idempotent (turning on a switch that
is already on is fine). The three mode actions should also end the other mode, e.g. "start
grid charging" should also switch off "hold" if your control does not do that itself.

## Examples

| File | Content |
|---|---|
| [examples/sungrow_tibber_automation.yaml](examples/sungrow_tibber_automation.yaml) | Blueprint automation with the settings of the original Sungrow + Tibber setup. |
| [examples/sungrow_modbus_control.yaml](examples/sungrow_modbus_control.yaml) | Optional automation that turns the helper switches into Sungrow Modbus commands. |
| [examples/direct_switch_automation.yaml](examples/direct_switch_automation.yaml) | Minimal setup that controls the battery directly via switches. |
| [examples/tibber_price_sensor.yaml](examples/tibber_price_sensor.yaml) | Price sensor `sensor.electricity_price` with `prices` / `prices_morgen` from `tibber.get_prices` (MQTT). |
| [examples/charge_plan_sensor.yaml](examples/charge_plan_sensor.yaml) | MQTT sensor `sensor.battery_charge_plan` for the published plan. |

### Sungrow + Tibber example

Original settings: capacity 9.6 kWh, grid charge power 3 kW, efficiency 0.95, house load
1.2 kW, minimum SoC 10 % (from the inverter), target SoC 95 %, margin 5 ct, buffer 0.8 kW.

The original setup uses two helper switches:

- `input_boolean.battery_grid_charge`: on = forced charging from the grid
- `input_boolean.battery_hold`: on = battery does not discharge
- both off = self-consumption

The planner only switches these helpers; a separate automation
(`examples/sungrow_modbus_control.yaml`) writes the Sungrow registers:

| Mode | 13049 (EMS mode) | 13050 (command) | 13051 (power) |
|---|---|---|---|
| Grid charging | 2 (forced) | 170 (charge) | 3000 W |
| Hold | 2 (forced) | 204 (stop) | – |
| Self-consumption | 0 | 204 (stop) | – |

Register numbers are for Sungrow SH-RT hybrid inverters; check your model's Modbus
documentation.

### Plan JSON

`plan_json` contains e.g.:

~~~json
{
  "status": "geplant",
  "text": "charges 03:00–05:45",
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

`status`: `active` (charging now), `geplant` (charging planned), `keins` (no charging
planned), `sofort` (immediate charging active), `pausiert` (paused), `aus` (planner off).
`plan` has one letter per slot: `L` = charge, `H` = hold, `E` = self-consumption. The
attribute names are kept from the original German setup.

## Limitations

- The house load is a fixed assumption (plus buffer), not a forecast. The plan is a forecast
  and changes with every run, especially when tomorrow's prices arrive.
- No PV forecast is used. PV only influences the current decision (surplus → self-consumption
  instead of hold) and the wallbox rule.
- Only grid charging for later self-consumption is planned; feeding into the grid or selling
  battery energy is not considered.
- The actions must be safe on their own: the planner does not enforce timeouts (for example a
  maximum charging duration). Add safety limits in your battery control if needed.
- Tested by comparing the template logic with the original automation (see `tests/`); the
  blueprint itself was tested in a separate Home Assistant 2026.2.3 test instance.

## Tests

~~~bash
pip install pyyaml jinja2
python3 -m unittest discover -s tests -v
~~~

The tests render the blueprint templates with a small Jinja harness and compare them with the
original planner (`tests/data/live_planner_reference.yaml`, entity ids replaced by generic
names) on random price curves and settings.

## License

MIT, see [LICENSE](LICENSE).
