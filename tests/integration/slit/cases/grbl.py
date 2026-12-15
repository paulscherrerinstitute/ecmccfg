"""Experimental GRBL external setpoint regression, dedicated virtual axes."""
import math
import time
import unittest


class GRBLTests(unittest.TestCase):
    def get(self, name):
        return self.rig.client.get(self.rig.prefix + 'SIM:GRBL:' + name)

    def put(self, name, value):
        self.rig.client.put(self.rig.prefix + 'SIM:GRBL:' + name, value)

    def plugin_enabled(self):
        return self.rig.client.get(self.rig.prefix + 'Plugin-GRBL0-Enable-RB')

    def plugin_enable(self, value):
        self.rig.client.put(self.rig.prefix + 'Plugin-GRBL0-Enable', value)
        self.wait_endpoint(lambda: self.plugin_enabled() == value,
                           f'GRBL plugin enable={value}', 15)

    def cleanup(self):
        if self.get('busy'):
            self.put('halt', 1)
        self.put('execute', 0)
        self.put('enable', 0)
        self.rig.wait(lambda: all(self.rig.get(axis, '-EnaAct') == 0
                                  for axis in ('GRBL_X', 'GRBL_Y')),
                      'GRBL axes disabled', 5)
        self.put('halt', 0)
        self.put('resume', 0)
        self.plugin_enable(0)

    def diagnostics(self):
        result = {key: self.get(key) for key in
                  ('busy', 'parserBusy', 'error', 'enabled', 'row', 'result')}
        result['pluginEnabled'] = self.plugin_enabled()
        for axis in ('GRBL_X', 'GRBL_Y'):
            result[axis] = {suffix: self.rig.get(axis, suffix) for suffix in
                            ('-PosSet', '-PosAct', '-EnaAct', '-ErrId', '-TrjSrcTyp-RB')}
        return result

    def wait_endpoint(self, predicate, description, timeout=10):
        try:
            self.rig.wait(predicate, description, timeout)
        except AssertionError as exc:
            raise AssertionError(f'{description}: GRBL snapshot {self.diagnostics()}') from exc

    def at(self, x, y):
        self.assertEqual(self.get('error'), 0)
        for axis in ('GRBL_X', 'GRBL_Y'):
            self.assertEqual(self.rig.get(axis, '-ErrId'), 0)
        return all(abs(self.rig.get(axis, '-PosSet') - target) < .015
                   and abs(self.rig.get(axis, '-PosAct') - target) < .015
                   for axis, target in (('GRBL_X', x), ('GRBL_Y', y)))

    def prepare(self):
        self.rig.guard()
        for axis, number in (('GRBL_X', 14), ('GRBL_Y', 15)):
            self.assertEqual(self.rig.get(axis, '-Id'), number)
        self.assertEqual(self.plugin_enabled(), 0, 'GRBL must start inactive')
        self.wait_endpoint(lambda: not self.get('busy'), 'GRBL initialized', 15)
        self.put('execute', 0)
        self.put('halt', 0)
        self.put('resume', 0)
        self.addCleanup(self.cleanup)

    def enable_axes(self):
        self.plugin_enable(1)
        self.wait_endpoint(lambda: not self.get('busy'), 'GRBL initialized', 15)
        self.put('enable', 1)
        self.rig.wait(lambda: self.get('enabled') == 1, 'GRBL axes enabled', 5)
        for axis in ('GRBL_X', 'GRBL_Y'):
            self.assertEqual(self.rig.get(axis, '-TrjSrcTyp-RB'), 1)

    def start_program(self):
        self.put('execute', 0)
        # Allow the test PLC to observe the falling edge before retriggering.
        time.sleep(.1)
        self.put('execute', 1)
        self.rig.wait(lambda: self.get('busy') == 1, 'GRBL program starts', 5)

    def run_program(self):
        self.start_program()
        self.wait_endpoint(lambda: self.at(.2, 0), 'linear endpoint', 10)
        self.wait_endpoint(lambda: self.at(.2, .2), 'arc endpoint', 10)
        self.wait_endpoint(lambda: not self.get('busy') and self.at(0, .2),
                      'program completes at final endpoint', 10)
        self.assertEqual(self.get('result'), 0)

    def assert_stable(self, predicate, description, duration=.4):
        """Observe several native readback scans, not just one stale value."""
        deadline = time.monotonic() + duration
        while True:
            self.rig.plant.check()
            self.assertTrue(predicate(), description)
            if time.monotonic() >= deadline:
                return
            time.sleep(.05)

    def test_linear_arc_endpoints(self):
        self.prepare()
        self.enable_axes()
        self.run_program()

    def test_idle_enable_cycles(self):
        self.prepare()
        for _ in range(3):
            self.plugin_enable(1)
            self.assert_stable(lambda: self.plugin_enabled() == 1 and not self.get('busy'),
                               'enabled idle plugin must remain idle')
            self.plugin_enable(0)
            self.assert_stable(lambda: self.plugin_enabled() == 0 and not self.get('busy'),
                               'disabled plugin must remain idle')

    def test_disabled_commands_rejected(self):
        self.prepare()
        positions = {axis: self.rig.get(axis, '-PosAct') for axis in ('GRBL_X', 'GRBL_Y')}
        row = self.get('row')
        self.put('enable', 1)
        self.put('execute', 1)
        self.wait_endpoint(lambda: self.get('result') != 0, 'inactive execute rejected', 5)
        self.assert_stable(
            lambda: self.plugin_enabled() == 0 and not self.get('busy')
            and self.get('row') == row
            and all(self.rig.get(axis, '-EnaAct') == 0
                    and abs(self.rig.get(axis, '-PosAct') - pos) < .001
                    for axis, pos in positions.items()),
            'inactive plugin must neither enable axes nor move')
        self.put('execute', 0)
        self.put('enable', 0)

    def test_repeated_program_and_disable_guard(self):
        self.prepare()
        self.enable_axes()
        # Idle, but axes are enabled: disabling processing must be refused.
        self.rig.client.put(self.rig.prefix + 'Plugin-GRBL0-Enable', 0)
        self.assert_stable(lambda: self.plugin_enabled() == 1,
                           'disable must be refused with enabled axes')
        self.rig.client.put(self.rig.prefix + 'Plugin-GRBL0-Enable', 1)
        for _ in range(2):
            self.run_program()
        self.put('execute', 0)
        self.put('enable', 0)
        self.wait_endpoint(lambda: all(self.rig.get(axis, '-EnaAct') == 0
                                      for axis in ('GRBL_X', 'GRBL_Y')),
                           'both GRBL axes disabled', 5)
        self.plugin_enable(0)

    def test_arc_geometry(self):
        self.prepare()
        self.enable_axes()
        self.start_program()
        self.wait_endpoint(lambda: self.at(.2, 0), 'start of arc', 10)
        samples = []

        def observe_arc():
            self.assertEqual(self.get('error'), 0)
            x = self.rig.get('GRBL_X', '-PosSet')
            y = self.rig.get('GRBL_Y', '-PosSet')
            # G3: center (0.2, 0.1), radius 0.1, right semicircle.
            if .035 <= y <= .165:
                samples.append((x, y))
                self.assertGreater(x, .235, 'arc must bulge to the right')
                self.assertLess(abs(math.hypot(x - .2, y - .1) - .1), .02,
                                'arc radius error')
            return self.at(.2, .2)

        self.wait_endpoint(observe_arc, 'arc geometry and endpoint', 10)
        self.assertGreaterEqual(len(samples), 2, 'arc interior must be observed')
        self.wait_endpoint(lambda: not self.get('busy') and self.at(0, .2),
                           'program completes', 10)

    def test_feed_hold_resume(self):
        self.prepare()
        self.enable_axes()
        self.start_program()
        self.wait_endpoint(lambda: self.at(.2, 0), 'first linear endpoint', 10)
        # Request hold at the first dwell, before the circular move.
        self.put('halt', 1)
        try:
            self.assert_stable(lambda: self.at(.2, 0) and self.plugin_enabled() == 1,
                               'feed hold must prevent advance into arc', duration=1.2)
        finally:
            # Resume even after an assertion failure so the parser can drain.
            self.put('halt', 0)
            self.put('resume', 1)
            self.wait_endpoint(lambda: not self.get('busy'),
                               'program drains after resume', 15)
            self.put('resume', 0)
        self.assertTrue(self.at(0, .2), 'resume must reach the final endpoint')
        self.assertEqual(self.get('result'), 0)
