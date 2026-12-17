"""Passive Channel Access update-rate checks for the HWSLIT hardware fixture."""
from collections import deque
from contextlib import ExitStack
from pathlib import Path
from threading import Lock
import time
import unittest

from slit.limit_modes import RW_SOFT_LIMITS_MASK

NS = 1_000_000_000
WARMUP_SECONDS = 10
SAMPLE_SECONDS = 15
HEARTBEAT = 'MCU-Updated'
HEARTBEAT_MIN_HZ = 998
HEARTBEAT_LIMIT_HZ = 1002
OTHER_PV_LIMIT_HZ = 102
MOTOR_FIELDS = ('DLLM', 'DHLM', 'HLM', 'LLM', 'RBV', 'STAT', 'VAL')
RECORDS = Path(__file__).with_name('pv_rate_records.txt')


class Monitor:
    def __init__(self, *, track_minimum=False):
        self.track_minimum = track_minimum
        self.minimum = None
        self.first_stamp = None
        self.connected = self.ready = self.active = self.incomplete = False
        self.updates = self.peak = self.timestamp_errors = 0
        self.previous = self.shortest_gap = None
        self.window = deque()

    def connection(self, conn, **_):
        if conn != self.connected:
            self.connected = conn
            self.ready = False
            self.previous = self.first_stamp = None
            self.window.clear()
            if self.active:
                self.incomplete = True

    def update(self, posixseconds=None, nanoseconds=None, **_):
        if not self.connected:
            return
        if not self.ready:
            # The initial subscription or reconnect snapshot is not an update.
            self.ready = True
            return
        if not self.active:
            return

        self.updates += 1
        if not posixseconds or nanoseconds is None or not 0 <= nanoseconds < NS:
            self.timestamp_errors += 1
            self.previous = self.first_stamp = None
            self.window.clear()
            return

        stamp = posixseconds * NS + nanoseconds
        if self.previous is not None:
            gap = stamp - self.previous
            if gap < 0:
                self.timestamp_errors += 1
                self.first_stamp = None
                self.window.clear()
            elif gap and (self.shortest_gap is None or gap < self.shortest_gap):
                self.shortest_gap = gap
        cutoff = stamp - NS
        if self.track_minimum:
            if self.first_stamp is None:
                self.first_stamp = stamp
            elif cutoff >= self.first_stamp and stamp != self.previous:
                # The count can reach a minimum just before a new event arrives.
                # Check the full half-open window [cutoff, stamp).
                while self.window and self.window[0] < cutoff:
                    self.window.popleft()
                count = len(self.window)
                self.minimum = count if self.minimum is None else min(count, self.minimum)
        self.previous = stamp
        while self.window and self.window[0] <= cutoff:
            self.window.popleft()
        self.window.append(stamp)
        self.peak = max(self.peak, len(self.window))


