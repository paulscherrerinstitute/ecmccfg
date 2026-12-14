"""Opt-in DAQ 2.0.4 cycle-snapshot acceptance tests (SIM only)."""
import math
import unittest

ARRAYS = {'Motion': (100, 101), 'Hardware': (200, 201)}
AXES = ('TR_LO', 'TR_HI', 'CENTERY', 'GAPY')
RAW = ('ec0:s9:positionActual02', 'ec0:s9:positionActual01',
       'ec0:s14:positionActual01', 'ec0:s12:positionActual01')


class DAQSession:
    def __init__(self, rig):
        self.rig = rig
        self.client = rig.client

    def name(self, array, suffix):
        return self.rig.prefix + 'DAQ-' + array + '-' + suffix

    def enable(self, array, value):
        self.client.put(self.name(array, 'EnaCmd'), int(value))

    def frame(self, array):
        name = self.name(array, 'DataAct')
        raw = self.client.pv(name).get(use_monitor=False, timeout=self.client.timeout)
        if raw is None:
            raise AssertionError('missing DAQ waveform: ' + name)
        data = tuple(float(v) for v in raw)
        expected = (ARRAYS[array][0], 10, 2, -1, ARRAYS[array][1], 12, 2, -1)
        if (len(data) != 14 or not all(math.isfinite(v) for v in data)
                or data[0] != 2 or data[2:10] != expected
                or not 0 <= data[1] < 2**32 or data[1] != int(data[1])):
            raise AssertionError(f'invalid {array} DAQ frame: {data}')
        return data

    def fresh(self, array, previous):
        frame = None
        def updated():
            nonlocal frame
            frame = self.frame(array)
            # Timestamp is an unsigned 32-bit microsecond counter.
            return frame[1] != previous[1]
        self.rig.wait(updated, array + ' DAQ timestamp advances', 5)
        return frame

    def start(self):
        for array in ARRAYS:
            self.enable(array, 1)
            self.rig.wait(lambda: self.client.get(self.name(array, 'DataAct.NORD')) == 14,
                          array + ' complete waveform', 5)
            self.fresh(array, self.frame(array))

    def stop(self):
        for array in ARRAYS:
            self.enable(array, 0)

    def stationary(self):
        r = self.rig
        motion = self.frame('Motion')
        hardware = self.frame('Hardware')
        # Stable source comparisons avoid equating sequential CA reads
        # with samples from a single RT cycle.
        expected = [r.get(axis, '-PosSet') for axis in AXES]
        for actual, value in zip(motion[10:], expected):
            if abs(actual-value) > .002:
                raise AssertionError(f'DAQ motion data mismatch: {motion[10:]} vs {expected}')
        raw = [int(self.client.get(r.prefix+'SIM:'+entry+'-RB')) for entry in RAW]
        for index, (actual, value) in enumerate(zip(hardware[10:], raw)):
            # Internal counter PDOs may be represented as signed 16-bit.
            if index >= 2:
                equal = int(actual) & 0xffff == value & 0xffff
            else:
                equal = int(actual) == value
            if not equal:
                raise AssertionError(f'DAQ hardware data mismatch: {hardware[10:]} vs {raw}')


class DAQTests(unittest.TestCase):
    def setUp(self):
        self.rig.guard()
        self.daq = DAQSession(self.rig)
        self.addCleanup(self.cleanup)
        self.daq.stop()
        self.rig.prepare(self.loop)
        self.daq.start()

    def cleanup(self):
        try:
            self.daq.stop()
        finally:
            self.assertEqual(self.rig.stop_all(), [])

    def test_headers_and_source_values(self):
        self.daq.stationary()
        self.rig.move('TR_LO', .12)
        self.rig.move('TR_HI', -.08)
        self.rig.wait(lambda: all(abs(self.rig.get(a, '-VelAct')) < .005 for a in AXES),
                      'stationary unequal axis positions', 5)
        self.daq.stationary()

    def test_independent_enable_disable(self):
        d, r = self.daq, self.rig
        for array, other in (('Motion', 'Hardware'), ('Hardware', 'Motion')):
            for _ in range(2):
                d.enable(array, 0)
                # Drain any already queued asyn waveform callbacks.
                import time
                time.sleep(.3)
                frozen = d.frame(array)
                d.fresh(other, d.frame(other))
                r.assert_stays(lambda: d.frame(array) == frozen,
                               array + ' disabled waveform remains frozen', .4)
                d.enable(array, 1)
                d.fresh(array, frozen)

    def test_physical_and_virtual_motion(self):
        r, d = self.rig, self.daq
        for axis in ('TR_LO', 'CENTERY', 'GAPY'):
            r.put(axis, '.VELO', .12)
            origin = r.get(axis, '-PosAct')
            target = origin + (.25 if origin <= 0 else -.25)
            before = d.frame('Motion')
            hardware = d.frame('Hardware')
            r.start_move(axis, target)
            index = AXES.index(axis)+10
            r.wait(lambda: abs(d.frame('Motion')[index]-before[index]) > .03
                   and d.frame('Hardware')[10:] != hardware[10:],
                   axis + ' motion and encoder data progress', 8)
            r.wait(lambda: not r.get(axis, '-Busy')
                   and abs(r.get(axis, '-PosAct')-target) < .015,
                   axis + ' reaches target', 12)
            r.wait(lambda: all(abs(r.get(a, '-VelAct')) < .005 for a in AXES),
                   'encoder feedback settles', 5)
            d.stationary()
            r.move(axis, origin)

    def test_timestamp_and_channel_coherence(self):
        r, d = self.rig, self.daq
        # Match actual embedded timestamps, not CA read times.
        # Poll the latest frames; publication is independent for each array.
        import time
        motion, hardware = {}, {}
        deadline = time.monotonic()+5
        matched = set()
        while time.monotonic() < deadline and len(matched) < 3:
            r.plant.check()
            for array, cache in (('Motion', motion), ('Hardware', hardware)):
                frame = d.frame(array)
                cache[int(frame[1])] = frame
            matched.update(motion.keys() & hardware.keys())
            time.sleep(.005)
        self.assertGreaterEqual(len(matched), 3, 'DAQ arrays must share cycle timestamps')
        r.trace.append({'action': 'DAQ matched timestamps', 'count': len(matched)})
