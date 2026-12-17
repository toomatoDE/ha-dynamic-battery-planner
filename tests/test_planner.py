"""Compare the blueprint's planning logic with the live Home Assistant planner.

Run:  python3 -m unittest discover -s tests -v
"""
import datetime as dt
import json
import math
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402

LIVE = H.load_live()
LIVE_PLAN = H.find_var(LIVE["actions"], "modus_plan")
LIVE_LP = H.find_var(LIVE["actions"], "ladeplan")
LIVE_WB = H.find_var(LIVE["actions"], "auto_zieht")

# Generic entity ids used for the blueprint instance in the tests.
BP_INPUTS = {
    "price_sensor": "sensor.electricity_price",
    "battery_soc_sensor": "sensor.battery_soc",
    "battery_capacity": 9.6,
    "charge_power": 3,
    "efficiency": 0.95,
    "min_soc_sensor": "sensor.battery_min_soc",
    "target_soc_entity": "input_number.target_soc",
    "house_load_entity": "input_number.house_load",
    "margin_entity": "input_number.min_margin",
    "buffer_entity": "input_number.buffer",
    "pv_power_sensor": "sensor.pv_power",
    "load_power_sensor": "sensor.house_load_power",
    "wallbox_charging_entity": "switch.wallbox_charging",
    "wallbox_power_sensor": "sensor.wallbox_power",
    "wallbox_eco_entity": "input_boolean.wallbox_eco",
    "text_language": "de",
}
BP = H.blueprint_automation(BP_INPUTS)
BP_PLAN = H.find_var(BP["actions"], "modus_plan")
BP_LP = H.find_var(BP["actions"], "ladeplan")
BP_WB = H.find_var(BP["actions"], "auto_zieht")
BP_VARS = {}
for a in BP["actions"]:
    BP_VARS.update(a.get("variables", {}))


def day_prices(day, rnd, flat=False):
    out = []
    base = 0.25 + rnd.uniform(-0.05, 0.05)
    amp = 0.005 if flat else rnd.uniform(0.03, 0.15)
    for i in range(96):
        h = i / 4
        p = base + amp * (math.sin((h - 3) / 24 * 2 * math.pi) * -1) + 0.04 * math.exp(-((h - 18) ** 2) / 4) + rnd.uniform(-0.01, 0.01)
        t = dt.datetime.combine(day, dt.time(0, 0), tzinfo=H.TZ) + dt.timedelta(minutes=15 * i)
        out.append({"start_time": t.isoformat(), "price": round(p, 4)})
    return out


def scenario(rnd, day):
    today = day_prices(day, rnd)
    tomorrow = day_prices(day + dt.timedelta(days=1), rnd, flat=rnd.random() < 0.1)
    hour = rnd.choice([0, 3, 6, 9, 12, 13, 14, 17, 20, 22, 23])
    now = dt.datetime.combine(day, dt.time(hour, rnd.choice([0, 7, 15, 30, 46, 59])), tzinfo=H.TZ)
    use_tomorrow = hour >= 13 or rnd.random() < 0.3
    return today, (tomorrow if use_tomorrow else []), now


