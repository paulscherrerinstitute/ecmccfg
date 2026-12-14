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

    def filtered_velocity(self):
        """Smooth asynchronous SIM feedback only for velocity tests."""
        r = self.rig
        transport = r.open_text_commands()
        self.addCleanup(r.close_text_commands, transport)
        saved = {}

        def restore():
            # Stop before changing the active encoder's velocity estimator.
            try:
                self.command(1, 0)
                self.assertEqual(r.stop_all(), [])
                r.wait(lambda: self.enabled(set()), 'disabled before filter restore', 8)
            finally:
                for number, (size, enable) in saved.items():
                    r.text_command(f'Cfg.SetAxisEncVelFilterSize({number},{size})')
                    r.text_command(f'Cfg.SetAxisEncVelFilterEnable({number},{enable})')
                    self.assertEqual(r.text_command(f'GetAxisEncVelFilterSize({number})', query=True), size)
                    self.assertEqual(r.text_command(f'GetAxisEncVelFilterEnable({number})', query=True), enable)

        self.addCleanup(restore)
        # prepare() has already selected the encoder for this loop.
        for axis in AXES:
            number = r.profile['axes'][axis]
            saved[number] = (
                int(r.text_command(f'GetAxisEncVelFilterSize({number})', query=True)),
                int(r.text_command(f'GetAxisEncVelFilterEnable({number})', query=True)))
            r.text_command(f'Cfg.SetAxisEncVelFilterSize({number},200)')
            r.text_command(f'Cfg.SetAxisEncVelFilterEnable({number},1)')
            self.assertEqual(r.text_command(f'GetAxisEncVelFilterSize({number})', query=True), 200)
            self.assertEqual(r.text_command(f'GetAxisEncVelFilterEnable({number})', query=True), 1)
        r.assert_stays(lambda: self.enabled(set())
                       and all(abs(r.get(a, '-VelAct')) < .005 for a in AXES),
                       'stationary filter warm-up', .4)

    def test_velocity_limit_and_release(self):
        self.filtered_velocity()
        r = self.rig
        axis = 'TR_LO'
        self.command(2, 0)
        # Exercise normal motion with margin for asynchronous SIM feedback.
        origin = r.get(axis, '-PosAct')
        target = origin + (.8 if origin <= 0 else -.8)
        r.put(axis, '.VELO', .3)
        r.start_move(axis, target)
        r.wait(lambda: abs(r.get(axis, '-VelAct')) > .20,
               'limited motion reaches useful speed', 8)
        r.assert_stays(lambda: r.get(axis, '-EnaAct') == 1
                       and r.get(axis, '-ErrId') == 0
                       and abs(r.get(axis, '-VelAct')) <= .5,
                       'limited motion remains enabled below monitor threshold', .3)
        r.wait(lambda: not r.get(axis, '-Busy')
               and abs(r.get(axis, '-PosAct') - target) < .015,
               'limited move reaches target', 12)
        self.command(2, 1)
        r.put(axis, '.VELO', .8)
        r.start_move(axis, origin)
        r.wait(lambda: abs(r.get(axis, '-VelAct')) > .55,
               'fresh move exceeds former limit after release', 8)
        r.wait(lambda: not r.get(axis, '-Busy')
               and abs(r.get(axis, '-PosAct') - origin) < .015,
               'unrestricted return completes', 12)

    def test_trajectory_clamp(self):
        """Check RT setpoint slope independently of SIM encoder overspeed."""
        from .sampler import SamplerSession
        self.filtered_velocity()
        r = self.rig
        axis = 'TR_LO'
        sampler = SamplerSession(r)
        origin = r.get(axis, '-PosAct')
        target = origin + (.8 if origin <= 0 else -.8)
        self.command(2, 0)
        r.put(axis, '.VELO', .8)
        with sampler.configured({1: 'ax5.setpos', 2: 'ax5.enc.actvel'},
                                divisor=1, publish_rate=20):
            session = sampler.start()
            r.start_move(axis, target)
            blocks = sampler.frames((1, 2), session, blocks=30, timeout=8)
            speeds = []
            encoder_peak = 0.0
            for pos, enc in blocks:
                self.assertEqual(pos[:6], enc[:6])
                speeds.extend(abs(b-a)*pos[3] for a,b in zip(pos[6:], pos[7:]))
                encoder_peak = max(encoder_peak, max(abs(v) for v in enc[6:]))
            # A disable can synchronize the position setpoint to actual.
            # Do not silently discard a discontinuity: report it separately
            # rather than treating it as a commanded trajectory velocity.
            r.trace.append({'action': 'safety trajectory clamp',
                            'peak_setpoint_slope': max(speeds),
                            'peak_encoder_velocity': encoder_peak})
            self.assertGreaterEqual(sum(.45 <= v <= .476 for v in speeds), 10,
                                    'trajectory must actually reach its clamp')
            # Require the sampled trajectory slopes to stay bounded until
            # the first discontinuity. A discontinuity is only permissible
            # after a measured encoder overspeed and disabled drive.
            if max(speeds) > .476:
                self.assertGreaterEqual(encoder_peak, .5)
                self.assertEqual(r.get(axis, '-EnaAct'), 0)
                self.assertLessEqual(sum(v > .476 for v in speeds), 1,
                                     'only one disable synchronization step allowed')
            if r.get(axis, '-EnaAct') == 0:
                self.assertGreaterEqual(encoder_peak, .5,
                                        'unexpected disable without sampled encoder overspeed')
                self.assertEqual(r.get(axis, '-ErrId'), 0)
            else:
                r.wait(lambda: not r.get(axis, '-Busy')
                       and abs(r.get(axis, '-PosAct')-target) < .015,
                       'clamped motion completes', 12)
        self.command(2, 1)

    def test_overspeed_trip(self):
        self.filtered_velocity()
        r = self.rig
        axis = 'TR_LO'
        origin = r.get(axis, '-PosAct')
        target = origin + (.9 if origin <= 0 else -.9)
        r.put(axis, '.VELO', .8)
        r.start_move(axis, target)
        r.wait(lambda: abs(r.get(axis, '-VelAct')) > .6
               and r.get(axis, '-EnaAct') == 1,
               'unrestricted motion above safety threshold', 8)
        self.command(2, 0)
        r.wait(lambda: self.enabled(set()) and not r.get(axis, '-EnaCmd-RB')
               and self.feedback() == 1,
               'overspeed disables drive and reaches standstill', 10)
        stopped = r.get(axis, '-PosAct')
        self.assertGreater(abs(stopped - target), .03)
        self.command(2, 1)
        r.assert_stays(lambda: self.enabled(set())
                       and abs(r.get(axis, '-PosAct') - stopped) < .015,
                       'limit release alone cannot replay aborted move', .5)
        r.reset()
        r.move(axis, origin)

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