class PVRateTests(unittest.TestCase):
    def test_pv_update_rates_idle(self):
        self.measure(lambda: time.sleep(SAMPLE_SECONDS))

    def test_pv_update_rates_moving_synced_limits(self):
        self.measure(self.move_with_synced_limits, require_ready=True)
        for axis in self.rig.profile['physical']:
            pv = self.rig.prefix + axis + '.RBV'
            self.assertGreater(self.pv_rates['pvs'][pv]['updates'], 0, pv + ' did not update')

    def move_with_synced_limits(self):
        rig = self.rig
        axes = tuple(rig.profile['physical'])
        fields = ('.DLLM', '.DHLM', '.LLM', '.HLM', '-CfgDLLM-RB', '-CfgDHLM-RB',
                  '-CfgDLLM-En-RB', '-CfgDHLM-En-RB')
        limits = {axis: {field: rig.get(axis, field) for field in fields} for axis in axes}

        def check_limits(axis, sync):
            self.assertEqual(rig.get(axis, '-CfgSyncSftLim'), sync, axis)
            for field, value in limits[axis].items():
                self.assertAlmostEqual(rig.get(axis, field), value, delta=1e-6,
                                       msg=axis + field)

        def set_sync(axis, enabled):
            self.assertTrue(rig.authorized and rig.idle(), 'sync changes require idle preflighted axes')
            rig.client.put(rig.prefix + axis + '-CfgSyncSftLim', enabled)
            rig.wait_configuration(
                lambda: rig.get(axis, '-CfgSyncSftLim') == enabled
                and bool(int(rig.get(axis, '.MFLG')) & RW_SOFT_LIMITS_MASK) == bool(enabled),
                axis + ' motor acknowledges soft limit sync mode',
            )

        with ExitStack() as restore:
            for axis in axes:
                values = limits[axis]
                for dial, user, native, enable in (
                    ('.DLLM', '.LLM', '-CfgDLLM-RB', '-CfgDLLM-En-RB'),
                    ('.DHLM', '.HLM', '-CfgDHLM-RB', '-CfgDHLM-En-RB'),
                ):
                    self.assertEqual(values[enable], 1, axis + enable)
                    self.assertAlmostEqual(values[dial], values[native], delta=1e-6, msg=axis + dial)
                    self.assertAlmostEqual(values[user], values[dial], delta=1e-6, msg=axis + user)
                original = rig.get(axis, '-CfgSyncSftLim')
                if not original:
                    restore.callback(set_sync, axis, original)
                    set_sync(axis, 1)
                check_limits(axis, 1)
            try:
                for axis in axes:
                    origin = rig.origins[axis]
                    for target in (origin + rig.profile['step'], origin):
                        complete = rig.start(axis, target)
                        rig.wait(lambda: abs(rig.get(axis, '-VelAct')) >
                                 min(.005, rig.profile['velocity'] / 10),
                                 axis + ' moves while soft limits are synced')
                        for blade in axes:
                            check_limits(blade, 1)
                        rig.finish(axis, target, complete)
                        check_limits(axis, 1)
            except BaseException:
                rig.stop_all()
                rig.wait_configuration(rig.idle, 'stop before restoring soft limit sync mode')
                raise

    def measure(self, sample, *, require_ready=False):
        from epics import ca, dbr

        rig = self.rig
        heartbeat = rig.prefix + HEARTBEAT
        names = [rig.prefix + name[len('HWSLIT:'):] if name.startswith('HWSLIT:') else name
                 for name in RECORDS.read_text().splitlines()]
        names += [f'{rig.prefix}{axis}.{field}'
                  for axis in rig.profile['axes'] for field in MOTOR_FIELDS]
        monitors = {name: Monitor(track_minimum=name == heartbeat) for name in names}
        lock = Lock()

        def locked(callback):
            def dispatch(**kwargs):
                with lock:
                    callback(**kwargs)
            return dispatch

        with ExitStack() as subscriptions:
            for name, monitor in monitors.items():
                mask = dbr.DBE_VALUE
                if name.endswith('.STAT'):
                    mask |= dbr.DBE_ALARM
                pv = rig.client.factory(name, form='time', count=1,
                                        auto_monitor=mask, callback=locked(monitor.update),
                                        connection_callback=locked(monitor.connection))
                subscriptions.callback(pv.disconnect)
            ca.flush_io()
            time.sleep(WARMUP_SECONDS)
            with lock:
                missing = [name for name, monitor in monitors.items() if not monitor.ready]
                for monitor in monitors.values():
                    monitor.incomplete = not monitor.ready
                    monitor.active = True
            started = time.monotonic()
            try:
                if require_ready:
                    self.assertFalse(missing, "Monitors unavailable before motion: " + ", ".join(missing))
                sample()
            finally:
                with lock:
                    for monitor in monitors.values():
                        monitor.active = False
                    self.pv_rates = {
                        'sample_seconds': time.monotonic() - started,
                        'window_seconds': 1,
                        'pvs': {
                            name: {
                                'updates': monitor.updates,
                                'peak_window_hz': monitor.peak,
                                'min_window_hz': monitor.minimum,
                                'window_min_hz': HEARTBEAT_MIN_HZ if name == heartbeat else None,
                                'shortest_gap_us': (monitor.shortest_gap / 1000
                                                    if monitor.shortest_gap else None),
                                'window_limit_hz': (HEARTBEAT_LIMIT_HZ if name == heartbeat
                                                    else OTHER_PV_LIMIT_HZ),
                                'timestamp_errors': monitor.timestamp_errors,
                                'complete': monitor.ready and not monitor.incomplete,
                            }
                            for name, monitor in monitors.items()
                        },
                    }

        failures = []
        for pv, stats in self.pv_rates['pvs'].items():
            if not stats['complete']:
                failures.append(f'{pv} had incomplete monitor coverage')
            if stats['timestamp_errors']:
                failures.append(f'{pv} had {stats["timestamp_errors"]} timestamp errors')
            if stats['peak_window_hz'] > stats['window_limit_hz']:
                failures.append(f'{pv} peaked at {stats["peak_window_hz"]} Hz '
                                f'(limit {stats["window_limit_hz"]} Hz)')
        minimum = monitors[heartbeat].minimum
        if minimum is None:
            failures.append(heartbeat + ' did not deliver a full one-second sample')
        elif minimum < HEARTBEAT_MIN_HZ:
            failures.append(f'{heartbeat} fell to {minimum} Hz (minimum {HEARTBEAT_MIN_HZ} Hz)')
        self.assertFalse(failures, '\n'.join(failures))
