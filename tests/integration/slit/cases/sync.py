from .base import SlitCase
from slit_recovery import motor_idle
from slit_motion_checks import observe_motion


class SyncTests(SlitCase):
    def test_slave_drive_fault_during_master_motion(self):
        r = self.rig
        r.start_move('CENTERY', .7)
        r.wait(lambda: r.get('CENTERY', '-Busy') and all(
            r.get(a, '-TrjSrcTyp-RB') and r.get(a, '-PosAct') > .06
            for a in r.profile['physical']), 'both slaves following CENTERY', 5)
        r.plant.inject('TR_HI', drive_fault=True)
        r.fault_stopped('TR_HI', 0x1460E)
        r.wait(lambda: all(not r.get(a, '-Busy') for a in r.names),
               'slave drive fault stops coordinated motion', 8)
        stopped = {a: r.plant.physical_position(a) for a in r.profile['physical']}
        self.assertLess(stopped['TR_HI'], .65)
        r.plant.inject('TR_HI', drive_fault=False)

        def stationary():
            return all(not r.get(a, '-Busy') and abs(r.plant.physical_position(a)-p) < .003
                       for a, p in stopped.items())
        r.assert_stays(lambda: stationary() and r.get('TR_HI', '-ErrId') == 0x1460E,
                       'drive fault remains latched', .5)
        r.reset()
        r.assert_stays(stationary, 'reset cannot resume coordinated move', .6)
        r.move('CENTERY', 0)

    def test_slave_feedback_fault_stops_master_motion(self):
        if self.loop != 'closed':
            self.skipTest('requires primary EL5042 feedback')
        self.rig.start_move('CENTERY', .7)
        self.rig.wait(lambda: self.rig.get('TR_HI', '-PosAct') > .06, 'coordinated motion before encoder freeze', 5)
        self.rig.plant.inject('TR_HI', frozen=True)
        self.rig.fault_stopped('TR_HI', 0x14C08)
        self.rig.wait(lambda: all(self.rig.get(axis, '-Busy') == 0 for axis in self.rig.names),
                      'slave fault stops coordinated group', 5)

    def test_stop_during_coordinated_motion(self):
        self.rig.start_move('CENTERY', .7)
        self.rig.wait(lambda: self.rig.get('CENTERY', '-Busy') == 1
                      and all(self.rig.get(axis, '-PosAct') > .06
                              for axis in self.rig.profile['physical']),
                      'both blades moving before coordinated STOP', 5)
        before = {axis: self.rig.get(axis, '-PosAct') for axis in self.rig.profile['physical']}
        self.rig.stop_motion('CENTERY')
        def stopped():
            for axis in self.rig.names:
                self.assertEqual(self.rig.get(axis, '-ErrId'), 0, axis + ' fault during coordinated STOP')
            return (self.rig.get('CENTERY', '-Busy') == 0
                    and all(self.rig._drive_stationary(axis) and abs(self.rig.get(axis, '-VelAct')) < .01
                            for axis in self.rig.profile['physical']))
        self.rig.wait(stopped, 'both blades finish coordinated ramp-down without faults', 5)
        positions = {axis: self.rig.get(axis, '-PosAct') for axis in self.rig.profile['physical']}
        for axis, position in positions.items():
            self.assertLess(position, .65, axis + ' must stop before the original target')
            self.assertGreaterEqual(position, before[axis] - .015, axis + ' must not jump backwards')
        self.assertAlmostEqual(positions['TR_LO'], positions['TR_HI'], delta=.03)
        self.rig.assert_stays(stopped, 'coordinated STOP remains stationary and fault-free', seconds=.5)
        self.rig.kinematics()
        self.rig.move('CENTERY', 0)  # A fresh command must recover normal coordinated motion.

    def test_virtual_center(self):
        self.rig.move('CENTERY', .2)
        for axis in self.rig.profile['physical']:
            self.assertAlmostEqual(self.rig.get(axis, '-PosAct'), .2, delta=.025)
        self.rig.kinematics()

    def test_virtual_gap(self):
        self.rig.move('GAPY', .4)
        self.assertAlmostEqual(self.rig.get('TR_LO', '-PosAct'), -.2, delta=.025)
        self.assertAlmostEqual(self.rig.get('TR_HI', '-PosAct'), .2, delta=.025)
        self.rig.kinematics()

    def test_master_to_slave_to_master_transition(self):
        self.rig.move('CENTERY', .15)
        self.rig.move('TR_LO', -.15)
        self.rig.kinematics()
        gap = self.rig.get('TR_HI', '-PosAct') - self.rig.get('TR_LO', '-PosAct')
        self.rig.move('CENTERY', -.1)
        self.assertAlmostEqual(self.rig.get('TR_HI', '-PosAct') - self.rig.get('TR_LO', '-PosAct'), gap, delta=.03)
        self.rig.kinematics()

    def test_physical_axes_use_external_trajectory_during_master_move(self):
        self.rig.start_move('CENTERY', .6)
        self.rig.wait(lambda: all(self.rig.get(axis, '-TrjSrcTyp-RB') == 1
                                 for axis in self.rig.profile['physical']), 'master selects external slave trajectories', 5)
        self.assertEqual(int(self.rig.client.get(self.rig.prefix + 'SM00-Stat')) & 32768, 0)
        self.rig.wait(lambda: abs(self.rig.get('CENTERY', '-PosAct') - .6) < .02
                      and not self.rig.get('CENTERY', '-Busy'), 'master move completes', 10)
        self.rig.kinematics()

    def test_repeated_master_slave_ownership_with_motor_completion(self):
        rig = self.rig
        physical = ('TR_LO', 'TR_HI')
        virtual = ('CENTERY', 'GAPY')
        axes = physical + virtual
        # Deliberately alternate owners, including both masters and both
        # blades, without RESET, SYNC or a fixture preparation between moves.
        # All endpoints are inside the dedicated fixture's normal range.
        for axis, target in OWNERSHIP_SEQUENCE:
            with self.subTest(axis=axis, target=target):
                self.assertEqual(rig.client.get(rig.prefix+'SM00-EnaCmd'), 1)
                initial = {a: rig.get(a, '-PosAct') for a in axes}
                self.assertGreater(abs(target-initial[axis]),
                                   max(.08, 2*rig.get(axis, '.SPDB')),
                                   'test must request observable motion beyond motor deadband')
                expected = ownership_endpoints(initial, axis, target)
                rig.put(axis, '.VELO', .2)
                with observe_motion(rig, axis, target):
                    complete = rig.start_move(axis, target)
                    def active():
                        for a in axes:
                            rig.check_native_error(a)
                        if rig.get(axis, '-Busy') != 1:
                            return False
                        if complete.is_set():
                            raise AssertionError(axis+': motor callback completed while busy')
                        if axis in virtual:
                            return all(rig.get(a, '-TrjSrcTyp-RB') == 1 for a in physical)
                        other = next(a for a in physical if a != axis)
                        self.assertAlmostEqual(rig.get(other, '-PosAct'), initial[other], delta=.015)
                        return (rig.get(axis, '-TrjSrcTyp-RB') == 0
                                and all(rig.get(a, '-Blocked') == 1 for a in virtual))
                    rig.wait(active, axis+' acquires exclusive motion ownership', 5)
                    def arrived():
                        for a in axes:
                            rig.check_native_error(a)
                        return (complete.is_set() and motor_idle(rig, axes)
                                and endpoints_match(rig, expected))
                    rig.wait(arrived, axis+' completes and all motor flags settle', 12)
                    self.assertEqual(rig.get(axis, '.LVIO'), 0)
                    self.assertEqual(rig.get(axis, '.SEVR'), 0)
                    rig.assert_stays(arrived, axis+' completed move does not replay', .3)
                rig.kinematics()
                rig.trace.append({'action': 'alternating ownership completed',
                                  'axis': axis, 'target': target, 'expected': expected})


# Keep each requested displacement large enough to observe the busy/ownership
# transition, including the last center move after closing the gap.
OWNERSHIP_SEQUENCE = (
    ('CENTERY', .25), ('TR_LO', -.25),
    ('GAPY', .3), ('TR_HI', -.25),
    ('CENTERY', -.35), ('TR_HI', .25),
    ('GAPY', -.25), ('TR_LO', .4),
    ('GAPY', 0), ('CENTERY', 0),
)


def ownership_endpoints(initial, axis, target):
    lo, hi = initial['TR_LO'], initial['TR_HI']
    center, gap = (lo+hi)/2, hi-lo
    if axis == 'CENTERY':
        lo, hi = target-gap/2, target+gap/2
    elif axis == 'GAPY':
        lo, hi = center-target/2, center+target/2
    elif axis == 'TR_LO':
        lo = target
    elif axis == 'TR_HI':
        hi = target
    else:
        raise ValueError(axis)
    return {'TR_LO': lo, 'TR_HI': hi, 'CENTERY': (lo+hi)/2, 'GAPY': hi-lo}


def endpoints_match(rig, expected):
    return all(abs(rig.get(axis, '-PosAct')-value) <= .025
               for axis, value in expected.items())
