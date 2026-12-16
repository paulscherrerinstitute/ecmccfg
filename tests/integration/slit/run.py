#!/usr/bin/env python3
"""Run modular slit acceptance tests against the dedicated SIM IOC (never hardware)."""
import argparse
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import signal
import sys
import time
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools/simulation'))
sys.path.insert(0, str(ROOT / 'tests/integration'))
from slit.plant import Plant, PlantThread
from slit.rig import Client, Rig

MODULES = ('motion', 'limits', 'enable', 'feedback', 'noise', 'sync', 'brake', 'torque', 'native', 'softlimit_sync', 'softlimit_modes', 'homing', 'interfaces', 'motor', 'isolation', 'target_write', 'encoder_power', 'encoder_handover', 'pvt', 'stall', 'coupled_stop', 'concurrent', 'disturbance', 'backlash', 'filters', 'controller', 'monitoring', 'touch_probe', 'position_compare')
MODULES += ('ds402_lifecycle', 'no_sm', 'virtual', 'sampler', 'plc_communication', 'randomized', 'motor_compliance', 'enable_ownership')
MODULES += ('sequence',)
PLUGIN_MODULES = ('safety', 'daq', 'plugin_coexistence', 'fft', 'grbl')
DEFAULT_REPORT = ROOT / 'test-results/slit/slit-report.json'
DEFAULT_CONFIG = Path(__file__).resolve().parent / 'ioc'


def make_suite(rig, loops, modules, patterns=()):
    tests = []
    for loop in loops:
        for module in modules:
            loaded = unittest.defaultTestLoader.loadTestsFromModule(importlib.import_module('slit.cases.' + module))
            for group in loaded:
                for test in group:
                    if patterns and not any(pattern in test.id() for pattern in patterns):
                        continue
                    test.rig, test.loop = rig, loop
                    tests.append(test)
    return unittest.TestSuite(tests)


class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []
        self.infrastructure_failure = None

    def getDescription(self, test):
        owner = getattr(test, 'test_case', test)
        return f'[{owner.loop}] {test.id()}'

    def startTest(self, test):
        self.started = time.monotonic()
        if hasattr(self, 'total_tests'):
            self.stream.write(f'[{getattr(self, "start_index", 1) + self.testsRun}/{self.total_tests}; '
                              f'{self.testsRun} done, {self.total_tests - getattr(self, "start_index", 1) - self.testsRun} left] ')
            self.stream.flush()
        super().startTest(test)

    def record(self, test, status, detail=''):
        try:
            test.rig.plant.check()
            test.rig.client.get(test.rig.prefix+'MCU-AppMode')
        except Exception as error:
            if self.infrastructure_failure is None:
                self.infrastructure_failure = str(error)
                self.stream.writeln('Fatal slit infrastructure failure: '+str(error))
            self.stop()
        try:
            snapshot = (test.rig.snapshot() if self.infrastructure_failure is None
                        else {'infrastructure_failure': self.infrastructure_failure})
        except Exception as error:
            snapshot = {'snapshot_error': str(error)}
        self.records.append({'test': test.id(), 'loop': test.loop, 'status': status,
                             'seconds': time.monotonic() - self.started, 'detail': detail,
                             'snapshot': snapshot})

    def addSuccess(self, test):
        self.record(test, 'passed')
        super().addSuccess(test)

    def addFailure(self, test, error):
        self.record(test, 'failed', self._exc_info_to_string(error, test))
        super().addFailure(test, error)

    def addError(self, test, error):
        self.record(test, 'error', self._exc_info_to_string(error, test))
        super().addError(test, error)

    def addSubTest(self, test, subtest, err):
        if err is not None:
            self.record(test, 'failed' if issubclass(err[0], test.failureException)
                        else 'error', self._exc_info_to_string(err, test))
        super().addSubTest(test, subtest, err)

    def addSkip(self, test, reason):
        self.record(test, 'skipped', reason)
        super().addSkip(test, reason)


