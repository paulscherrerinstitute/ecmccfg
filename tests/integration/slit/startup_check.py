#!/usr/bin/env python3
"""Explicit fresh-IOC startup check; no restart or writes to a non-SIM IOC."""
import argparse
import json
from pathlib import Path
from slit.run import DEFAULT_CONFIG
from slit.rig import Client, Rig
from slit.plant import Plant, PlantThread


def check_startup(rig, order, fault):
    client, prefix = rig.client, rig.prefix
    rig.guard()
    if client.get(prefix+'SIM:SlitTest:StartupOrder') != order:
        raise AssertionError('startup order marker differs from requested scenario')
    if client.get(prefix+'SIM:SlitTest:StartupFault') != fault:
        raise AssertionError('startup fault marker differs from requested scenario')
    rig.wait(lambda: client.get(prefix+'MCU-AppMode') == 1
             and client.get(prefix+'m0-Stat-OK') == 1,
             'controller and bus operational', 20)
    rig.wait(lambda: all(rig.get(a, '-InStartup') == 0 for a in rig.names),
             'unrelated axes leave startup', 20)
    if fault:
        # Check the fault before starting the plant, which publishes a new
        # DS402 status image. Do not reset the fault to obtain startup success.
        rig.wait(lambda: rig.get('PROBE', '-ErrId') != 0,
                 'injected DS402 startup fault is visible', 20)
    else:
        rig.wait(lambda: rig.get('PROBE', '-InStartup') == 0
                 and rig.get('PROBE', '-ErrId') == 0,
                 'healthy DS402 axis leaves startup', 20)
    for a in rig.names:
        rig.check_native_error(a)
        if rig.get(a, '-Busy') or rig.get(a, '.DMOV') != 1:
            raise AssertionError(a+': unexpected startup motion or incomplete motor record')
    counter = prefix+'SIM:SlitTest:PLC:counter'
    first = client.get(counter)
    rig.wait(lambda: client.get(counter) > first,
             'independent PLC executes without resetting the DS402 fault', 5)


class StartupPoll:
    """Read-only checks before the coupled plant is started."""
    def check(self):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', required=True)
    parser.add_argument('--order', type=int, choices=(0, 1), required=True)
    parser.add_argument('--fault', type=int, choices=(0, 1), default=0)
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    if not args.prefix.endswith(':'):
        parser.error('prefix must end with :')
    from epics import PV
    profile = json.loads((args.config/'profile.json').read_text())
    client = Client(PV)
    rig = Rig(profile, args.prefix, client, StartupPoll())
    plant = None
    try:
        check_startup(rig, args.order, args.fault)
        plant = Plant(profile, args.prefix+'SIM:', PV, PlantThread)
        rig.plant = plant
        plant.start()
        # No prepare() or global reset: that would conceal startup defects.
        rig.move('TR_LO', .08)
        rig.move('TR_LO', 0)
        rig.move('TR_HI', -.08)
        rig.move('TR_HI', 0)
        rig.kinematics()
        print('Startup scenario passed:', args.order, args.fault)
    finally:
        try:
            if plant is not None:
                errors = rig.stop_all()
                if errors:
                    raise RuntimeError('startup cleanup: '+str(errors))
        finally:
            if plant is not None:
                plant.close()
            client.close()


if __name__ == '__main__':
    main()