class PlannerEquivalence(unittest.TestCase):
    def run_pair(self, today, tomorrow, now, soc, p):
        live_states = {
            "sensor.battery_soc": str(soc),
            "sensor.battery_min_soc": str(p["min_soc"]),
            "input_number.target_soc": str(p["ziel"]),
            "input_number.house_load": str(p["last"]),
            "input_number.min_margin": str(p["spread"]),
            "input_number.buffer": str(p["buffer"]),
            "sensor.pv_power": str(p["pv"]),
            "sensor.house_load_power": str(p["load"]),
        }
        live = H.render(LIVE_PLAN, now, live_states,
                        tibber_preise={"prices": {"HOME": today + tomorrow}})
        bp_states = {
            "sensor.battery_soc": str(soc),
            "sensor.battery_min_soc": str(p["min_soc"]),
            "input_number.target_soc": str(p["ziel"]),
            "input_number.house_load": str(p["last"]),
            "input_number.min_margin": str(p["spread"]),
            "input_number.buffer": str(p["buffer"]),
            "sensor.pv_power": str(p["pv"]),
            "sensor.house_load_power": str(p["load"]),
        }
        bp = H.render(BP_PLAN, now, bp_states, attrs={"sensor.electricity_price": {"prices": today, "prices_morgen": tomorrow}},
                      **{k: v for k, v in BP_VARS.items() if not isinstance(v, str) or True})
        return live, bp

    def test_random_scenarios_match_live(self):
        rnd = random.Random(20261216)
        n = diff = with_charge = 0
        modes = set()
        for d in range(20):
            day = dt.date(2026, 12, 1) + dt.timedelta(days=d)
            for _ in range(12):
                today, tomorrow, now = scenario(rnd, day)
                for soc in (rnd.choice([5, 10, 12, 25, 40, 55, 70, 85, 96]),):
                    p = {
                        "min_soc": rnd.choice([5, 10, 10]),
                        "ziel": rnd.choice([80, 95, 100]),
                        "last": rnd.choice([0.6, 1.2, 1.2, 2.0]),
                        "spread": rnd.choice([0.03, 0.05, 0.05]),
                        "buffer": rnd.choice([0, 0.8, 0.8]),
                        "pv": rnd.choice([0, 0, 400, 2500]),
                        "load": rnd.choice([500, 900, 1500]),
                    }
                    live, bp = self.run_pair(today, tomorrow, now, soc, p)
                    n += 1
                    modes.add(live.split("|")[0])
                    with_charge += "L" in live.split("|")[1]
                    if live != bp:
                        diff += 1
                        if diff < 5:
                            print("DIFF", now, soc, p, "\n live", live, "\n bp  ", bp)
        print(f"\nscenarios: {n}, differences: {diff}, plans with charging: {with_charge}, modes seen: {sorted(modes)}")
        self.assertEqual(diff, 0)
        self.assertGreater(with_charge, 20)
        self.assertEqual(modes, {"eigen", "halten", "laden"})

    def test_fixed_inputs_equal_entity_inputs(self):
        """Blueprint with fixed numeric inputs gives the same result as with helper entities."""
        fixed = dict(BP_INPUTS)
        for k in ("min_soc_sensor", "target_soc_entity", "house_load_entity", "margin_entity", "buffer_entity"):
            fixed.pop(k)
        fixed.update({"min_soc": 10, "target_soc": 95, "house_load": 1.2, "margin": 5, "buffer": 0.8})
        fixed_auto = H.blueprint_automation(fixed)
        tpl = H.find_var(fixed_auto["actions"], "modus_plan")
        fixed_vars = {}
        for a in fixed_auto["actions"]:
            fixed_vars.update(a.get("variables", {}))
        rnd = random.Random(7)
        for d in range(6):
            today, tomorrow, now = scenario(rnd, dt.date(2026, 12, 1) + dt.timedelta(days=d))
            soc = rnd.choice([15, 30, 60])
            st = {"sensor.battery_soc": str(soc), "sensor.pv_power": "0", "sensor.house_load_power": "800"}
            a = H.render(tpl, now, st, attrs={"sensor.electricity_price": {"prices": today, "prices_morgen": tomorrow}},
                         **fixed_vars)
            st2 = dict(st, **{"sensor.battery_min_soc": "10", "input_number.target_soc": "95", "input_number.house_load": "1.2",
                              "input_number.min_margin": "0.05", "input_number.buffer": "0.8"})
            b = H.render(BP_PLAN, now, st2, attrs={"sensor.electricity_price": {"prices": today, "prices_morgen": tomorrow}}, **BP_VARS)
            self.assertEqual(a, b)

    def test_no_prices_falls_back_to_self_consumption(self):
        now = dt.datetime(2026, 12, 3, 10, 0, tzinfo=H.TZ)
        st = {"sensor.battery_soc": "40"}
        r = H.render(BP_PLAN, now, st, attrs={}, **BP_VARS)
        self.assertEqual(r, "eigen||||0")


