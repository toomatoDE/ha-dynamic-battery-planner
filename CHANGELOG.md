# Changelog

## 0.1.1 - 2026-12-17

- Fixed: without configured wallbox entities the wallbox rule returned the text `false`,
  which is truthy in templates, so self-consumption was turned into hold. The final mode
  now only becomes hold if the wallbox rule is really true.
- Tests for the final mode with and without configured wallbox.
- Tested in a separate Home Assistant 2026.2.3 test instance.

## 0.1.0 - 2026-12-16

- First version: Home Assistant automation blueprint `dynamic_battery_planner`.
- Planning logic of the original dynamic-programming planner (margin 5 ct, optional
  consumption buffer, PV surplus rule, optional wallbox rule), without the former 1 ct
  tie threshold: on a tie, self-consumption wins.
- Configurable price sensor and attribute names, battery settings, planning settings,
  optional switches/overrides and action selectors for charge / hold / self-consumption.
- Optional plan output as JSON (`plan_json`) with English or German texts.
- Examples for Sungrow + Tibber, direct switch control, Tibber price sensor and plan sensor.
- Tests comparing the blueprint templates with the original planner.
