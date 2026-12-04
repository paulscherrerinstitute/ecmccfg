#!/usr/bin/env python3
"""Opt-in bounded SIM endurance and RT diagnostic measurement."""
import argparse
import json
import math
import statistics
import threading
import time
from pathlib import Path
from slit.run import DEFAULT_CONFIG
from slit.rig import Client, Rig
from slit.plant import Plant, PlantThread
from slit_recovery import motor_idle


TIMING = ('ThdExeMin', 'ThdExeAvg', 'ThdExeMax', 'ThdLatMin',
          'ThdLatMax', 'ThdPrdMin', 'ThdPrdMax')


def summarize(rows, rate):
    if not rows or not math.isfinite(rate) or rate <= 0:
        raise ValueError('missing timing observations or invalid rate')
    period = 1e9/rate
    result = {}
    for name in TIMING:
        values = [row[name] for row in rows]
        if not all(math.isfinite(v) for v in values):
            raise AssertionError('nonfinite timing: '+name)
        result[name] = dict(min_ns=min(values), median_ns=statistics.median(values),
                            max_ns=max(values))
    result['period_ns'] = period
    result['peak_execution_fraction'] = result['ThdExeMax']['max_ns']/period
    result['median_window_average_fraction'] = result['ThdExeAvg']['median_ns']/period
    return result


def observe(rig, seconds, rows, stop, failures, baseline):
    try:
        end = time.monotonic()+seconds
        while time.monotonic() < end and not stop.is_set():
            c, p = rig.client, rig.prefix
            row = {key: c.get(p+'MCU-'+key) for key in TIMING}
            row['elapsed_s'] = seconds-(end-time.monotonic())
            row['domain_fail_total'] = c.get(p+'m0-Dom0-FailCntrTot')
            rows.append(row)
            if c.get(p+'m0-Stat-OK') != 1 or row['domain_fail_total'] != baseline:
                raise AssertionError('EtherCAT health changed during normal endurance')
            for a in rig.names:
                if rig.get(a, '-ErrId'):
                    raise AssertionError(a+': fault during endurance')
            for a in rig.profile['physical']:
                if abs(rig.get(a, '-PosAct')) > .65:
                    raise AssertionError(a+': endurance travel bound exceeded')
            stop.wait(.2)
    except Exception as error:
        failures.append(str(error))
        stop.set()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', required=True)
    parser.add_argument('--rate', type=int, choices=(1000, 2000), required=True)
    parser.add_argument('--loop', choices=('open', 'closed'), default='closed')
    parser.add_argument('--seconds', type=float, default=60)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--max-execution-fraction', type=float)
    parser.add_argument('--idle-only', action='store_true')
    args = parser.parse_args()
    if not args.prefix.endswith(':') or not 1 <= args.seconds <= 86400:
        parser.error('use a dedicated IOC prefix and duration of 1..86400 seconds')
    if args.max_execution_fraction is not None and not 0 < args.max_execution_fraction <= 1:
        parser.error('execution fraction must be in (0,1]')
    from epics import PV, ca
    profile = json.loads((DEFAULT_CONFIG/'profile.json').read_text())
    client = Client(PV)
    plant = Plant(profile, args.prefix+'SIM:', PV, PlantThread)
    rig = Rig(profile, args.prefix, client, plant)
    rows, failures = [], []
    stop = threading.Event()
    worker = None
    authorized = False
    document = {'rate': args.rate, 'loop': args.loop, 'seconds_requested': args.seconds,
                'idle_only': args.idle_only, 'completed_moves': 0}
    try:
        rig.guard()
        if client.get(args.prefix+'MCU-Cfg-Rate') != args.rate:
            raise AssertionError('IOC rate does not match requested rate')
        authorized = True
        plant.start()
        rig.prepare(args.loop)
        baseline = client.get(args.prefix+'m0-Dom0-FailCntrTot')
        # Independent CA client/context avoids sharing PV objects across threads.
        context = ca.current_context()
        def monitor():
            ca.attach_context(context)
            observer = Client(PV)
            try:
                observe(Rig(profile, args.prefix, observer, plant), args.seconds,
                        rows, stop, failures, baseline)
            finally:
                observer.close()
                ca.detach_context()
        worker = threading.Thread(target=monitor)
        worker.start()
        end = time.monotonic()+args.seconds
        while time.monotonic() < end and not stop.is_set():
            if args.idle_only:
                stop.wait(.2)
                continue
            for axis, target in (('TR_LO', .12), ('TR_LO', 0),
                                 ('TR_HI', -.12), ('TR_HI', 0),
                                 ('CENTERY', .08), ('CENTERY', 0),
                                 ('GAPY', .12), ('GAPY', 0)):
                if time.monotonic() >= end or stop.is_set():
                    break
                rig.move(axis, target)
                rig.wait(lambda: motor_idle(rig, rig.names), 'endurance motor completion', 10)
                rig.kinematics()
                document['completed_moves'] += 1
        if not args.idle_only and not document['completed_moves']:
            raise AssertionError('no completed endurance movement')
        stop.set()
        worker.join()
        if failures:
            raise AssertionError('; '.join(failures))
        document['timing'] = summarize(rows, args.rate)
        if args.max_execution_fraction is not None:
            if document['timing']['peak_execution_fraction'] > args.max_execution_fraction:
                raise AssertionError('peak execution exceeds requested cycle fraction')
    except BaseException as error:
        document['error'] = str(error)
        raise
    finally:
        stop.set()
        if worker is not None:
            worker.join()
        try:
            if authorized:
                document['cleanup_errors'] = rig.stop_all()
        finally:
            plant.close()
            client.close()
            document['observations'] = rows
            document['monitor_errors'] = failures
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(document, indent=2)+'\n')
        if document.get('cleanup_errors'):
            raise RuntimeError(str(document['cleanup_errors']))


if __name__ == '__main__':
    main()