class PlanOutput(unittest.TestCase):
    def lp(self, tpl, modus_plan, modus_final, now, lang=None):
        extra = {k: v for k, v in BP_VARS.items() if k not in ("modus_plan", "modus_final")}
        if lang:
            extra["text_language"] = lang
        return json.loads(H.render(tpl, now, {}, modus_plan=modus_plan, modus_final=modus_final, **extra))

    def test_plan_json_matches_live_in_german(self):
        now = dt.datetime(2026, 12, 7, 14, 5, tzinfo=H.TZ)
        st = "2026-12-07T14:00:00+01:00"
        cases = [
            ("laden|LLLEEHHLLLE|%s|15|2.1" % st, "laden"),
            ("laden|LLL|%s|15|2.1" % st, "laden"),
            ("eigen|EEELLLEE|%s|15|1.0" % st, "eigen"),
            ("halten|" + "E" * 40 + "LLLLLEE|%s|15|3.0" % st, "halten"),
            ("eigen|EEEEEEEE|%s|15|0.0" % st, "eigen"),
            ("eigen||||0", "eigen"),
            ("eigen|EEEL|%s|15|0.0" % st, "halten"),
        ]
        for mp, mf in cases:
            live = self.lp(LIVE_LP, mp, mf, now)
            bp = self.lp(BP_LP, mp, mf, now, lang="de")
            live.pop("erstellt"); bp.pop("erstellt")
            self.assertEqual(live, bp, mp)

    def test_english_texts(self):
        now = dt.datetime(2026, 12, 7, 14, 5, tzinfo=H.TZ)
        st = "2026-12-07T14:00:00+01:00"
        r = self.lp(BP_LP, "laden|LLLEEHHLLLE|%s|15|2.1" % st, "laden", now, lang="en")
        self.assertEqual(r["status"], "active")
        self.assertEqual(r["text"], "charging until 14:45, then 15:45–16:30")
        r = self.lp(BP_LP, "eigen|EEELLLEE|%s|15|1.0" % st, "eigen", now, lang="en")
        self.assertEqual((r["status"], r["text"], r["chip"]), ("geplant", "charges 14:45–15:30", "14:45"))


class WallboxRule(unittest.TestCase):
    def test_wallbox_rule_matches_live(self):
        now = dt.datetime(2026, 12, 7, 2, 0, tzinfo=H.TZ)
        rnd = random.Random(3)
        diffs = 0
        n = 0
        for _ in range(200):
            on = rnd.random() < 0.6
            eco = rnd.random() < 0.6
            power = rnd.choice([0, 500, 1400, 7000])
            age = rnd.choice([60, 600])
            pv = rnd.choice([0, 3000])
            load = rnd.choice([800, 1500])
            live_st = {"switch.wallbox_charging": "on" if on else "off", "sensor.wallbox_power": str(power),
                       "input_boolean.wallbox_eco": "on" if eco else "off",
                       "sensor.pv_power": str(pv),
                       "sensor.house_load_power": str(load)}
            bp_st = {"switch.wallbox_charging": "on" if on else "off", "sensor.wallbox_power": str(power),
                     "input_boolean.wallbox_eco": "on" if eco else "off", "sensor.pv_power": str(pv),
                     "sensor.house_load_power": str(load)}
            ch = {"switch.wallbox_charging": now - dt.timedelta(seconds=age)}
            chb = {"switch.wallbox_charging": now - dt.timedelta(seconds=age)}
            a = H.render(LIVE_WB, now, live_st, changed=ch)
            b = H.render(BP_WB, now, bp_st, changed=chb, **BP_VARS)
            n += 1
            diffs += a != b
        print(f"\nwallbox cases: {n}, differences: {diffs}")
        self.assertEqual(diffs, 0)

    def test_wallbox_disabled_when_not_configured(self):
        auto = H.blueprint_automation({"price_sensor": "sensor.electricity_price", "battery_soc_sensor": "sensor.battery_soc"})
        tpl = H.find_var(auto["actions"], "auto_zieht")
        vars_ = {}
        for a in auto["actions"]:
            vars_.update(a.get("variables", {}))
        now = dt.datetime(2026, 12, 7, 2, 0, tzinfo=H.TZ)
        self.assertEqual(H.render(tpl, now, {}, **vars_), "false")
        # optional triggers got an empty entity list, which HA accepts
        trig = [t for t in auto["triggers"] if t.get("id") in ("wallbox", "sofort", "schalter", "konflikt")]
        self.assertTrue(all(t["entity_id"] == [] for t in trig))


