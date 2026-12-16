"""Minimal Home Assistant template harness (Jinja2) for the planner templates.

Renders the live planner's modus_plan template and the blueprint's modus_plan /
ladeplan templates with the same inputs so their results can be compared.
Only the template functions the planner uses are emulated.
"""
import datetime as dt
import json
import os

import jinja2
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TZ = dt.timezone(dt.timedelta(hours=1))


class Input:
    def __init__(self, name):
        self.name = name


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_constructor("!input", lambda loader, node: Input(loader.construct_scalar(node)))


def _float(v, default=0.0):
    try:
        return float(v)
    except Exception:
        return default


def load_blueprint():
    return yaml.load(open(os.path.join(ROOT, "blueprints/automation/dynamic_battery_planner.yaml")), Loader=_Loader)


def blueprint_defaults(bp):
    out = {}
    for k, v in bp["blueprint"]["input"].items():
        items = v["input"] if isinstance(v, dict) and "input" in v else {k: v}
        for kk, vv in items.items():
            out[kk] = vv.get("default") if isinstance(vv, dict) and "default" in vv else None
    return out


def substitute(obj, subs):
    if isinstance(obj, Input):
        return subs[obj.name]
    if isinstance(obj, list):
        return [substitute(v, subs) for v in obj]
    if isinstance(obj, dict):
        return {k: substitute(v, subs) for k, v in obj.items()}
    return obj


def blueprint_automation(inputs):
    bp = load_blueprint()
    subs = blueprint_defaults(bp)
    subs.update(inputs)
    return substitute(bp, subs)


def find_var(actions, name):
    for a in actions:
        if "variables" in a and name in a["variables"]:
            return a["variables"][name]
        for c in a.get("choose", []) or []:
            r = find_var(c.get("sequence", []) or [], name)
            if r is not None:
                return r
    return None


def load_live():
    return yaml.safe_load(open(os.path.join(HERE, "data/live_planner_reference.yaml")))


def _as_datetime(s):
    if isinstance(s, dt.datetime):
        return s
    try:
        return dt.datetime.fromisoformat(str(s))
    except Exception:
        return None


class _StatesFn:
    def __init__(self, values, changed):
        self._v = values
        self._c = changed

    def __call__(self, e):
        return self._v.get(e, "unknown") if isinstance(e, str) else "unknown"

    def __getitem__(self, key):
        if key not in self._v:
            return None
        return type("S", (), {"state": self._v[key], "last_changed": self._c.get(key)})()

    def __getattr__(self, domain):
        # states.switch.wallbox_charging style access
        if domain.startswith("_"):
            raise AttributeError(domain)
        return _Domain(self, domain)


class _Domain:
    def __init__(self, st, domain):
        self._st = st
        self._d = domain

    def __getattr__(self, obj):
        return self._st[self._d + "." + obj]


def render(tpl, now, states, changed=None, attrs=None, **extra):
    env = make_env()
    st = _StatesFn(states, changed or {})
    attrs = attrs or {}
    g = dict(
        states=st,
        is_state=lambda e, s: st(e) == s,
        state_attr=lambda e, a: attrs.get(e, {}).get(a),
        now=lambda: now,
        timedelta=dt.timedelta,
        as_datetime=_as_datetime,
        as_local=lambda t: t.astimezone(TZ),
        today_at=lambda s: now.replace(hour=0, minute=0, second=0, microsecond=0),
        namespace=jinja2.utils.Namespace,
    )
    g.update(extra)
    return env.from_string(tpl).render(**g).strip()


def make_env():
    env = jinja2.Environment(extensions=["jinja2.ext.loopcontrols", "jinja2.ext.do"])
    env.filters["float"] = _float
    env.filters["to_json"] = lambda x: json.dumps(x, ensure_ascii=False)
    env.filters["from_json"] = json.loads
    # Home Assistant adds an "is list" test
    env.tests["list"] = lambda v: isinstance(v, list)
    return env
