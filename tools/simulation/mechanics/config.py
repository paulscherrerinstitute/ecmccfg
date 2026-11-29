"""Strict, offline mechanical model configuration (schema 1). No CA imports."""
from dataclasses import dataclass
import json
import math
from types import MappingProxyType


def _fail(path, message):
    raise ValueError(f"{path}: {message}")


def _object(value, path, required, optional=()):
    if not isinstance(value, dict):
        _fail(path, "expected object")
    missing = set(required) - value.keys()
    unknown = value.keys() - set(required) - set(optional)
    if missing:
        _fail(path, "missing " + ", ".join(sorted(missing)))
    if unknown:
        _fail(path, "unknown " + ", ".join(sorted(unknown)))
    return value


def _number(value, path, minimum=None, positive=False):
    if type(value) not in (int, float):
        _fail(path, "expected finite number")
    try:
        n = float(value)
    except OverflowError:
        _fail(path, "expected finite number")
    if not math.isfinite(n) or (minimum is not None and n < minimum) or (positive and n <= 0):
        _fail(path, "number outside supported range")
    return n


def _integer(value, path, low, high):
    if type(value) is not int or not low <= value <= high:
        _fail(path, f"expected integer in [{low}, {high}]")
    return value


def _choice(value, path, choices):
    if not isinstance(value, str) or value not in choices:
        _fail(path, "expected one of " + ", ".join(choices))
    return value


def _freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    return value


@dataclass(frozen=True)
class Config:
    clock: object
    seed: int
    axes: object
    schema_version: int = 1


def _axis(a, p, dt):
    a = _object(a, p, ("target", "kind", "conversion", "drive", "mechanics",
                       "encoder", "initial", "bounds", "stop"))
    def obj(k, required, optional=()):
        return _object(a[k], p + "." + k, required, optional)
    def num(o, group, key, **kwargs):
        return _number(o[key], p + "." + group + "." + key, **kwargs)
    t = obj("target", ("master", "slave", "channel", "hardware"))
    _integer(t["master"], p+".target.master", 0, 65535)
    _integer(t["slave"], p+".target.slave", 0, 65535)
    _choice(t["channel"], p+".target.channel", ("01", "02"))
    hw = t["hardware"]
    if not isinstance(hw, str) or not hw or hw != hw.strip():
        _fail(p+".target.hardware", "expected hardware descriptor")
    if "EL7062_OPT" in hw.upper():
        _fail(p+".target.hardware", "EL7062_OPT is deferred")
    _choice(a["kind"], p+".kind", ("linear", "rotary"))
    c = obj("conversion", ("output_units_per_motor_rev",))
    num(c, "conversion", "output_units_per_motor_rev", positive=True)
    d = obj("drive", ("mode", "effort_max"), ("kp", "kv", "velocity_max"))
    mode = _choice(d["mode"], p+".drive.mode", ("effort", "csv", "csp"))
    required = {"effort": (), "csv": ("kv", "velocity_max"),
                "csp": ("kp", "kv", "velocity_max")}[mode]
    _object(d, p+".drive", ("mode", "effort_max", *required))
    for k in ("effort_max", *required):
        num(d, "drive", k, positive=True)
    m = obj("mechanics", ("equivalent_inertia", "friction", "backlash_width"))
    inertia = num(m, "mechanics", "equivalent_inertia", positive=True)
    width = num(m, "mechanics", "backlash_width", minimum=0)
    f = _object(m["friction"], p+".mechanics.friction",
                ("viscous", "coulomb_effort", "static_effort"))
    for k in f:
        num(f, "mechanics.friction", k, minimum=0)
    if f["static_effort"] < f["coulomb_effort"]:
        _fail(p+".mechanics.friction.static_effort", "must be >= Coulomb friction")
    if mode != "effort" and d["kv"] * dt / inertia > .1:
        _fail(p+".drive.kv", "kv*step_s/inertia must be <= 0.1")
    if mode == "csp" and d["kp"] * dt > .1:
        _fail(p+".drive.kp", "kp*step_s must be <= 0.1")
    e = obj("encoder", ("location", "counts_per_output_unit", "counter_bits",
                        "signed", "bias", "noise"))
    _choice(e["location"], p+".encoder.location", ("drive", "load", "motor"))
    num(e, "encoder", "counts_per_output_unit", positive=True)
    _integer(e["counter_bits"], p+".encoder.counter_bits", 1, 64)
    if type(e["signed"]) is not bool:
        _fail(p+".encoder.signed", "expected boolean")
    num(e, "encoder", "bias")
    n = _object(e["noise"], p+".encoder.noise", ("distribution",),
                ("peak", "sigma", "clip_abs"))
    dist = _choice(n["distribution"], p+".encoder.noise.distribution",
                   ("none", "uniform", "gaussian"))
    keys = {"none": (), "uniform": ("peak",), "gaussian": ("sigma",)}[dist]
    _object(n, p+".encoder.noise", ("distribution", *keys),
            ("clip_abs",) if dist == "gaussian" else ())
    for k in n.keys() - {"distribution"}:
        num(n, "encoder.noise", k, minimum=0)
    i = obj("initial", ("drive_position", "drive_velocity", "load_position"))
    for k in i:
        num(i, "initial", k)
    if abs(i["drive_position"] - i["load_position"]) > width / 2:
        _fail(p+".initial.load_position", "outside backlash gap")
    b = obj("bounds", ("position_min", "position_max", "velocity_abs", "acceleration_abs"))
    for k in ("position_min", "position_max"):
        num(b, "bounds", k)
    for k in ("velocity_abs", "acceleration_abs"):
        num(b, "bounds", k, positive=True)
    if b["position_min"] >= b["position_max"]:
        _fail(p+".bounds", "position_min must be less than position_max")
    for k in ("drive_position", "load_position"):
        if not b["position_min"] <= i[k] <= b["position_max"]:
            _fail(p+".initial."+k, "outside travel bounds")
    if abs(i["drive_velocity"]) > b["velocity_abs"]:
        _fail(p+".initial.drive_velocity", "outside velocity bound")
    s = obj("stop", ("quick_stop_effort", "on_stale"))
    num(s, "stop", "quick_stop_effort", positive=True)
    _choice(s["on_stale"], p+".stop.on_stale", ("trip",))
    return (t["master"], t["slave"], t["channel"])