class FinalMode(unittest.TestCase):
    """modus_final must only turn self-consumption into hold when the wallbox rule is really true."""

    NOW = dt.datetime(2026, 12, 7, 2, 0, tzinfo=H.TZ)

    @staticmethod
    def templates(inputs):
        auto = H.blueprint_automation(inputs)
        vars_ = {}
        for a in auto["actions"]:
            vars_.update(a.get("variables", {}))
        return H.find_var(auto["actions"], "auto_zieht"), H.find_var(auto["actions"], "modus_final"), vars_

    def final(self, inputs, states, modus, changed=None):
        wb, mf, vars_ = self.templates(inputs)
        az = H.render(wb, self.NOW, states, changed=changed, **vars_)
        ctx = dict(vars_, modus=modus, auto_zieht=az)
        return az, H.render(mf, self.NOW, states, changed=changed, **ctx)

    def test_wallbox_not_configured_keeps_self_consumption(self):
        # direct_switch_automation style: no wallbox inputs, auto_zieht renders the text 'false'
        inputs = {"price_sensor": "sensor.electricity_price", "battery_soc_sensor": "sensor.battery_soc"}
        for modus in ("eigen", "halten", "laden"):
            az, final = self.final(inputs, {}, modus)
            self.assertEqual(az, "false")
            self.assertEqual(final, modus, f"modus={modus}, auto_zieht={az!r}")

    def test_wallbox_configured_eco_off_and_on(self):
        base = {"switch.wallbox_charging": "on", "sensor.wallbox_power": "3000",
                "sensor.pv_power": "0", "sensor.house_load_power": "800"}
        changed = {"switch.wallbox_charging": self.NOW - dt.timedelta(seconds=600)}
        # eco off: self-consumption stays self-consumption
        az, final = self.final(BP_INPUTS, dict(base, **{"input_boolean.wallbox_eco": "off"}), "eigen", changed)
        self.assertEqual(az.lower(), "false")
        self.assertEqual(final, "eigen")
        # eco on, car charging, no PV surplus: self-consumption becomes hold
        az, final = self.final(BP_INPUTS, dict(base, **{"input_boolean.wallbox_eco": "on"}), "eigen", changed)
        self.assertEqual(az.lower(), "true")
        self.assertEqual(final, "halten")
        # the wallbox rule never changes charging or hold
        for modus in ("laden", "halten"):
            _, final = self.final(BP_INPUTS, dict(base, **{"input_boolean.wallbox_eco": "on"}), modus, changed)
            self.assertEqual(final, modus)

    def test_modus_final_accepts_boolean_and_text_values(self):
        _, mf, vars_ = self.templates(BP_INPUTS)
        for value, expected in ((True, "halten"), (False, "eigen"), ("true", "halten"), ("True", "halten"),
                                ("false", "eigen"), ("False", "eigen"), (" false\n", "eigen")):
            got = H.render(mf, self.NOW, {}, **dict(vars_, modus="eigen", auto_zieht=value))
            self.assertEqual(got, expected, f"auto_zieht={value!r}")


if __name__ == "__main__":
    unittest.main()
