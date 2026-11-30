#!/usr/bin/env python3
"""Fake-clock lifecycle, bounded work and deterministic replay checks."""
import copy
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"tools/simulation"))
from mechanics.config import parse
from mechanics.runner import Runner, Command
from test_mechanics_config import fixture

def make():
    data = copy.deepcopy(fixture)
    data["clock"].update(step_s=.002, publish_s=.004, max_catch_up_steps=2,
                         max_input_age_s=.012)
    r = Runner(parse(data))
    assert r.status == "LOADED"
    assert r.wake(0) is None
    r.prepare()
    r.submit({"slide": Command(.005, enabled=True)}, 0)
    r.start(0)
    return r

def rejects(fn):
    try:
        fn()
    except (ValueError, RuntimeError):
        return
    raise AssertionError("expected rejection")

r = make()
assert r.wake(.001) is None
assert r.wake(.002) is None
f = r.wake(.004)
assert f.step == 2 and f.axes["slide"].drive_position > 0
assert r.acknowledge(f.step, .004)
assert r.feedback is None
rejects(lambda: r.reset())
r.stop()
assert r.wake(.006) is None
r.reset()
assert r.status == "LOADED" and r.step == 0

r = make()
assert r.wake(.006) is None
assert r.status == "STALE" and r.step == 0 and r.max_backlog == 3
rejects(lambda: r.start(.006))
r = make()
r.wake(.013)
assert r.status == "STALE" and "command" in r.reason
r = make()
r.disconnect()
assert r.status == "STALE" and r.feedback is None

r = make()
for i in range(1, 10):
    now = i*.002
    r.submit({"slide": Command(.005, enabled=True)}, now)
    r.wake(now)
assert r.status == "STALE" and "publication" in r.reason

def trace(batch):
    r = make()
    out = []
    for i in range(batch, 11, batch):
        now = i*.002
        r.submit({"slide": Command(.005, enabled=True)}, now)
        f = r.wake(now)
        if f:
            out.append(f.axes["slide"])
            assert r.acknowledge(f.step, now)
    return out
assert trace(1) == trace(2)
r = make()
rejects(lambda: r.submit({}, .001))
rejects(lambda: r.submit({"slide": Command(float("nan"))}, .001))
rejects(lambda: r.submit({"slide": Command(0)}, -.001))
r.wake(.004)
r.wake(.003)
assert r.status == "STALE"
r = make()
r.submit({"slide": Command(0, external_effort=1000)}, .002)
assert r.wake(.002) is None and r.status == "FAULTED"
assert r.step == 0 and r.feedback is None
print("mechanical runner checks passed")
