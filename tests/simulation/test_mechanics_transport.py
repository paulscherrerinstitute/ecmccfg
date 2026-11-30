#!/usr/bin/env python3
"""Mechanical transport selection and isolation checks; no IOC."""
import copy
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"tools/simulation"))
from mechanics.config import parse
from mechanics.transport import plan, require_isolation
from ioc import Slave
from test_mechanics_config import fixture

def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("expected rejection")

env = {"EPICS_CA_AUTO_ADDR_LIST":"NO", "EPICS_CA_ADDR_LIST":"127.0.0.1"}
require_isolation("TEST:SIM:", env)
reject(lambda: require_isolation("TEST:", env))
reject(lambda: require_isolation("TEST:SIM:", {}))
reject(lambda: require_isolation("TEST:SIM:", dict(env, EPICS_CA_ADDR_LIST="127.0.0.1 192.0.2.1")))
reject(lambda: require_isolation("TEST:SIM:", dict(env, EPICS_CA_NAME_SERVERS="192.0.2.1")))
cfg = parse(copy.deepcopy(fixture))
slave = Slave(0,14,"EL7041")
targets = plan(cfg,[slave],{})
assert len(targets)==1 and targets[0][2]=="01"
reject(lambda: plan(cfg,[Slave(0,14,"EL7041-0052")],{}))
reject(lambda: plan(cfg,[slave],{"ec0.s99":{}}))
reject(lambda: plan(cfg,[slave],{"ec0.s14":{"initial_position_revs":0}}))
reject(lambda: plan(cfg,[slave],{"ec0.s14":{"channel":2}}))
print("mechanics transport selection checks passed")

# Option-driven 7062 uses the existing native CSV/CSP capability checks.
for hw in ("EL7062", "EL7062_OPT", "MO7062-0100_OPT"):
    data = copy.deepcopy(fixture)
    a = data["axes"]["slide"]
    a["target"].update(hardware=hw, channel="02")
    a["encoder"].update(counter_bits=32, counts_per_output_unit=200000.)
    native = {"ec0.s14.ch02": {"encoder_counts_per_rev": 1000}}
    resolved = plan(parse(data), [Slave(0,14,hw)], native)
    assert resolved[0][2] == "02"
    a["target"]["hardware"] = "EL7062_CST_OPT"
    reject(lambda: plan(parse(data), [Slave(0,14,"EL7062_CST_OPT")], native))

# Both names describe the same legacy CSV PDO configuration; no broad aliasing.
for requested, discovered in (("EL7211-9014", "EL7211-0010"), ("EL7211-0010", "EL7211-9014")):
    data = copy.deepcopy(fixture)
    a = data["axes"]["slide"]
    a["target"].update(hardware=requested)
    a["encoder"].update(counter_bits=32, counts_per_output_unit=200000.)
    native = {"ec0.s14.ch01": {"encoder_counts_per_rev": 1000}}
    assert plan(parse(data), [Slave(0,14,discovered)], native)[0][1].hardware == discovered
    reject(lambda: plan(parse(data), [Slave(0,14,"EL7211-9014_STD")], native))
