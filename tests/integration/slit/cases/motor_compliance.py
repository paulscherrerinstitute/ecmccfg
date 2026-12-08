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


def retry_verdict(count, miss, error, limit, deadband, exhausted):
    """Terminal motor-record verdict, independent of ECMC's wider tolerance."""
    if exhausted:
        return count == limit + 1 and miss == 1 and abs(error) > deadband
    return 0 < count <= limit and miss == 0 and abs(error) <= deadband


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
        self.put('.RDBD', .01)
        self.put('.SPDB', .01)
        self.rig.move(self.axis, .2)
        # RDBD governs accepted final error, not suppression of every small
        # target change. A repeated target may correct a residual error.
        for target in (.2, .205, .205):
            before = self.rig.plant.physical_position(self.axis)
            complete = self.rig.put(self.axis, '.VAL', target)
            self.rig.wait(lambda: complete.is_set() and self.terminal(),
                          'same/deadband target completes', 5)
            held = self.rig.plant.physical_position(self.axis)
            self.assertAlmostEqual(self.get('.RBV'), target, delta=.01)
            self.assertLessEqual(abs(held-before), .025)
            self.rig.assert_stays(lambda: self.terminal()
                                  and abs(self.rig.plant.physical_position(self.axis)-held) < .003,
                                  'same/deadband command settles without replay', .3)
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

    def test_motor_compliance_speed_and_acceleration_next_command(self):
        # ECMC move() consumes speed and acceleration on each command.
        # Changing VELO/ACCL alone need not retime a running trajectory.
        self.save_fields('.VELO', '.ACCL', '.VBAS')
        self.put('.VBAS', 0)
        for target, speed, ramp in ((.45, .12, .5), (-.45, .24, .8)):
            self.put('.VELO', speed)
            self.put('.ACCL', ramp)
            complete = self.rig.start_move(self.axis, target)
            sign = 1 if target > 0 else -1
            self.rig.wait(lambda: self.healthy() and self.get('-Busy') == 1
                          and abs(self.get('-TgtVelCmd')-speed) < .002
                          and abs(self.get('-VelAct')-sign*speed) < .035,
                          'new motor velocity reaches native trajectory', 8)
            self.assertFalse(complete.is_set())
            self.rig.wait(lambda: complete.is_set() and self.terminal()
                          and abs(self.get('-PosAct')-target) < .015,
                          'new speed move completes', 15)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_live_settings_do_not_replay(self):
        self.save_fields('.VELO', '.ACCL')
        self.put('.VELO', .1)
        complete = self.rig.start_move(self.axis, .55)
        self.rig.wait(lambda: self.get('-Busy') == 1 and self.get('-PosAct') > .04,
                      'active move before setting changes', 8)
        self.ordinary('.VELO', .18)
        self.ordinary('.ACCL', .6)
        self.rig.wait(lambda: abs(self.get('.VELO')-.18) < .002
                      and abs(self.get('.ACCL')-.6) < .002,
                      'record accepts live settings', 5)
        self.rig.wait(lambda: complete.is_set() and self.terminal()
                      and abs(self.get('-PosAct')-.55) < .015,
                      'settings do not lose active target or callback', 15)
        stationary_dwell(self.rig, {a: self.rig.get(a, '-PosAct')
                         for a in self.rig.profile['physical']}, seconds=.4)
        complete = self.rig.start_move(self.axis, -.2)
        self.rig.wait(lambda: self.get('-Busy') == 1
                      and abs(self.get('-TgtVelCmd')-.18) < .002,
                      'next move consumes new velocity', 5)
        self.rig.wait(lambda: complete.is_set() and self.terminal()
                      and abs(self.get('-PosAct')+.2) < .015,
                      'fresh move completes with changed settings', 15)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_jog_speed_and_direction_change(self):
        self.save_fields('.JVEL', '.JAR')
        self.enable()
        other = self.rig.get('TR_LO', '-PosAct')
        try:
            for field, sign, speed, acceleration in (
                    ('.JOGF', 1, .1, .5), ('.JOGR', -1, .2, 1.)):
                self.put('.JVEL', speed)
                self.put('.JAR', acceleration)
                before = self.get('-PosAct')
                self.put(field, 1)
                def moving():
                    self.healthy()
                    self.assertLess(abs(self.get('-PosAct')), .6)
                    self.assertAlmostEqual(self.rig.get('TR_LO', '-PosAct'), other, delta=.015)
                    return (self.get('-Busy') == 1 and self.get('.DMOV') == 0
                            and abs(sign*self.get('-VelAct')-speed) < .035
                            and sign*(self.get('-PosAct')-before) > .035
                            and self.status(direction=sign>0, moving=True, done=False))
                self.rig.wait(moving, 'jog speed and MSTA direction follow request', 5)
                self.put(field, 0)
                self.rig.wait(lambda: self.terminal() and self.get(field) == 0,
                              'jog release completes before reversal', 5)
                self.wait_status(done=True, moving=False, problem=False)
        finally:
            self.put('.JOGF', 0)
            self.put('.JOGR', 0)
            self.put('.STOP', 1)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_spmg_pause_then_stop_no_replay(self):
        saved = self.get('.SPMG')
        self.addCleanup(self.put, '.SPMG', saved)
        self.put('.SPMG', 3)
        self.put('.VELO', .1)
        complete = self.rig.start_move(self.axis, .6)
        self.rig.wait(lambda: self.get('-PosAct') > .04 and self.get('-Busy') == 1,
                      'active move before SPMG Pause', 8)
        self.put('.SPMG', 1)
        self.rig.wait_native_stopped(self.axis)
        stopped = self.rig.plant.physical_position(self.axis)
        self.assertLess(stopped, .5)
        self.put('.SPMG', 0)
        self.rig.wait(lambda: self.get('.SPMG') == 0 and complete.is_set() and self.terminal(),
                      'Stop acknowledges and completes paused operation', 8)
        # Do not SYNC or overwrite VAL before checking Go: that would hide
        # a replay of the original paused target. Record retained coordinates
        # separately; standard motor documentation expects Stop to sync them.
        self.rig.trace.append({'action': 'SPMG Stop after Pause',
                               'VAL': self.get('.VAL'), 'RBV': self.get('.RBV')})
        self.put('.SPMG', 3)
        self.rig.assert_stays(lambda: self.terminal()
                              and abs(self.rig.plant.physical_position(self.axis)-stopped) < .003,
                              'Go cannot replay stopped paused target', .5)
        self.wait_status(done=True, moving=False, problem=False)
        self.assertAlmostEqual(self.get('.VAL'), self.get('.RBV'), delta=.015,
                               msg='SPMG Stop must discard the paused destination')
        self.rig.move(self.axis, -.1)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_backlash_approach_both_signs(self):
        # Motor-record backlash is distinct from the simulated plant backlash.
        # Record a dial trajectory, including the approach leg and its reversal.
        self.save_fields('.BDST', '.BVEL', '.BACC', '.VELO', '.ACCL')
        self.put('.VELO', .2)
        self.put('.ACCL', .4)
        self.put('.BVEL', .08)
        self.put('.BACC', .4)
        for sign in (1, -1):
            self.put('.BDST', 0)
            self.rig.move(self.axis, sign*.3)
            self.put('.BDST', sign*.08)
            target = -sign*.2
            complete = self.rig.start_move(self.axis, target)
            # Wrong-direction approach must first pass the final target by
            # BDST, then return at BVEL. Allow CA and encoder quantization.
            def overshot():
                self.healthy()
                pos = self.get('-PosAct')
                self.assertLess(abs(pos), .65)
                return sign*(target-pos) > .045
            self.rig.wait(overshot, 'motor backlash overshoot observed', 12)
            self.assertFalse(complete.is_set(), 'backlash return leg still pending')
            self.rig.wait(lambda: self.healthy() and self.get('-Busy') == 1
                          and sign*self.get('-VelAct') > .025,
                          'backlash return leg has configured approach direction', 5)
            self.rig.wait(lambda: complete.is_set() and self.terminal()
                          and abs(self.get('-PosAct')-target) < .015,
                          'backlash corrected motor command completes', 12)
            stationary_dwell(self.rig, {a: self.rig.get(a, '-PosAct')
                             for a in self.rig.profile['physical']}, seconds=.3)
        self.put('.BDST', 0)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_retry_settings_clean_move(self):
        # Clean motion must not consume retries or leave a stale retry count.
        # Forcing record-only retry requires separating the motor's readback
        # error from ECMC's own AtTarget and following-error monitors.
        self.save_fields('.RTRY', '.RDBD', '.RMOD')
        for retries in (0, 2):
            self.put('.RTRY', retries)
            self.put('.RDBD', .02)
            for mode in (0, 1):
                self.put('.RMOD', mode)
                self.rig.move(self.axis, .2)
                self.assertEqual(self.get('.RCNT'), 0)
                self.rig.move(self.axis, -.2)
                self.assertEqual(self.get('.RCNT'), 0)
                self.assertEqual(self.get('.MISS'), 0)
        self.rig.move(self.axis, 0)

    def test_motor_compliance_raw_scaling_signed_coordinates(self):
        # The production MRES is derived from the configured encoder scale.
        # Verify raw conversion without modifying the live axis resolution.
        resolution = self.get('.MRES')
        self.assertGreater(resolution, 0)
        for dial in (.23, -.31, .17, 0):
            raw = round(dial/resolution)
            self.field_move('.RVAL', raw, raw*resolution)
            self.assertAlmostEqual(self.get('.DVAL'), raw*resolution,
                                   delta=max(resolution, .001))
            self.assertAlmostEqual(self.get('.RRBV')*resolution,
                                   self.get('.DRBV'), delta=max(resolution, .002))
            self.assertAlmostEqual(self.get('.DRBV'), self.get('-PosAct'), delta=.015)

    def test_motor_compliance_runtime_resolution(self):
        # ECMC driver uses EGU, while the record's raw fields use MRES.
        # Only change record scaling, never the physical encoder config.
        original = self.save_fields('.MRES')['.MRES']
        self.assertGreater(original, 0)
        self.rig.move(self.axis, 0)
        for resolution in (original*2, original):
            self.put('-EnaCmd', 0)
            self.rig.wait_drive_disabled(self.axis)
            held = self.rig.plant.physical_position(self.axis)
            self.put('.MRES', resolution)
            self.rig.wait(lambda: abs(self.get('.MRES')-resolution)<1e-9,
                          'motor resolution changed', 5)
            self.rig.assert_stays(lambda: self.terminal()
                                  and abs(self.rig.plant.physical_position(self.axis)-held)<.003,
                                  'resolution change alone must not move axis', .3)
            for dial in (.2, -.2, 0):
                raw = round(dial/resolution)
                self.field_move('.RVAL', raw, raw*resolution)
                self.assertAlmostEqual(self.get('.RRBV')*resolution,
                                       self.get('.DRBV'), delta=max(resolution,.002))

    def test_motor_compliance_ca_client_reconnect_during_motion(self):
        # A separate observer disconnects; the independent plant and command
        # client stay alive. This is not an IOC or network outage test.
        from ..observer import IsolatedObserver
        observer = IsolatedObserver()
        self.addCleanup(observer.close)
        name = self.rig.name(self.axis, '.MSTA')
        self.assertTrue(status_matches(observer.get(name), done=True, moving=False))
        self.put('.VELO', .08)
        complete = self.rig.start_move(self.axis, .5)
        self.rig.wait(lambda: self.get('-PosAct') > .04
                      and self.status(moving=True, done=False),
                      'motion before observer disconnect', 8)
        observer.close()
        observer = IsolatedObserver()
        self.addCleanup(observer.close)
        self.rig.wait(lambda: self.healthy() and self.get('-PosAct') > .12,
                      'motion progresses without observer', 5)
        self.rig.wait(lambda: status_matches(observer.get(name), moving=True, done=False)
                      and observer.get(self.rig.name(self.axis,'.DMOV')) == 0,
                      'reconnected observer sees active motor state', 5)
        self.rig.wait(lambda: self.terminal() and complete.is_set()
                      and abs(self.get('-PosAct')-.5)<.015,
                      'original motion completes after reconnect', 15)
        self.rig.wait(lambda: status_matches(observer.get(name), done=True, moving=False,
                                              problem=False, comm_error=False)
                      and observer.get(self.rig.name(self.axis,'.DMOV')) == 1,
                      'observer sees terminal motor state', 5)
        self.rig.move(self.axis, 0)

    def forced_retry(self, exhausted):
        """Isolate motor-record retries from native settling and ownership."""
        from .settings import number
        rig = self.rig
        axis = self.axis
        saved_fields = self.save_fields('.RTRY', '.RMOD', '.RDBD', '.SPDB',
                                        '.DLY', '.VELO', '.ACCL', '.BDST')
        self.rig.move(axis, 0)
        self.assertEqual(rig.stop_all(), [])
        rig.wait_drive_disabled(axis)
        transport = rig.open_text_commands()
        self.addCleanup(rig.close_text_commands, transport)
        axis_id = rig.profile['axes'][axis]
        saved = {}
        sm = rig.client.get(rig.prefix+'SM00-EnaCmd')

        def config(key, value):
            if key not in saved:
                saved[key] = rig.text_command(f'GetAxis{key}({axis_id})', query=True)
            rig.text_command(f'Cfg.SetAxis{key}({axis_id},{number(value)})')
            self.assertAlmostEqual(rig.text_command(f'GetAxis{key}({axis_id})', query=True),
                                   value, delta=max(1e-7, abs(value)*1e-6))

        def restore():
            errors = rig.stop_all()
            rig.wait_drive_disabled(axis)
            for key, value in reversed(tuple(saved.items())):
                rig.text_command(f'Cfg.SetAxis{key}({axis_id},{number(value)})')
            rig.client.put(rig.prefix+'SM00-EnaCmd', sm)
            self.assertFalse(errors, str(errors))

        self.addCleanup(restore)
        rig.client.put(rig.prefix+'SM00-EnaCmd', 0)
        rig.wait(lambda: rig.client.get(rig.prefix+'SM00-EnaCmd') == 0
                 and rig.get(axis, '-TrjSrcTyp-RB') == 0,
                 'independent physical trajectory for retry test', 5)
        # Intentionally leave a residual positioning error using feedforward
        # only. Keep the native AtTarget window larger than the motor record
        # deadband so native completion can trigger the record's retry logic.
        for key, value in (('AutoDisableAfterTime', 60), ('MonAtTargetTol', .15),
                           ('MonPosLagTol', .3), ('CntrlKp', 0), ('CntrlKi', 0),
                           ('CntrlKd', 0), ('CntrlKff', .7)):
            config(key, value)
        limit = 1 if exhausted else 5
        deadband = .015
        for field, value in (('.RTRY', limit), ('.RMOD', 0), ('.RDBD', deadband),
                             ('.SPDB', .002), ('.DLY', .3), ('.BDST', 0),
                             ('.VELO', .1), ('.ACCL', .4)):
            self.put(field, value)
        self.assertAlmostEqual(self.get('.RDBD'), deadband, delta=1e-6)
        self.assertEqual(self.get('.RTRY'), limit)
        self.assertEqual(self.get('.RMOD'), 0)
        self.assertEqual(self.get('.RCNT'), 0)
        target = .3
        other = rig.plant.physical_position('TR_LO')

        def safe():
            self.healthy()
            self.assertLess(abs(rig.plant.physical_position(axis)), .6)
            self.assertAlmostEqual(rig.plant.physical_position('TR_LO'), other, delta=.003)
            self.assertAlmostEqual(self.get('.RDBD'), deadband, delta=1e-6,
                                   msg='native tolerance must not overwrite motor retry deadband')
            return True

        complete = rig.start_move(axis, target)
        rig.wait(lambda: safe() and self.get('-Busy') == 1
                 and self.get('-PosAct') > .04, 'original motor move active', 8)
        rig.wait(lambda: safe() and self.get('.RCNT') >= 1,
                 'motor record actually requests a retry', 15)
        self.assertFalse(complete.is_set(), 'put-notify must remain pending during retry')
        first_count = int(self.get('.RCNT'))
        self.assertGreaterEqual(first_count, 1)
        if not exhausted:
            # Restore full feedforward and enable position correction on the
            # selected feedback (internal counter or absolute encoder).
            # Recovery may use a subsequent retry if the first is underway.
            config('CntrlKff', 1)
            config('CntrlKp', 2)
        def terminal():
            return (safe() and complete.is_set() and motor_idle(rig, rig.names)
                    and self.status(done=True, moving=False, problem=False)
                    and self.get('-AtTarget') == 1 and self.get('.LVIO') == 0)
        rig.wait(terminal, 'retry sequence terminates with native AtTarget and motor completion', 30)
        count, miss = int(self.get('.RCNT')), int(self.get('.MISS'))
        error = target-self.get('.RBV')
        self.assertTrue(retry_verdict(count, miss, error, limit, deadband, exhausted),
                        f'retry terminal: RCNT={count}, MISS={miss}, error={error:g}, limit={limit}')
        self.assertAlmostEqual(self.get('.VAL'), target, delta=.002)
        if not exhausted:
            self.assertEqual(self.get('.SEVR'), 0)
        held = rig.plant.physical_position(axis)
        rig.assert_stays(lambda: terminal() and self.get('.RCNT') == count
                         and self.get('.MISS') == miss
                         and abs(rig.plant.physical_position(axis)-held) < .003,
                         'retry terminal state remains stable; no extra retry or replay', .6)
        rig.trace.append({'action': 'forced motor retry verdict', 'exhausted': exhausted,
                          'count': count, 'miss': miss, 'error': error,
                          'snapshot': rig.snapshot()})
        # Restore controller behaviour before issuing fresh motion. Do not
        # reset or synchronize until the terminal verdict has been checked.
        self.put('-EnaCmd', 0)
        rig.wait_drive_disabled(axis)
        for key, value in reversed(tuple(saved.items())):
            rig.text_command(f'Cfg.SetAxis{key}({axis_id},{number(value)})')
        self.put('.RTRY', 0)
        self.put('.RDBD', max(saved_fields['.RDBD'], .015))
        self.put('.DLY', 0)
        rig.move(axis, -.15)
        self.assertEqual(self.get('.RCNT'), 0)
        self.assertEqual(self.get('.MISS'), 0)
        rig.move(axis, 0)

    def test_motor_compliance_retry_forced_recovery(self):
        self.forced_retry(False)

    def test_motor_compliance_retry_exhaustion(self):
        self.forced_retry(True)
