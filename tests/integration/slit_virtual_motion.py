"""Shared virtual-axis scenarios for the simulated and hardware slit IOCs."""

VIRTUAL_AXES = ('CENTERY', 'GAPY')
VIRTUAL_MOTION_NAMES = (
    'test_manual_enable_motor', 'test_manual_enable_native',
    'test_dual_virtual_motor', 'test_dual_virtual_native',
)


class VirtualMotionCases:
    def test_manual_enable_motor(self):
        self.exercise_individual_axes(native=False)

    def test_manual_enable_native(self):
        self.exercise_individual_axes(native=True)

    def test_dual_virtual_motor(self):
        with self.virtual_motion_session(VIRTUAL_AXES, False):
            self.virtual_round_trip(VIRTUAL_AXES, False)

    def test_dual_virtual_native(self):
        with self.virtual_motion_session(VIRTUAL_AXES, True):
            self.virtual_round_trip(VIRTUAL_AXES, True)

    def exercise_individual_axes(self, native):
        for axis in VIRTUAL_AXES:
            with self.subTest(axis=axis), self.virtual_motion_session((axis,), native):
                self.virtual_round_trip((axis,), native)

    def virtual_round_trip(self, axes, native):
        rig = self.rig
        origin = {axis: rig.get(axis, '-PosAct') for axis in VIRTUAL_AXES}
        outbound = dict(origin)
        step = self.virtual_step if len(axes) == 1 else self.dual_virtual_step
        for axis in axes:
            outbound[axis] += step
        self.run_virtual_targets(axes, origin, outbound, native)
        self.run_virtual_targets(axes[::-1], outbound, origin, native)

    def stage_virtual(self, axis, target, native):
        self.validate_virtual_target(axis, target)
        if native:
            self.assertEqual(self.rig.get(axis, '-AutoExecuteOnTargetPos-RB'), 0)
            for field, value in (('-ExeCmd', 0), ('-MtnCmd', 3), ('-MtnCmdData', 0),
                                 ('-TgtVelCmd', self.virtual_velocity), ('-TgtPosCmd', target)):
                self.virtual_native_put(axis, field, value)

    def run_virtual_targets(self, axes, initial, targets, native):
        rig = self.rig
        physical = ('TR_LO', 'TR_HI')
        # The two commands can be accepted in different RT cycles. Check all
        # center/gap corners so either arrival order stays in bounds.
        for center in (initial['CENTERY'], targets['CENTERY']):
            for gap in (initial['GAPY'], targets['GAPY']):
                self.validate_virtual_blades(center, gap)
        for axis in axes:
            self.stage_virtual(axis, targets[axis], native)

        # Enable prepares both blades. Their trajectory source switches to
        # external only after a virtual motion request makes a master busy.
        for axis in axes:
            self.virtual_native_put(axis, '-EnaCmd', 1)
        rig.wait(lambda: all(rig.get(axis, '-EnaAct') == 1 for axis in (*axes, *physical)),
                 'manually enabled virtual axes and both blades are ready')
        for axis, position in initial.items():
            self.assertEqual(rig.get(axis, '-Busy'), 0)
            self.assertAlmostEqual(rig.get(axis, '-PosAct'), position,
                                   delta=self.virtual_tolerance)

        completions = []
        for axis in axes:
            if native:
                self.virtual_native_put(axis, '-ExeCmd', 1, expected=targets[axis])
            else:
                completions.append(self.send_virtual_motor_target(axis, targets[axis]))
        rig.wait(lambda: all(rig.get(axis, '-Busy') == 1 for axis in axes)
                 and all(rig.get(axis, '-TrjSrcTyp-RB') == 1 for axis in physical),
                 'commanded virtual axes are busy while both blades use external trajectories')

        center, gap = (targets[axis] for axis in VIRTUAL_AXES)
        expected = {**targets, 'TR_LO': center-gap/2, 'TR_HI': center+gap/2}
        def arrived():
            for axis, target in expected.items():
                self.assertEqual(rig.get(axis, '-ErrId'), 0, axis)
                self.assertEqual(rig.get(axis, '.LVIO'), 0, axis)
                self.assertEqual(rig.get(axis, '.SEVR'), 0, axis)
                if (rig.get(axis, '-Busy') or rig.get(axis, '.DMOV') != 1
                        or rig.get(axis, '.MOVN') != 0
                        or abs(rig.get(axis, '-PosAct')-target) > self.virtual_tolerance):
                    return False
            return all(complete.is_set() for complete in completions) and all(
                abs(rig.get(axis, '.RBV')-self.virtual_motor_position(axis, targets[axis]))
                <= self.virtual_tolerance for axis in axes)
        rig.wait(arrived, 'virtual targets and inverse-kinematic blade endpoints reached')
        rig.kinematics()
        rig.trace.append({'action': 'virtual motion after manual enable', 'native': native,
                          'axes': list(axes), 'targets': expected, 'snapshot': rig.snapshot()})
