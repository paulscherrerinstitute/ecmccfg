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
