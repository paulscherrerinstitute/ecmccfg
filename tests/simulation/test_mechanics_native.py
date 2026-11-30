#!/usr/bin/env python3
"""Native mechanical adapter regression, no network or IOC."""
import copy
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"tools/simulation"))
import ds402
import el7041
from mechanics.config import parse
from mechanics.native import Adapter
from test_mechanics_config import fixture

def config(ds=False):
    data = copy.deepcopy(fixture)
    a = data["axes"]["slide"]
    a["encoder"]["bias"] = 0.
    a["encoder"]["noise"] = {"distribution": "none"}
    if ds:
        a["target"]["hardware"] = "EL7211_CSV"
        a["encoder"]["counter_bits"] = 32
        a["encoder"]["counts_per_output_unit"] = 200000.
    return parse(data)

def reject(fn):
    try:
        fn()
    except (ValueError, RuntimeError):
        return
    raise AssertionError("expected rejection")

s = el7041.Settings(enable_delay=0)
a = Adapter(config(), "slide", el7041, s, 0)
assert a.feedback().position == 0
f = a.step(1, 10000, .002)
assert f.drive_status & 2
assert a.model.state.drive_position > 0
assert a.native.position_counts == 0
v = a.model.state.drive_velocity
a.step(0, 10000, .002)
assert 0 < a.model.state.drive_velocity < v
assert not a.feedback().drive_status & 2
a.trip()
assert a.feedback().drive_status & 8
reject(lambda: a.step(3, 0, .002))
reject(lambda: Adapter(config(), "slide", el7041, s, 100))
reject(lambda: Adapter(config(), "slide", el7041, el7041.Settings(encoder_counts_per_rev=100), 0))

s = ds402.Settings(enable_delay=0, encoder_counts_per_rev=1000,
                   velocity_units_per_rev_per_second=100)
a = Adapter(config(True), "slide", ds402, s, 0)
for control, status in ((6,0x21),(7,0x23),(15,0x27)):
    assert a.step(control, 100, .002).drive_status == status
assert a.model.state.drive_position > 0
assert a.native.position_counts == 0
v = a.model.state.drive_velocity
assert a.step(11, 100, .002).drive_status == 7
assert 0 <= a.model.state.drive_velocity < v
reject(lambda: a.step(15, 0, .003))
# Legacy state machines still integrate by default.
legacy = el7041.Model(el7041.Settings(enable_delay=0))
legacy.step(1, 1000, .002)
assert legacy.position_counts > 0
print("mechanical native adapter checks passed")
