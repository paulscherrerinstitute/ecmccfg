"""Observe both sides of live motor/ECMC limit synchronization, allowing polls."""
from .base import SlitCase


class SoftLimitSyncTests(SlitCase):
    def original(self, axis):
        sync = int(self.rig.get(axis, '-CfgSyncSftLim'))
        self.assertGreater(self.rig.get(axis, '.MRES'), 0,
                           'these fixture tests require positive motor resolution')
        low, high = self.rig.get(axis, '.LLM'), self.rig.get(axis, '.HLM')
        # Require coherent original pairs before enabling sync so the test
        # does not silently overwrite a deliberately different motor limit.
        self.synchronized(axis, low, high)
        self.addCleanup(self.restore_sync, axis, sync)
        self.rig.put(axis, '-CfgSyncSftLim', 1)
        self.rig.wait(lambda: self.rig.get(axis, '-CfgSyncSftLim') == 1,
                      axis + ' soft-limit sync enabled for test', 5)
        flags = tuple(int(self.rig.get(axis, suffix)) for suffix in ('-SftLimBwdEna-RB', '-SftLimFwdEna-RB'))
        self.assertEqual(flags, (1, 1), 'dedicated physical-axis limits must initially be enabled')
        return low, high, flags

    def restore_sync(self, axis, enabled):
        self.rig.put(axis, '-CfgSyncSftLim', enabled)
        self.rig.wait(lambda: self.rig.get(axis, '-CfgSyncSftLim') == enabled,
                      axis + ' original soft-limit sync setting restored', 5)

    def synchronized(self, axis, low, high):
        def matches():
            self.assertEqual(self.rig.get(axis, '-ErrId'), 0)
            return all(abs(self.rig.get(axis, suffix) - value) < 1e-6 for suffix, value in (
                ('.LLM', low), ('.DLLM', low), ('-CfgDLLM-RB', low),
                ('.HLM', high), ('.DHLM', high), ('-CfgDHLM-RB', high)))
        self.rig.wait(matches, axis + ' motor/dial/ECMC soft-limit values synchronize', 5)

    def restore(self, axis, original):
        low, high, flags = original
        self.rig.put(axis, '-CfgDLLM', low)
        self.rig.put(axis, '-CfgDHLM', high)
        self.rig.put(axis, '-CfgDLLM-En', flags[0])
        self.rig.put(axis, '-CfgDHLM-En', flags[1])
        self.synchronized(axis, low, high)
        self.flags_match(axis, *flags)

    def flags_match(self, axis, low, high):
        self.rig.wait(lambda: all(self.rig.get(axis, suffix) == value for suffix, value in (
            ('-SftLimBwdEna-RB', low), ('-CfgDLLM-En-RB', low),
            ('-SftLimFwdEna-RB', high), ('-CfgDHLM-En-RB', high))),
            axis + ' native and motor-driver limit enable flags synchronize', 5)

    def test_motor_limit_changes_reach_ecmc(self):
        for axis in self.rig.profile['physical']:
            original = self.original(axis)
            try:
                self.rig.put(axis, '.LLM', -.45)
                self.rig.put(axis, '.HLM', .55)
                self.synchronized(axis, -.45, .55)
                self.flags_match(axis, 1, 1)
                # Limit synchronization is under test, not following-error
                # performance. Leave margin for the externally sampled plant
                # when Channel Access briefly stalls under a full-suite run.
                self.rig.native_move(axis, .2, velocity=.2)
                self.rig.native_move(axis, 0, velocity=.2)
            finally:
                self.restore(axis, original)

    def test_ecmc_config_limit_changes_reach_motor(self):
        # CfgDLLM/DHLM configure the ECMC monitor through the motor driver's
        # existing config interface; poll readbacks must update motor limits.
        for axis in self.rig.profile['physical']:
            original = self.original(axis)
            velocity = self.rig.get(axis, '.VELO')
            try:
                # This test verifies limit propagation, not maximum tracking
                # speed. A slower motor move tolerates occasional CA plant
                # stalls without weakening ECMC's following-error monitor.
                self.rig.put(axis, '.VELO', .2)
                self.rig.put(axis, '-CfgDLLM', -.35)
                self.rig.put(axis, '-CfgDHLM', .45)
                self.synchronized(axis, -.35, .45)
                self.flags_match(axis, 1, 1)
                self.rig.move(axis, -.2)
                self.rig.move(axis, 0)
            finally:
                self.rig.put(axis, '.VELO', velocity)
                self.restore(axis, original)

    def test_soft_limit_enable_flags_sync_both_interfaces(self):
        for axis in self.rig.profile['physical']:
            original = self.original(axis)
            try:
                for direction, native, config in ((0, '-SftLimBwdEna', '-CfgDLLM-En'),
                                                  (1, '-SftLimFwdEna', '-CfgDHLM-En')):
                    for source in (native, config):
                        for enabled in (0, 1):
                            self.rig.put(axis, source, enabled)
                            flags = [1, 1]
                            flags[direction] = enabled
                            self.flags_match(axis, *flags)
                            # Keep the other direction enabled; never test an
                            # unbounded move with both controller limits off.
                            self.synchronized(axis, original[0], original[1])
            finally:
                self.restore(axis, original)

    def slit_setpoints(self):
        # Central PLC uses traj.setpos, not encoder position or motor VAL.
        return tuple(self.rig.get(a, '-PosSet') for a in ('CENTERY', 'GAPY'))

    def dynamic_limits_match(self, center, gap, lo, hi, flags=(1, 1)):
        # A valid center must satisfy both blade intervals at fixed gap.
        # A valid gap must satisfy both blade intervals at fixed center.
        expected = {
            'CENTERY': (max(lo[0]+gap/2, hi[0]-gap/2),
                        min(lo[1]+gap/2, hi[1]-gap/2)),
            'GAPY': (max(2*(center-lo[1]), 2*(hi[0]-center)),
                     min(2*(center-lo[0]), 2*(hi[1]-center))),
        }
        def matches():
            for axis in ('TR_LO', 'TR_HI', 'CENTERY', 'GAPY'):
                self.rig.check_native_error(axis)
            for axis, pair in expected.items():
                for field, value in zip(('-CfgDLLM-RB', '-CfgDHLM-RB',
                                         '-SftLimBwdEna-RB', '-SftLimFwdEna-RB'),
                                        (*pair, *flags)):
                    if abs(self.rig.get(axis, field)-value) > .002:
                        return False
            return True
        self.rig.wait(matches, 'central slit PLC publishes virtual limits '+str(expected)
                      +' with enables '+str(flags), 5)
        self.rig.assert_stays(matches, 'virtual limits remain coherent', .3)

    def test_dynamic_slit_limits_follow_asymmetric_ranges_and_motion(self):
        rig = self.rig
        originals = {}
        try:
            for axis in ('TR_LO', 'TR_HI'):
                originals[axis] = self.original(axis)
            lo, hi = (-.65, .45), (-.35, .75)
            for axis, pair in (('TR_LO', lo), ('TR_HI', hi)):
                rig.put(axis, '-CfgDLLM', pair[0])
                rig.put(axis, '-CfgDHLM', pair[1])
                self.synchronized(axis, *pair)
            self.dynamic_limits_match(*self.slit_setpoints(), lo, hi)
            # Both independently requested virtual coordinates change the
            # permissible range of the other axis. Stay well within all limits.
            for axis, target, center, gap in (
                    ('CENTERY', .15, .15, 0),
                    ('GAPY', .3, .15, .3),
                    ('CENTERY', -.1, -.1, .3),
                    ('GAPY', -.2, -.1, -.2),
                    ('GAPY', 0, -.1, 0),
                    ('CENTERY', 0, 0, 0)):
                rig.move(axis, target)
                rig.wait(lambda: abs(rig.get('CENTERY', '-PosSet')-center) < .025
                         and abs(rig.get('GAPY', '-PosSet')-gap) < .025,
                         'virtual setpoints reach independent expected coordinates', 5)
                self.dynamic_limits_match(*self.slit_setpoints(), lo, hi)
                rig.kinematics()
        finally:
            errors = rig.stop_all()
            for axis, original in originals.items():
                self.restore(axis, original)
            self.assertFalse(errors, str(errors))

    def test_dynamic_slit_limit_enables_follow_both_blades(self):
        rig = self.rig
        originals = {}
        try:
            errors = rig.stop_all()
            self.assertFalse(errors, str(errors))
            for axis in ('TR_LO', 'TR_HI'):
                rig.wait_drive_disabled(axis)
                originals[axis] = self.original(axis)
            lo = originals['TR_LO'][:2]
            hi = originals['TR_HI'][:2]
            self.dynamic_limits_match(*self.slit_setpoints(), lo, hi)
            positions = {a: rig.get(a, '-PosAct') for a in
                         ('TR_LO', 'TR_HI', 'CENTERY', 'GAPY')}
            for direction, field in enumerate(('-CfgDLLM-En', '-CfgDHLM-En')):
                for axis in ('TR_LO', 'TR_HI'):
                    rig.put(axis, field, 0)
                    flags = [1, 1]
                    flags[direction] = 0
                    self.flags_match(axis, *flags)
                    self.dynamic_limits_match(*self.slit_setpoints(), lo, hi, flags)
                    rig.put(axis, field, 1)
                    self.flags_match(axis, 1, 1)
                    self.dynamic_limits_match(*self.slit_setpoints(), lo, hi)
                    for name, position in positions.items():
                        self.assertEqual(rig.get(name, '-EnaAct'), 0)
                        self.assertAlmostEqual(rig.get(name, '-PosAct'), position, delta=.015)
        finally:
            for axis, original in originals.items():
                self.restore(axis, original)

    def test_dynamic_slit_runtime_disable_freezes_limits_and_resumes(self):
        rig = self.rig
        cmd = rig.prefix+'SIM:SlitTest:DynamicLimitsDisable'
        rb = cmd+'-RB'
        self.assertEqual(rig.client.get(rb), 0, 'fixture must start with dynamic limits enabled')
        originals = {}

        def toggle(value):
            rig.client.put(cmd, value)
            rig.wait(lambda: rig.client.get(rb) == value,
                     'PLC runtime limit switch acknowledged', 5)

        try:
            for axis in ('TR_LO', 'TR_HI'):
                originals[axis] = self.original(axis)
            lo, hi = originals['TR_LO'][:2], originals['TR_HI'][:2]
            frozen = self.slit_setpoints()
            self.dynamic_limits_match(*frozen, lo, hi)
            toggle(1)
            narrowed = (-.65, .45)
            rig.put('TR_LO', '-CfgDLLM', narrowed[0])
            rig.put('TR_LO', '-CfgDHLM', narrowed[1])
            self.synchronized('TR_LO', *narrowed)
            # Freeze is not just a readback of the switch: the actual physical
            # limits change but both virtual limit pairs must retain old values.
            self.dynamic_limits_match(*frozen, lo, hi)
            rig.put('TR_LO', '-CfgDLLM-En', 0)
            self.flags_match('TR_LO', 0, 1)
            self.dynamic_limits_match(*frozen, lo, hi)
            rig.put('TR_LO', '-CfgDLLM-En', 1)
            self.flags_match('TR_LO', 1, 1)
            # Only bounded in-range moves, with all physical limits enabled.
            rig.move('CENTERY', .15)
            rig.kinematics()
            rig.move('GAPY', .2)
            rig.kinematics()
            self.assertAlmostEqual(rig.get('TR_LO', '-PosAct'), .05, delta=.025)
            self.assertAlmostEqual(rig.get('TR_HI', '-PosAct'), .25, delta=.025)
            self.dynamic_limits_match(*frozen, lo, hi)
            toggle(0)
            self.dynamic_limits_match(*self.slit_setpoints(), narrowed, hi)
            rig.move('GAPY', 0)
            rig.move('CENTERY', 0)
            self.dynamic_limits_match(*self.slit_setpoints(), narrowed, hi)
        finally:
            errors = rig.stop_all()
            try:
                toggle(0)
            finally:
                for axis, original in originals.items():
                    self.restore(axis, original)
            self.assertFalse(errors, str(errors))