def parse(data):
    """Validate an object; return deeply immutable configuration, or None for absent mechanics."""
    if data is None:
        return None
    root = _object(data, "$", ("schema_version", "clock", "seed", "axes"))
    _integer(root["schema_version"], "$.schema_version", 1, 1)
    seed = _integer(root["seed"], "$.seed", 0, (1 << 64)-1)
    c = _object(root["clock"], "$.clock", ("step_s", "publish_s",
                "max_catch_up_steps", "max_input_age_s"))
    dt = _number(c["step_s"], "$.clock.step_s", positive=True)
    pub = _number(c["publish_s"], "$.clock.publish_s", positive=True)
    age = _number(c["max_input_age_s"], "$.clock.max_input_age_s", positive=True)
    _integer(c["max_catch_up_steps"], "$.clock.max_catch_up_steps", 1, 100)
    ratio = pub / dt
    if not math.isfinite(ratio) or ratio < 1 or not math.isclose(ratio, round(ratio), rel_tol=0, abs_tol=1e-9) or pub > age:
        _fail("$.clock.publish_s", "must be a positive integer multiple of step_s <= max_input_age_s")
    axes = root["axes"]
    if not isinstance(axes, dict) or not 1 <= len(axes) <= 64:
        _fail("$.axes", "expected 1..64 axes")
    targets = set()
    for name, axis in axes.items():
        if not isinstance(name, str) or not name.strip():
            _fail("$.axes", "expected nonempty axis ID")
        target = _axis(axis, "$.axes."+name, dt)
        if target in targets:
            _fail("$.axes."+name+".target", "duplicate feedback owner")
        targets.add(target)
    return Config(_freeze(c), seed, _freeze(axes))


def loads(source):
    """Decode JSON, rejecting duplicate keys and nonstandard numeric constants."""
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                _fail("$", "duplicate key " + k)
            result[k] = v
        return result
    def constant(value):
        _fail("$", "non-finite constant " + value)
    data = json.loads(source, object_pairs_hook=pairs, parse_constant=constant)
    if data is None:
        _fail("$", "expected mechanical configuration object")
    return parse(data)
