"""Cross-interface enable/disable and motion ownership against the SIM slit."""
from .base import SlitCase
from .motor_compliance import status_matches
from .sync import ownership_endpoints, endpoints_match
from slit_recovery import motor_idle, master_stationary

PHYSICAL = ('TR_LO', 'TR_HI')
VIRTUAL = ('CENTERY', 'GAPY')
AXES = PHYSICAL + VIRTUAL


class EnableOwnershipTests(SlitCase):
    def enable(self, axis, interface, value):
        if interface == 'motor':
            self.rig.client.put(self.rig.name(axis, '.CNEN'), value,
                                wait=False, notify=False)
        else:
            self.rig.put(axis, '-EnaCmd', value)

    def phase(self):
        return int(self.rig.client.get(self.rig.prefix+'SM00-Stat')) & 0xffff

    def healthy(self):
        for a in AXES:
            self.rig.check_native_error(a)
        self.assertEqual(self.rig.client.get(self.rig.prefix+'SM00-EnaCmd'), 1)
        self.assertEqual(self.phase() & 0x8000, 0, 'forced timeout recovery')
        return True

    def idle(self, enabled=None):
        rig = self.rig
        if not (self.healthy() and self.phase() == 0 and motor_idle(rig, AXES)):
            return False
        for a in AXES:
            if rig.get(a, '-Blocked') or rig.get(a, '-TrjSrcTyp-RB'):
                return False
            actual = int(rig.get(a, '-EnaAct'))
            if enabled is not None and actual != int(a in enabled):
                return False
            if rig.get(a, '-EnaCmd-RB') != actual:
                return False
            if not status_matches(rig.get(a, '.MSTA'), power=actual,
                                  done=True, moving=False, problem=False):
                return False
        return True

    def positions(self):
        return {a: self.rig.plant.physical_position(a) for a in PHYSICAL}

    def stationary(self, positions, enabled=None):
        return self.idle(enabled) and all(
            abs(self.rig.plant.physical_position(a)-p) < .003
            for a, p in positions.items())

    def initial(self):
        self.assertEqual(self.rig.stop_all(), [])
        self.rig.wait(lambda: self.idle(set()), 'disabled idle ownership baseline', 12)
        return self.positions()

    def wait_idle(self, positions, enabled, description):
        self.rig.wait(lambda: self.stationary(positions, enabled), description, 12)
        self.rig.assert_stays(lambda: self.stationary(positions, enabled),
                              description+' remains stable', .25)

    def disable_all(self, interface):
        # Remove master enable requests first, otherwise the SM can legitimately
        # re-enable a slave while preparing a master group.
        for a in VIRTUAL:
            self.enable(a, interface, 0)
        self.rig.wait(lambda: all(self.rig.get(a, '-EnaCmd-RB') == 0
                                  for a in VIRTUAL), 'master requests removed', 8)
        for a in PHYSICAL:
            self.enable(a, interface, 0)
        self.rig.wait(lambda: self.idle(set()), 'all axes disabled and ownership released', 12)

    def request(self, axis, target, interface):
        rig = self.rig
        self.assertGreater(abs(rig.get(axis, '-PosAct')-target), .08)
        self.assertEqual(rig.get(axis, '-EnaAct'), 1,
                         'must already be manually enabled, no helper auto-enable')
        initial = {a: rig.get(a, '-PosAct') for a in AXES}
        expected = ownership_endpoints(initial, axis, target)
        self.assertTrue(all(abs(expected[a]) < .65 for a in PHYSICAL))
        if interface == 'motor':
            rig.put(axis, '.VELO', .15)
            complete = rig.put(axis, '.VAL', target)
        else:
            complete = None
            self.assertEqual(rig.get(axis, '-AutoExecuteOnTargetPos-RB'), 0)
            for field, value in (('-ExeCmd', 0), ('-MtnCmd', 3), ('-MtnCmdData', 0),
                                 ('-TgtVelCmd', .15), ('-TgtPosCmd', target)):
                rig.put(axis, field, value)
            rig.put(axis, '-ExeCmd', 1)
        def active():
            self.healthy()
            if not rig.get(axis, '-Busy'):
                return False
            if axis in VIRTUAL:
                return (self.phase() in (4, 8)
                        and all(rig.get(a, '-TrjSrcTyp-RB') == 1
                                and rig.get(a, '-Blocked') == 1 for a in PHYSICAL))
            return (self.phase() == 1 and rig.get(axis, '-TrjSrcTyp-RB') == 0
                    and all(rig.get(a, '-Blocked') == 1 for a in VIRTUAL))
        rig.wait(active, axis+' acquires intended ownership after manual enable', 8)
        if complete is not None:
            self.assertFalse(complete.is_set())
        rig.wait(lambda: self.healthy() and motor_idle(rig, AXES)
                 and endpoints_match(rig, expected)
                 and (complete is None or complete.is_set()),
                 axis+' manually enabled move completes', 15)
        rig.wait(lambda: self.idle(), 'ownership returns to idle without reset', 15)
        rig.kinematics()
        rig.trace.append({'action': 'mixed enable/motion ownership', 'axis': axis,
                          'interface': interface, 'target': target,
                          'snapshot': rig.snapshot()})

    def test_enable_ownership_cross_interface_idle_slaves(self):
        origin = self.initial()
        for first, second in (('motor', 'native'), ('native', 'motor')):
            for axis in PHYSICAL:
                self.enable(axis, first, 1)
                self.wait_idle(origin, {axis}, 'only requested slave enabled')
                self.enable(axis, second, 0)
                self.wait_idle(origin, set(), 'other interface disables same slave')
            self.enable('TR_LO', first, 1)
            self.enable('TR_HI', second, 1)
            self.wait_idle(origin, set(PHYSICAL), 'both independently enabled slaves')
            self.enable('TR_LO', second, 0)
            self.wait_idle(origin, {'TR_HI'}, 'disabling one slave leaves peer enabled')
            self.enable('TR_HI', first, 0)
            self.wait_idle(origin, set(), 'both slaves disabled')

    def test_enable_ownership_mixed_slave_master_motion(self):
        self.initial()
        for axis, enable_interface, move_interface, target in (
                ('TR_LO', 'motor', 'native', .2),
                ('CENTERY', 'native', 'motor', -.2),
                ('TR_HI', 'native', 'motor', .25),
                ('GAPY', 'motor', 'native', -.2),
                ('TR_LO', 'native', 'motor', -.3),
                ('CENTERY', 'motor', 'native', .15)):
            origin = self.positions()
            self.enable(axis, enable_interface, 1)
            enabled = set(AXES) if axis in VIRTUAL else {axis}
            self.wait_idle(origin, enabled, axis+' manual enable before command')
            self.request(axis, target, move_interface)
            self.disable_all('native' if enable_interface == 'motor' else 'motor')

    def test_enable_ownership_master_after_partial_slave_enable(self):
        self.initial()
        for slave, master, interface, target in (
                ('TR_LO', 'CENTERY', 'motor', .2),
                ('TR_HI', 'GAPY', 'native', .3),
                ('TR_LO', 'GAPY', 'motor', -.25),
                ('TR_HI', 'CENTERY', 'native', -.15)):
            origin = self.positions()
            self.enable(slave, interface, 1)
            self.wait_idle(origin, {slave}, 'partially enabled slave group')
            other = 'native' if interface == 'motor' else 'motor'
            self.enable(master, other, 1)
            self.wait_idle(origin, set(AXES), 'master prepares remaining axes without motion')
            self.request(master, target, interface)
            self.disable_all(other)

    def test_enable_ownership_master_enable_during_slave_motion(self):
        rig = self.rig
        self.initial()
        for interface, axis, master in (('motor', 'TR_LO', 'CENTERY'),
                                        ('native', 'TR_HI', 'GAPY')):
            self.enable(axis, interface, 1)
            rig.wait(lambda: rig.get(axis, '-EnaAct') == 1, 'slave enabled', 8)
            start = rig.get(axis, '-PosAct')
            target = start + (.4 if start <= 0 else -.4)
            rig.put(axis, '.VELO', .1)
            complete = rig.put(axis, '.VAL', target)
            rig.wait(lambda: self.healthy() and self.phase() == 1
                     and rig.get(axis, '-Busy') == 1
                     and abs(rig.get(axis, '-PosAct')-start) > .035,
                     'slave owns active trajectory', 8)
            self.enable(master, interface, 1)
            def isolated():
                self.healthy()
                return (self.phase() == 1 and rig.get(axis, '-Busy') == 1
                        and all(rig.get(a, '-EnaAct') == 0
                                and rig.get(a, '-EnaCmd-RB') == 0
                                and rig.get(a, '-Blocked') == 1 for a in VIRTUAL)
                        and rig.get(axis, '-TrjSrcTyp-RB') == 0)
            rig.wait(isolated, 'master enable rejected while slave owns motion', 5)
            rig.assert_stays(isolated, 'master request cannot steal slave ownership', .25)
            rig.wait(lambda: self.healthy() and complete.is_set() and self.idle()
                     and abs(rig.get(axis, '-PosAct')-target) < .015,
                     'slave reaches original target', 15)
            self.disable_all('native')
            origin = self.positions()
            self.enable(master, 'native', 1)
            self.wait_idle(origin, set(AXES), 'fresh master enable after slave completes')
            pos = rig.get(master, '-PosAct')
            self.request(master, pos+(-.15 if pos>0 else .15), 'motor')
            self.disable_all('native')

    def test_enable_ownership_disable_slave_during_master_motion(self):
        rig = self.rig
        self.initial()
        for slave, interface in (('TR_LO', 'motor'), ('TR_HI', 'native')):
            master = 'CENTERY'
            self.enable(master, 'native', 1)
            rig.wait(lambda: self.idle(set(AXES)), 'master group prepared', 8)
            start = rig.get(master, '-PosAct')
            target = start+(.4 if start<=0 else -.4)
            rig.put(master, '.VELO', .1)
            complete = rig.put(master, '.VAL', target)
            rig.wait(lambda: self.healthy() and self.phase() == 8
                     and abs(rig.get(master, '-PosAct')-start) > .035,
                     'master owns motion before slave disable', 8)
            self.enable(slave, interface, 0)
            # A manual loss of enable may latch a slave interlock in the
            # virtual axes. Do not hide it with a premature RESET.
            allowed = (0, 0x1432b, 0x1432e, 0x14317)
            def stopped():
                for a in AXES:
                    self.assertIn(int(rig.get(a, '-ErrId')), allowed,
                                  a+' unexpected error during manual group abort')
                return (complete.is_set() and motor_idle(rig, AXES)
                        and all(rig.get(a, '-EnaAct') == 0
                                and rig.get(a, '-EnaCmd-RB') == 0
                                and rig.get(a, '-TrjSrcTyp-RB') == 0 for a in AXES)
                        and self.phase() == 0)
            rig.wait(stopped, 'slave disable aborts group and releases ownership', 12)
            self.assertGreater(abs(rig.get(master, '-PosAct')-target), .06)
            positions = self.positions()
            rig.assert_stays(lambda: stopped() and all(
                abs(rig.plant.physical_position(a)-p)<.003 for a,p in positions.items()),
                'cancelled coordinated move cannot replay', .5)
            if any(rig.get(a, '-ErrId') for a in AXES):
                rig.reset()  # Only after verifying terminal state and fault scope.
            self.wait_idle(positions, set(), 'group ready after manual abort')
            self.enable(slave, 'native', 1)
            self.wait_idle(positions, {slave}, 'fresh independent slave enable')
            pos = rig.get(slave, '-PosAct')
            self.request(slave, pos+(-.15 if pos>0 else .15), 'motor')
            self.disable_all('native')

    def test_enable_ownership_rapid_mixed_slave_enable_disable(self):
        rig = self.rig
        origin = self.initial()
        for axis in PHYSICAL:
            for first, second in (('motor', 'native'), ('native', 'motor')):
                # No waiting for enable feedback between commands: cancel an
                # in-flight amplifier/brake enable, then repeat with reversed
                # interfaces. The last disable must win.
                for _ in range(4):
                    self.enable(axis, first, 1)
                    self.enable(axis, second, 0)
                    # CNEN uses ordinary CA writes; explicitly observe the
                    # command readback before the next burst.
                    rig.wait(lambda: rig.get(axis, '-EnaCmd-RB') == 0,
                             'final disable acknowledged', 5)
                self.wait_idle(origin, set(), 'mixed enable cancellation leaves idle group')
                self.enable(axis, first, 1)
                self.wait_idle(origin, {axis}, 'fresh enable after rapid cancellation')
                pos = rig.get(axis, '-PosAct')
                self.request(axis, pos+(-.15 if pos>0 else .15), second)
                self.disable_all(second)
                origin = self.positions()

    def test_master_hold_and_single_disable(self):
        self.master_hold(-1)

    def test_master_finite_auto_disable(self):
        # Below the default 10 s state-machine watchdog.
        self.master_hold(6)

    def master_hold(self, delay):
        rig = self.rig
        self.initial()
        transport = rig.open_text_commands()
        saved = {}
        try:
            for axis in VIRTUAL:
                number = rig.profile['axes'][axis]
                saved[number] = rig.text_command(f'GetAxisAutoDisableAfterTime({number})', query=True)
                rig.text_command(f'Cfg.SetAxisAutoDisableAfterTime({number},{delay})')
                self.assertEqual(rig.text_command(f'GetAxisAutoDisableAfterTime({number})', query=True), delay)
            def ready():
                self.healthy()
                for axis in AXES:
                    self.assertEqual(rig.get(axis, '-WrnId'), 0)
                return (self.phase() in (8, 16, 32)
                        and all(rig.get(a, '-EnaAct') and rig.get(a, '-EnaCmd-RB') for a in AXES)
                        and all(rig.get(a, '-TrjSrcTyp-RB') == 1 for a in PHYSICAL))
            for axis, interface in (('CENTERY', 'native'), ('GAPY', 'motor')):
                origin = rig.get(axis, '-PosAct')
                rig.move(axis, origin+.15)
                rig.wait(lambda: ready() and master_stationary(rig), 'ready MASTER', 10)
                held = {a: rig.get(a, '-PosAct') for a in AXES}
                def holding():
                    return (ready() and master_stationary(rig, check_velocity=False)
                            and all(abs(rig.get(a, '-PosAct')-p) < .015
                                    for a, p in held.items()))
                if delay > 0:
                    rig.assert_stays(holding, 'external slaves stay Busy until timer expires', 4)
                    self.wait_idle(self.positions(), set(), 'timer releases both masters and blades')
                    rig.move(axis, origin)
                    rig.wait(lambda: ready() and master_stationary(rig), 'fresh move after timed release', 10)
                    self.wait_idle(self.positions(), set(), 'timed release after return move')
                    continue
                rig.assert_stays(holding, 'enabled MASTER beyond default timeout', 12)
                rig.move(axis, origin-.15)
                rig.wait(lambda: ready() and master_stationary(rig), 'ready MASTER after move', 10)
                rig.move(axis, origin)
                rig.wait(lambda: ready() and master_stationary(rig), 'ready MASTER after move', 10)
                positions = self.positions()
                self.enable(axis, interface, 0)
                self.wait_idle(positions, set(), 'single master disable releases entire group')
                # No reset between disable and fresh motion.
                rig.move('TR_LO', rig.get('TR_LO', '-PosAct')+.12)
                rig.move('TR_LO', rig.get('TR_LO', '-PosAct')-.12)
                self.disable_all('native')
        finally:
            try:
                for a in VIRTUAL:
                    rig.put(a, '.STOP', 1)
                rig.wait(lambda: motor_idle(rig, VIRTUAL) and all(
                    abs(rig.get(a, '-VelAct')) < .005 for a in PHYSICAL),
                    'coordinated standstill before disable', 8)
                for a in VIRTUAL:
                    rig.put(a, '-EnaCmd', 0)
                rig.wait(lambda: self.idle(set()), 'MASTER released during cleanup', 12)
            finally:
                try:
                    for number, value in saved.items():
                        rig.text_command(f'Cfg.SetAxisAutoDisableAfterTime({number},{value:g})')
                finally:
                    rig.close_text_commands(transport)

    def pending_master(self, axis, disable):
        r = self.rig
        positions = self.initial()
        origin = r.get(axis, '-PosAct')
        self.assertFalse(r.get(axis, '-AutoExecuteOnTargetPos-RB'))
        r.plant.inject('TR_HI', acknowledge_enable=False)
        try:
            for suffix, value in (('-ExeCmd', 0), ('-MtnCmd', 3), ('-MtnCmdData', 0),
                                  ('-TgtVelCmd', .2), ('-TgtPosCmd', origin+.2)):
                r.put(axis, suffix, value)
            r.client.put(r.name(axis, '-ExeCmd'), 1, wait=False, notify=False)

            def pending():
                word = int(r.get(axis, '-Stat'))
                required = (1 << 3) | (1 << 22)  # Busy and GlobalBusy
                return (self.healthy() and word & required == required
                        and not word & (1 << 21)  # no local trajectory
                        and r.get('TR_HI', '-EnaCmd-RB') and not r.get('TR_HI', '-EnaAct'))
            r.wait(pending, 'master waiting for TR_HI acknowledgement', 2)
            for blade, pos in positions.items():
                self.assertAlmostEqual(r.plant.physical_position(blade), pos, delta=.003)
            if disable:
                self.enable(axis, 'native', 0)
            else:
                r.put(axis, '.STOP', 1)
            r.wait(lambda: not r.get(axis, '-Busy'), 'pending master cancelled', 3)
        finally:
            r.plant.inject('TR_HI', acknowledge_enable=True)
        def cancelled():
            return (self.healthy() and not r.get(axis, '-Busy')
                    and abs(r.get(axis, '-PosAct')-origin) < .015
                    and all(abs(r.plant.physical_position(a)-p) < .003
                            for a, p in positions.items()))
        r.assert_stays(cancelled, 'restored acknowledgement must not replay move', .6)
        if disable:
            self.wait_idle(positions, set(), 'disable releases master ownership')
        r.move(axis, origin-.1)
        r.move(axis, origin)

    def test_pending_center_stop(self):
        self.pending_master('CENTERY', False)

    def test_pending_center_disable(self):
        self.pending_master('CENTERY', True)

    def test_pending_gap_stop(self):
        self.pending_master('GAPY', False)

    def test_pending_gap_disable(self):
        self.pending_master('GAPY', True)
