"""EL7062 DS402 lifecycle tests with independent simulated drive feedback."""
from .probe_axis import ProbeCase
from slit_recovery import motor_idle


class DS402LifecycleTests(ProbeCase):
    def disabled(self):
        r, a = self.rig, self.axis
        return (r.get(a, '-EnaAct') == 0 and r.get(a, '-EnaCmd-RB') == 0
                and r.get(a, '-Busy') == 0)

    def disable(self):
        r, a = self.rig, self.axis
        r.put(a, '-StpCmd', 1)
        r.wait(lambda: r.get(a, '-Busy') == 0, 'probe stopped', 5)
        r.put(a, '-EnaCmd', 0)
        r.wait(self.disabled, 'probe disabled', 5)

    def stationary(self, position):
        r, a = self.rig, self.axis
        return (r.get(a, '-Busy') == 0
                and abs(r.get(a, '-PosAct')-position) < .003
                and abs(r.plant.probe_snapshot()['position_mm']-position) < .003
                and abs(r.get(a, '-VelAct')) < .005)

    def pending_start(self):
        r, a = self.rig, self.axis
        self.disable()
        r.plant.inject_probe(hold_enable=True)
        origin = r.plant.probe_snapshot()['position_mm']
        for suffix, value in (('-ExeCmd', 0), ('-MtnCmd', 3), ('-MtnCmdData', 0),
                              ('-TgtVelCmd', .1), ('-TgtPosCmd', .2)):
            r.put(a, suffix, value)
        r.client.put(r.name(a, '-ExeCmd'), 1, wait=False, notify=False)
        r.wait(lambda: r.get(a, '-Busy') == 1 and r.get(a, '-EnaAct') == 0
               and r.get(a, '-EnaCmd-RB') == 1
               and r.plant.probe_snapshot()['drive_state'] == 'switched',
               'DS402 auto-enable command pending before trajectory start', 1.5)
        self.assertAlmostEqual(r.plant.probe_snapshot()['position_mm'], origin, delta=.003)
        return origin

    def cancel_pending(self, suffix):
        r, a = self.rig, self.axis
        origin = self.pending_start()
        r.put(a, suffix, 0 if suffix == '-EnaCmd' else 1)
        r.wait(lambda: r.get(a, '-Busy') == 0, 'cancelled auto-enable clears Busy', 3)
        if suffix == '-EnaCmd':
            r.wait(self.disabled, 'cancelled enable stays disabled', 3)
        r.plant.inject_probe()
        r.assert_stays(lambda: self.stationary(origin) and r.get(a, '-ErrId') == 0
                       and (suffix != '-EnaCmd' or self.disabled()),
                       'cancelled move cannot replay after drive acknowledgement returns', .6)
        self.move(-.1)
        self.move(0)

    def test_ds402_stop_during_auto_enable(self):
        self.cancel_pending('-StpCmd')

    def test_ds402_disable_during_auto_enable(self):
        self.cancel_pending('-EnaCmd')

    def test_ds402_absolute_relative_velocity_and_disable(self):
        r, a = self.rig, self.axis
        self.disable()
        self.move(.12)
        r.stage_native(a, 2, -.06, .1)
        r.execute_native(a)
        self.arrived(.06)
        r.stage_native(a, 1, 0, -.08)
        r.execute_native(a)
        r.wait(lambda: r.get(a, '-PosAct') < .025, 'velocity move progresses', 5)
        r.put(a, '-StpCmd', 1)
        r.wait_native_stopped(a)
        self.disable()
        self.move(0)

    def test_ds402_fault_isolation_and_recovery(self):
        r, a = self.rig, self.axis
        counter = r.prefix+'SIM:SlitTest:PLC:counter'
        for cycle in range(3):
            with self.subTest(cycle=cycle):
                self.start(.3)
                r.wait(lambda: r.get(a, '-PosAct') > .035,
                       'EL7062 moving before drive fault', 5)
                r.plant.inject_probe(persistent_fault=True)
                r.wait(lambda: r.get(a, '-ErrId') != 0 and self.disabled(),
                       'EL7062 fault stops and disables axis', 5)
                self.assertEqual(int(r.get(a, '-ErrId')), 0x14655)
                stopped = r.plant.probe_snapshot()['position_mm']
                before = r.client.get(counter)
                r.move('TR_LO', .08)
                r.move('TR_LO', 0)
                r.wait(lambda: r.client.get(counter) > before,
                       'independent PLC continues during persistent EL7062 fault', 5)
                self.assertTrue(motor_idle(r, r.names))
                r.assert_stays(lambda: self.stationary(stopped) and self.disabled()
                               and r.get(a, '-ErrId') != 0,
                               'faulted EL7062 does not restart during healthy slit operation', .3)
                r.plant.inject_probe()
                r.put(a, '-RstCmd', 1)
                r.wait(lambda: r.get(a, '-ErrId') == 0
                       and r.plant.probe_snapshot()['drive_state'] == 'disabled',
                       'explicit DS402 reset clears fault', 5)
                r.assert_stays(lambda: self.stationary(stopped) and self.disabled(),
                               'reset alone must not replay old move', .5)
                self.move(0)

    def test_ds402_fault_during_auto_enable(self):
        r, a = self.rig, self.axis
        origin = self.pending_start()
        r.plant.inject_probe(persistent_fault=True, hold_enable=True)
        r.wait(lambda: r.get(a, '-ErrId') == 0x14655 and self.disabled(),
               'fault takes precedence over pending switch-on', 5)
        r.plant.inject_probe()
        r.assert_stays(lambda: self.disabled() and self.stationary(origin)
                       and r.get(a, '-ErrId') == 0x14655,
                       'restoring feedback cannot resume the queued move', .6)
        r.put(a, '-RstCmd', 1)
        r.wait(lambda: not r.get(a, '-ErrId') and self.disabled(),
               'reset clears DS402 fault without enabling', 5)
        r.assert_stays(lambda: self.disabled() and self.stationary(origin),
                       'no replay after fault reset', .6)
        self.move(-.1)
        self.move(0)


    def communication_loss(self, pending):
        """The simulation health flag affects the whole master, not one slave."""
        r, a = self.rig, self.axis
        def safe_without_motion():
            # A lost master re-enters axis startup, which deliberately sets
            # global Busy. Require disable and no execute even in that state.
            return (r.get(a, '-EnaAct') == 0 and r.get(a, '-EnaCmd-RB') == 0
                    and r.get(a, '-ExeCmd-RB') == 0
                    and r.get(a, '-SeqState') == 0
                    and (r.get(a, '-Busy') == 0 or r.get(a, '-InStartup') == 1))

        transport = r.open_text_commands()
        try:
            if pending:
                origin = self.pending_start()
            else:
                self.start(.3)
                r.wait(lambda: r.plant.probe_snapshot()['position_mm'] > .035
                       and r.get(a, '-Busy') == 1,
                       'probe moving before master communication loss', 5)
            try:
                r.text_command('Cfg.SimSetHealthy(0,0)')
                r.wait(lambda: r.get(a, '-ErrId') != 0 and safe_without_motion(),
                       'master communication loss cancels probe motion and enable', 8)
                # Invalid encoder data cannot establish physical standstill.
                r.wait(lambda: r.plant.probe_snapshot()['drive_state'] == 'disabled',
                       'independent plant observes disabled drive', 5)
                stopped = r.plant.probe_snapshot()['position_mm']
                if pending:
                    self.assertAlmostEqual(stopped, origin, delta=.003)
                self.assertLess(stopped, .25)
                r.assert_stays(lambda: safe_without_motion()
                               and r.plant.probe_snapshot()['drive_state'] == 'disabled'
                               and abs(r.plant.probe_snapshot()['position_mm']-stopped) < .003,
                               'no physical motion while communication is lost', .6)
            except Exception as error:
                # Capture the native axis before restoring bus health or
                # releasing the simulated drive's held enable acknowledgement.
                evidence = {}
                for field in ('-ErrId', '-EnaAct', '-EnaCmd-RB', '-Busy',
                              '-ExeCmd-RB', '-SeqState', '-Stat', '-PosAct',
                              '-PosSet', '-VelAct', '-InStartup', '-StartupHeld'):
                    try:
                        evidence[field] = r.get(a, field)
                    except Exception as read_error:
                        evidence[field] = str(read_error)
                evidence['plant'] = r.plant.probe_snapshot()
                raise AssertionError(f'{error}\nPROBE before communication restoration: {evidence}') from error
            finally:
                r.text_command('Cfg.SimSetHealthy(0,1)')
                r.plant.inject_probe()
            # Do not STOP, disable or reset before observing recovery:
            # those commands could conceal an unintended command replay.
            def recovery_without_replay():
                # Busy and InStartup can be published at different instants
                # during startup exit. Neither alone indicates motion replay.
                evidence = {field: r.get(a, field) for field in
                            ('-EnaAct', '-EnaCmd-RB', '-ExeCmd-RB', '-SeqState')}
                plant = r.plant.probe_snapshot()
                if (any(evidence.values()) or plant['drive_state'] == 'enabled'
                        or abs(plant['position_mm']-stopped) >= .003):
                    raise AssertionError(
                        f'PROBE replay during recovery: {evidence}, plant={plant}, stopped={stopped}')
                return True

            r.assert_stays(recovery_without_replay,
                           'communication restoration must not replay motion', .8)
            r.wait(lambda: r.get(a, '-InStartup') == 0 and self.disabled(),
                   'startup recovery clears Busy without enabling', 8)
            r.assert_stays(lambda: self.disabled() and self.stationary(stopped),
                           'recovered axis remains idle before explicit reset', .5)
            r.reset()
            r.put(a, '-RstCmd', 1)
            r.wait(lambda: r.get(a, '-ErrId') == 0
                   and r.get(a, '-InStartup') == 0 and self.disabled(),
                   'explicit reset restores probe readiness without enabling', 8)
            r.assert_stays(lambda: self.disabled() and self.stationary(stopped),
                           'reset must not replay interrupted motion', .6)
            self.move(-.1)
            self.move(0)
        finally:
            r.close_text_commands(transport)

    def test_ds402_comm_loss_during_enable(self):
        self.communication_loss(pending=True)

    def test_ds402_comm_loss_during_motion(self):
        self.communication_loss(pending=False)
