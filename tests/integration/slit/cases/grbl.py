"""Experimental GRBL external setpoint regression, dedicated virtual axes."""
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
        self.rig.wait(lambda: not self.get('enabled'), 'GRBL axes disabled', 5)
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

    def test_linear_arc_endpoints(self):
        self.rig.guard()
        self.put('execute', 0)
        self.put('halt', 0)
        self.put('resume', 0)
        self.plugin_enabled()  # Fail before cleanup if the native PV is missing.
        self.addCleanup(self.cleanup)
        self.plugin_enable(1)
        self.wait_endpoint(lambda: not self.get('busy'), 'GRBL initialized', 15)
        self.put('enable', 1)
        self.rig.wait(lambda: self.get('enabled') == 1, 'GRBL axes enabled', 5)
        for axis in ('GRBL_X', 'GRBL_Y'):
            self.assertEqual(self.rig.get(axis, '-TrjSrcTyp-RB'), 1)
        self.put('execute', 1)
        self.rig.wait(lambda: self.get('busy') == 1, 'GRBL program starts', 5)
        self.wait_endpoint(lambda: self.at(.2, 0), 'linear endpoint', 10)
        self.wait_endpoint(lambda: self.at(.2, .2), 'arc endpoint', 10)
        self.wait_endpoint(lambda: not self.get('busy') and self.at(0, .2),
                      'program completes at final endpoint', 10)
        self.assertEqual(self.get('result'), 0)
