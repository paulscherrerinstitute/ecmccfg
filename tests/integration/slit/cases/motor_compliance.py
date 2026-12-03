"""Motor-record-specific commands and status, against the guarded SIM fixture."""
from .base import SlitCase
from slit_recovery import motor_idle, stationary_dwell

# EPICS motor/asyn status layout; do not compare the entire word, as some
# capabilities are configuration-dependent and Direction is sampled motion.
MSTA = dict(direction=0, done=1, high_limit=2, home=3, slip=4,
            power=5, following_error=6, encoder=8, problem=9,
            moving=10, gain_support=11, comm_error=12, low_limit=13,
            homed=14)


def status_matches(word, **expected):
    return all(bool(int(word) & (1 << MSTA[name])) == bool(value)
               for name, value in expected.items())


class MotorComplianceTests(SlitCase):
    axis = 'TR_HI'

    def get(self, field):
        return self.rig.get(self.axis, field)

    def put(self, field, value):
        return self.rig.put(self.axis, field, value)

    def ordinary(self, field, value):
        # Never queue a second put-notify behind an active VAL request.
        self.rig.client.put(self.rig.name(self.axis, field), value,
                            wait=False, notify=False)

    def status(self, **expected):
        return status_matches(self.get('.MSTA'), **expected)

    def wait_status(self, **expected):
        self.rig.wait(lambda: self.status(**expected),
                      'MSTA bits '+str(expected), 5)

    def healthy(self):
        for a in self.rig.names:
            self.rig.check_native_error(a)
        return True

    def terminal(self):
        return (self.healthy() and motor_idle(self.rig, self.rig.names)
                and self.get('.SEVR') == 0 and self.get('.LVIO') == 0)

    def enable(self):
        self.put('-EnaCmd', 1)
        self.rig.wait(lambda: self.get('-EnaAct') == 1, 'motor enabled', 8)

    def save_fields(self, *fields):
        values = {field: self.get(field) for field in fields}
        def restore():
            errors = self.rig.stop_all()
            for field, value in values.items():
                self.put(field, value)
            self.assertFalse(errors, str(errors))
        self.addCleanup(restore)
        return values

    def field_move(self, field, value, expected):
        self.enable()
        complete = self.rig.client.put(self.rig.name(self.axis, field),
                                       value, wait=False)
        self.rig.wait(lambda: self.terminal() and complete.is_set()
                      and abs(self.get('-PosAct')-expected) < .015,
                      field+' reaches independent dial target', 15)
        self.assertAlmostEqual(self.get('.DRBV'), expected, delta=.015)
        self.rig.kinematics()

    def test_motor_compliance_relative_dial_raw(self):
        self.rig.move(self.axis, -.15)
        for value, target in ((.12, -.03), (.12, .09), (-.24, -.15)):
            # RLV is relative to the previous user target; same RLV twice
            # must not be silently discarded by value-change processing.
            self.field_move('.RLV', value, target)
        self.field_move('.DVAL', .25, .25)
        resolution = self.get('.MRES')
        self.assertGreater(resolution, 0)
        raw = round(-.2/resolution)
        self.field_move('.RVAL', raw, raw*resolution)
        self.assertAlmostEqual(self.get('.RRBV')*resolution,
                               self.get('.DRBV'), delta=max(.002, resolution))
        self.rig.move(self.axis, 0)

    def test_motor_compliance_retarget_val_and_dval(self):
        self.save_fields('.VELO')
        self.put('.VELO', .1)
        for field, target in (('.VAL', .25), ('.DVAL', -.2)):
            self.rig.move(self.axis, 0)
            complete = self.rig.start_move(self.axis, .6)
            self.rig.wait(lambda: self.get('-Busy') == 1
                          and self.get('-PosAct') > .035,
                          'active original target before retarget', 8)
            self.assertFalse(complete.is_set())
            self.ordinary(field, target)
            self.rig.wait(lambda: abs(self.get('.DVAL')-target) < .002,
                          'record acknowledges changed target', 5)
            self.rig.wait(lambda: complete.is_set() and self.terminal()
                          and abs(self.get('-PosAct')-target) < .015,
                          'retarget completes original notify and new endpoint', 15)
            stationary_dwell(self.rig, {a: self.rig.get(a, '-PosAct')
                             for a in self.rig.profile['physical']}, seconds=.5)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_same_target_and_deadband(self):
        self.save_fields('.SPDB', '.RDBD')
        self.put('.SPDB', .02)
        self.put('.RDBD', .01)
        self.rig.move(self.axis, .2)
        held = self.rig.plant.physical_position(self.axis)
        for target in (.2, .205, .205):
            complete = self.rig.put(self.axis, '.VAL', target)
            self.rig.wait(lambda: complete.is_set() and self.terminal(),
                          'same/deadband target completes', 5)
            self.rig.assert_stays(lambda: self.terminal()
                                  and abs(self.rig.plant.physical_position(self.axis)-held) < .003,
                                  'same/deadband command produces no travel', .3)
        self.rig.move(self.axis, .3)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_set_user_offset_without_motion(self):
        self.save_fields('.FOFF', '.OFF', '.SET')
        self.rig.move(self.axis, .15)
        self.put('.FOFF', 0)  # variable offset: SET/VAL adjusts user coordinates
        before = self.rig.plant.physical_position(self.axis)
        dial = self.get('.DRBV')
        try:
            self.put('.SET', 1)
            self.rig.client.put(self.rig.name(self.axis, '.VAL'), .35)
            self.rig.wait(lambda: abs(self.get('.RBV')-.35) < .015
                          and abs(self.get('.DRBV')-dial) < .015,
                          'SET changes user reference but preserves dial reference', 5)
            self.assertAlmostEqual(self.get('.OFF'), .35-dial, delta=.015)
            self.rig.assert_stays(lambda: self.get('-Busy') == 0
                                  and abs(self.rig.plant.physical_position(self.axis)-before) < .003,
                                  'SET reference does not command motion', .5)
        finally:
            self.put('.SET', 0)
            self.put('.OFF', 0)
        self.rig.wait(lambda: abs(self.get('.RBV')-self.get('.DRBV')) < .015,
                      'original coordinate system restored', 5)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_msta_motion_direction_and_power(self):
        self.put('-EnaCmd', 0)
        self.rig.wait_drive_disabled(self.axis)
        self.wait_status(done=True, moving=False, power=False, problem=False,
                         encoder=True, comm_error=False)
        self.enable()
        self.wait_status(power=True, done=True, moving=False, problem=False)
        self.put('.VELO', .1)
        for target, positive in ((.3, True), (-.3, False)):
            complete = self.rig.start_move(self.axis, target)
            self.rig.wait(lambda: self.healthy() and self.get('-Busy') == 1
                          and (1 if positive else -1)*self.get('-VelAct') > .025
                          and self.status(direction=positive, moving=True, done=False,
                                          power=True, problem=False, comm_error=False),
                          'MSTA follows active signed trajectory', 8)
            self.assertFalse(complete.is_set())
            self.rig.wait(lambda: complete.is_set() and self.terminal()
                          and abs(self.get('-PosAct')-target) < .015,
                          'motor completes signed trajectory', 15)
            self.wait_status(done=True, moving=False, problem=False, power=True)
        self.put('-EnaCmd', 0)
        self.rig.wait_drive_disabled(self.axis)
        self.wait_status(done=True, moving=False, power=False, problem=False)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_msta_limit_bits(self):
        self.wait_status(high_limit=False, low_limit=False)
        for forward in (True, False):
            field = 'forward_ok' if forward else 'backward_ok'
            try:
                self.rig.plant.inject(self.axis, **{field: False})
                self.wait_status(high_limit=forward, low_limit=not forward,
                                 done=True, moving=False)
                self.assertEqual(self.get('-LimFwd' if forward else '-LimBwd'), 0)
                self.assertEqual(self.get('-LimBwd' if forward else '-LimFwd'), 1)
            finally:
                self.rig.plant.inject(self.axis, **{field: True})
                self.wait_status(high_limit=False, low_limit=False)
        self.healthy()

    def test_motor_compliance_msta_fault_and_recovery(self):
        self.put('.VELO', .1)
        complete = self.rig.start_move(self.axis, .5)
        self.rig.wait(lambda: self.get('-PosAct') > .04
                      and self.status(moving=True, done=False),
                      'moving before injected drive fault', 8)
        self.rig.plant.inject(self.axis, drive_fault=True)
        self.rig.fault_stopped(self.axis, 0x1460e)
        self.rig.wait(lambda: complete.is_set() and self.get('.DMOV') == 1
                      and self.get('.MOVN') == 0 and self.get('.PACT') == 0
                      and self.get('.MIP') == 0 and self.get('.SEVR') > 0
                      and self.status(problem=True, power=False, moving=False, done=True),
                      'MSTA and motor processing report terminated fault', 8)
        held = self.rig.plant.physical_position(self.axis)
        self.rig.plant.clear_faults()
        self.rig.wait(lambda: not self.rig.drive_status(self.axis) & 8,
                      'drive alarm input clears before reset', 5)
        self.rig.reset()
        self.wait_status(problem=False, moving=False, done=True, comm_error=False)
        self.rig.assert_stays(lambda: self.terminal()
                              and abs(self.rig.plant.physical_position(self.axis)-held) < .003,
                              'fault reset does not replay command', .5)
        self.rig.move(self.axis, -.1)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_msta_home_and_homed(self):
        # Home switch is the native input; Homed is the latched reference.
        # Verify both against separate native readbacks at standstill.
        for a in self.rig.names:
            self.rig.wait(lambda: status_matches(self.rig.get(a, '.MSTA'),
                          home=bool(self.rig.get(a, '-HomeSwitch')),
                          homed=bool(self.rig.get(a, '-Homed')),
                          encoder=True, done=True, moving=False, comm_error=False),
                          a+' MSTA home/homed state agrees with native status', 5)
