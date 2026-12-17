# Changelog

## 0.1.2 - 2026-12-17

- Example `sungrow_tibber_automation.yaml`: the charge action now also turns off the hold
  helper, and the hold action also turns off the grid-charge helper, so the two helpers are
  never both on, even without the separate Modbus control automation.
- Example `sungrow_modbus_control.yaml`: the mutual-exclusion checks used
  `condition: trigger` with `entity_id`, which Home Assistant rejects, so the automation
  was disabled. They now check `trigger.entity_id` in a template condition.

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
