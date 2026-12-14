"""Opt-in safety plugin tests. Never run against physical hardware."""
import unittest

AXES = ('TR_LO', 'TR_HI')


class SafetyTests(unittest.TestCase):
    def io(self, slave, entry):
        return self.rig.prefix + f'SIM:ec0:s{slave}:{entry}'

    def command(self, channel, value):
        self.rig.client.put(self.io(23, f'binaryInput{channel:02d}'), value)

    def feedback(self):
        return int(self.rig.client.get(self.io(24, 'binaryOutput01')))

    def enabled(self, axes):
        return all(int(self.rig.get(a, '-EnaAct')) == int(a in axes)
                   for a in AXES)

    def setUp(self):
        self.rig.guard()
        # Missing plugin I/O is a failure, not a skip.
        self.feedback()
        self.addCleanup(self.cleanup)
        self.command(1, 1)
        self.command(2, 1)
        self.rig.prepare(self.loop)
        self.assertEqual(self.rig.stop_all(), [])
        self.rig.wait(lambda: self.enabled(set()) and self.feedback() == 1,
                      'all disabled standstill feedback', 12)

    def cleanup(self):
        try:
            self.command(1, 0)
            self.assertEqual(self.rig.stop_all(), [])
        finally:
            self.command(2, 1)
            self.command(1, 1)

    def test_feedback_requires_all_disabled(self):
        for axis in AXES:
            self.rig.put(axis, '-EnaCmd', 1)
            self.rig.wait(lambda: self.enabled({axis}) and self.feedback() == 0,
                          'one enabled axis suppresses feedback', 8)
            self.rig.assert_stays(lambda: self.enabled({axis}) and self.feedback() == 0,
                                  'mixed enable state never asserts feedback', .4)
            self.rig.put(axis, '-EnaCmd', 0)
            self.rig.wait(lambda: self.enabled(set()) and self.feedback() == 1,
                          'feedback restored only after both disabled', 8)

    def test_rampdown_and_recovery(self):
        r = self.rig
        axis = 'TR_LO'
        r.put(axis, '.VELO', .15)
        start = r.get(axis, '-PosAct')
        target = start + (.5 if start <= 0 else -.5)
        r.start_move(axis, target)
        r.wait(lambda: abs(r.get(axis, '-VelAct')) > .04,
               'motion before safety trip', 6)
        self.command(1, 0)
        r.wait(lambda: self.enabled(set()) and self.feedback() == 1
               and abs(r.get(axis, '-VelAct')) < .005,
               'rampdown reaches disabled standstill', 10)
        self.assertGreater(abs(r.get(axis, '-PosAct') - target), .03)
        stopped = r.get(axis, '-PosAct')
        r.assert_stays(lambda: self.enabled(set()) and self.feedback() == 1
                       and abs(r.get(axis, '-PosAct') - stopped) < .015,
                       'trip remains stopped', .5)
        self.command(1, 1)
        r.reset()
        r.move(axis, stopped + (-.1 if stopped > 0 else .1))

    def test_velocity_limit_and_release(self):
        r = self.rig
        axis = 'TR_LO'
        self.command(2, 0)
        # 0.05 configured limit, 95% trajectory clamp.
        r.put(axis, '.VELO', .15)
        origin = r.get(axis, '-PosAct')
        target = origin + (.2 if origin <= 0 else -.2)
        r.start_move(axis, target)
        r.wait(lambda: abs(r.get(axis, '-VelAct')) > .025,
               'limited motion starts', 8)
        r.assert_stays(lambda: r.get(axis, '-EnaAct') == 1
                       and r.get(axis, '-ErrId') == 0
                       and abs(r.get(axis, '-VelAct')) <= .052,
                       'active velocity limit bounds actual speed', .6)
        self.command(2, 1)
        r.wait(lambda: abs(r.get(axis, '-VelAct')) > .065,
               'speed recovers after limit released', 5)
        r.wait(lambda: not r.get(axis, '-Busy')
               and abs(r.get(axis, '-PosAct') - target) < .015,
               'released move reaches target', 12)

    def test_virtual_axis_trip_and_no_replay(self):
        r = self.rig
        axis = 'CENTERY'
        for _ in range(2):
            origin = r.get(axis, '-PosAct')
            target = origin + (.4 if origin <= 0 else -.4)
            r.put(axis, '.VELO', .12)
            r.start_move(axis, target)
            r.wait(lambda: all(abs(r.get(a, '-VelAct')) > .025 for a in AXES),
                   'both physical axes moving under virtual master', 8)
            self.command(1, 0)
            r.wait(lambda: self.enabled(set()) and self.feedback() == 1
                   and all(abs(r.get(a, '-VelAct')) < .005 for a in AXES),
                   'coordinated trip stops both blades', 12)
            stopped = {a: r.plant.physical_position(a) for a in AXES}
            self.assertGreater(abs(r.get(axis, '-PosAct') - target), .03)
            self.command(1, 1)
            r.assert_stays(lambda: self.enabled(set())
                           and all(abs(r.plant.physical_position(a) - stopped[a]) < .015
                                   for a in AXES),
                           'release alone cannot replay virtual motion', .6)
            r.reset()
            r.move(axis, origin)
            self.assertEqual(r.stop_all(), [])

    def test_probe_isolation_during_trip(self):
        r = self.rig
        probe = r.profile['probe_axis']['name']
        r.put(probe, '-RstCmd', 1)
        r.wait(lambda: r.get(probe, '-ErrId') == 0, 'probe ready', 5)
        origin = r.get(probe, '-PosAct')
        target = origin + (.3 if origin <= 0 else -.3)
        r.stage_native(probe, 3, target, .06)
        r.execute_native(probe)
        r.wait(lambda: abs(r.get(probe, '-VelAct')) > .02,
               'independent probe moving before trip', 6)
        self.command(1, 0)
        r.wait(lambda: self.enabled(set()) and self.feedback() == 1,
               'slit group disabled', 8)
        r.assert_stays(lambda: r.get(probe, '-EnaAct') == 1
                       and r.get(probe, '-ErrId') == 0
                       and abs(r.get(probe, '-VelAct')) > .02,
                       'slit trip does not stop independent probe', .4)
        r.wait_native_stopped(probe, target, timeout=12)
        self.command(1, 1)
        r.stage_native(probe, 3, origin, .1)
        r.execute_native(probe)
        r.wait_native_stopped(probe, origin, timeout=12)
        r.put(probe, '-ExeCmd', 0)
