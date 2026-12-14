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
