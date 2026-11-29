#!/usr/bin/env python3
"""Offline mechanical schema and fresh-state tests."""
import copy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/simulation"))
from mechanics.config import loads, parse
from mechanics.state import initial_state

axis = {
    "target": {"master": 0, "slave": 14, "channel": "01", "hardware": "EL7041"},
    "kind": "linear",
    "conversion": {"output_units_per_motor_rev": .005},
    "drive": {"mode": "csv", "kv": 50., "effort_max": 20., "velocity_max": .02},
    "mechanics": {"equivalent_inertia": 2., "backlash_width": .0001,
                  "friction": {"viscous": 5., "coulomb_effort": .1, "static_effort": .15}},
    "encoder": {"location": "load", "counts_per_output_unit": 2560000.,
                "counter_bits": 16, "signed": False, "bias": .000002,
                "noise": {"distribution": "gaussian", "sigma": .000001, "clip_abs": .000004}},
    "initial": {"drive_position": 0., "drive_velocity": 0., "load_position": 0.},
    "bounds": {"position_min": -.01, "position_max": .01, "velocity_abs": .03,
               "acceleration_abs": 12.},
    "stop": {"quick_stop_effort": 5., "on_stale": "trip"}
}
fixture = {"schema_version": 1, "seed": 42, "clock": {"step_s": .002,
           "publish_s": .01, "max_catch_up_steps": 2, "max_input_age_s": .05},
           "axes": {"slide": axis}}
assert parse(None) is None
cfg = loads(json.dumps(fixture))
assert cfg.axes["slide"]["drive"]["mode"] == "csv"
s = initial_state(cfg, "slide")
s.drive_position = 1.
assert initial_state(cfg, "slide").gap == 0.
assert initial_state(cfg, "slide").step_index == 0
try:
    cfg.axes["slide"]["drive"]["kv"] = 10.
except TypeError:
    pass
else:
    raise AssertionError("configuration is mutable")
for path, value in [
    (("schema_version",), 2), (("seed",), True),
    (("clock", "step_s"), 0), (("clock", "publish_s"), .011),
    (("clock", "max_catch_up_steps"), 101),
    (("axes", "slide", "drive", "kv"), 1000.),
    (("axes", "slide", "mechanics", "equivalent_inertia"), float("nan")),
    (("axes", "slide", "encoder", "signed"), 1),
    (("axes", "slide", "initial", "load_position"), .001),
    (("axes", "slide", "target", "hardware"), "EL7062_OPT_CSP"),
    (("axes", "slide", "encoder", "noise", "unknown"), 0),
]:
    bad = copy.deepcopy(fixture)
    target = bad
    for k in path[:-1]:
        target = target[k]
    target[path[-1]] = value
    try:
        parse(bad)
    except ValueError as exc:
        assert ".".join(path[:-1]) in str(exc), str(exc)
    else:
        raise AssertionError(path)
bad = copy.deepcopy(fixture)
bad["axes"]["duplicate"] = copy.deepcopy(axis)
for value in (bad,):
    try:
        parse(value)
    except ValueError as exc:
        assert "duplicate feedback owner" in str(exc)
    else:
        raise AssertionError("duplicate owner accepted")
for source in ('{"seed":1,"seed":2}', '{"seed":NaN}', 'null'):
    try:
        loads(source)
    except ValueError:
        pass
    else:
        raise AssertionError(source)
print("mechanical configuration checks passed")