def write_reports(path, document):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2) + '\n')
    suite = ET.Element('testsuite', name='ECMC slit simulation', tests=str(len(document['tests'])))
    for item in document['tests']:
        case = ET.SubElement(suite, 'testcase', name=item['loop'] + ':' + item['test'], time=str(item['seconds']))
        if item['status'] in ('failed', 'error', 'skipped'):
            tag = {'failed': 'failure', 'error': 'error', 'skipped': 'skipped'}[item['status']]
            ET.SubElement(case, tag).text = item['detail']
    ET.ElementTree(suite).write(path.with_suffix('.xml'), encoding='utf-8', xml_declaration=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', help='IOC prefix including trailing colon, e.g. c6025a-08:')
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG, help='dedicated simulation IOC directory (default: adjacent ioc/)')
    parser.add_argument('--loop', choices=('open', 'closed', 'both'), default='both')
    parser.add_argument('--case', choices=MODULES + PLUGIN_MODULES, action='append', help='select modules; repeatable')
    parser.add_argument('--no-safety', action='store_true', help='exclude safety and coexistence tests (IOC must be configured accordingly)')
    parser.add_argument('--grbl', action='store_true', help='include experimental GRBL case (requires ENABLE_GRBL_PLUGIN=1)')
    parser.add_argument('--no-fft', action='store_true', help='exclude FFT tests (IOC must be configured accordingly)')
    parser.add_argument('--no-daq', action='store_true', help='exclude DAQ and coexistence tests (IOC must be configured accordingly)')
    parser.add_argument('--test', action='append', default=[],
                        help='select test ID/name containing this substring; repeatable (OR)')
    parser.add_argument('--run', action='store_true', help='connect, start the coupled plant and execute motion/fault tests')
    parser.add_argument('--plant-only', action='store_true', help='run the coupled plant without issuing motion test commands')
    parser.add_argument('--keep-going', action='store_true', help='continue after a failed test (default: fail fast)')
    parser.add_argument('--report', type=Path, default=DEFAULT_REPORT,
                        help='JSON report (default: repo test-results/slit/slit-report.json); matching JUnit XML is also written')
    parser.add_argument('--startat', type=int, default=1, help='start at this 1-based index after case/test/loop filtering')
    args = parser.parse_args(argv)
    if args.startat < 1: parser.error('--startat must be at least 1')
    if args.plant_only and args.startat != 1: parser.error('--startat cannot be used with --plant-only')
    if args.run and args.plant_only:
        parser.error('choose --run or --plant-only')
    profile = json.loads((args.config / 'profile.json').read_text())
    loops = ('open', 'closed') if args.loop == 'both' else (args.loop,)
    excluded = set()
    if args.no_safety:
        excluded.update(('safety', 'plugin_coexistence'))
    if args.no_fft:
        excluded.add('fft')
    if args.no_daq:
        excluded.update(('daq', 'plugin_coexistence'))
    if args.case and excluded.intersection(args.case):
        parser.error('selected plugin case conflicts with --no-safety, --no-daq or --no-fft')
    modules = args.case or tuple(m for m in MODULES + PLUGIN_MODULES if m not in excluded and (m != 'grbl' or args.grbl))
    if args.plant_only and args.test:
        parser.error('--test cannot be used with --plant-only')
    selected = make_suite(None, loops, modules, args.test)
    total_tests = selected.countTestCases()
    if not args.plant_only and total_tests and args.startat > total_tests:
        parser.error('--startat exceeds selected test count')
    selected = unittest.TestSuite(list(selected)[args.startat - 1:])
    if not args.plant_only and selected.countTestCases() == 0:
        parser.error('no tests match the requested module/name filters')
    if not (args.run or args.plant_only):
        for test in selected:
            print(f'[{test.loop}] {test.id()}')
        print('Plan only; no EPICS connection or writes. Add --prefix IOC: --run to execute.')
        return 0
    if not args.prefix or not args.prefix.endswith(':'):
        parser.error('--prefix ending in : is required for live tests')
    from epics import PV
    client = Client(PV)
    plant = Plant(profile, args.prefix + 'SIM:', PV, PlantThread)
    rig = Rig(profile, args.prefix, client, plant)
    document = {'utc': datetime.now(timezone.utc).isoformat(), 'prefix': args.prefix,
                'profile': profile, 'tests': [], 'cleanup_errors': []}
    def interrupted(_signal, _frame):
        raise KeyboardInterrupt
    old_handler = signal.signal(signal.SIGTERM, interrupted)
    authorized = False
    result = None
    exit_code = 0
    try:
        rig.guard()  # Before any plant writes or motion commands.
        if not args.plant_only and any('.pvt.' in test.id() for test in selected):
            from slit_pvt import check_profile_support
            check_profile_support(client, args.prefix, profile['axes'])
        authorized = True
        plant.start()
        rig.wait(lambda: all(rig.get(axis, '-InStartup') == 0 for axis in rig.names), 'IOC axis startup completes', 15)
        if args.plant_only:
            print('Coupled slit plant running. Ctrl+C stops it; do not run another model on slaves 9/12/14/20.')
            while True:
                plant.check()
                time.sleep(.2)
        suite = unittest.TestSuite(list(make_suite(rig, loops, modules, args.test))[args.startat - 1:])
        def make_result(*arguments):
            nonlocal result
            result = Result(*arguments)
            result.total_tests = total_tests
            result.start_index = args.startat
            return result
        result = unittest.TextTestRunner(verbosity=2, resultclass=make_result, failfast=not args.keep_going).run(suite)
        document['tests'] = result.records
        document['trace'] = rig.trace
        if result.infrastructure_failure is not None:
            document['infrastructure_failure'] = result.infrastructure_failure
        exit_code = 0 if result.wasSuccessful() and result.infrastructure_failure is None else 1
    except KeyboardInterrupt:
        document['interrupted'] = True
        exit_code = 130
    except Exception as error:
        document['error'] = str(error)
        print('Slit tests stopped: ' + str(error), file=sys.stderr)
        exit_code = 1
    finally:
        if authorized:
            plant.clear_faults()
            document['cleanup_errors'] = rig.stop_all()
        plant.close()
        if plant.failure_details is not None:
            document['plant_failure'] = plant.failure_details
        client.close()
        signal.signal(signal.SIGTERM, old_handler)
        if args.run:
            if result is not None:
                document['tests'] = result.records
            write_reports(args.report, document)
    return 1 if document['cleanup_errors'] else exit_code


if __name__ == '__main__':
    raise SystemExit(main())
