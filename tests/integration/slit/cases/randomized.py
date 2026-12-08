"""Seeded state-transition regression; only bounded, legal SIM motion."""
import random
from .base import SlitCase
from slit_recovery import motor_idle, wait_checked, stationary_dwell
from slit_motion_checks import observe_motion


OPERATIONS = ('motor', 'native', 'stop', 'disable', 'idle_cycle', 'reset')


def sequence(seed, rounds=2):
    rng = random.Random(seed)
    result = []
    for _ in range(rounds):
        operations = list(OPERATIONS)
        rng.shuffle(operations)
        for operation in operations:
            result.append((operation, rng.choice(('TR_LO', 'TR_HI')),
                           rng.choice((-.3, -.2, .2, .3)),
                           rng.choice((.08, .1, .12))))
    return result


class RandomizedTests(SlitCase):
    def run_sequence(self, seed):
        rig = self.rig
        axes = tuple(rig.profile['axes'])
        physical = tuple(rig.profile['physical'])
        previous = {a: rig.get(a, '.VELO') for a in physical}

        def positions():
            return {a: rig.get(a, '-PosAct') for a in physical}

        def terminal():
            return (motor_idle(rig, axes)
                    and all(rig.get(a, '.SEVR') == 0 and rig.get(a, '.LVIO') == 0
                            for a in axes))

        def dwell():
            wait_checked(rig, terminal, 'all motor records complete', 10)
            stationary_dwell(rig, positions(), seconds=.3)
            rig.kinematics()

        try:
            for index, (op, axis, target, velocity) in enumerate(sequence(seed)):
                with self.subTest(seed=seed, index=index, operation=op, axis=axis):
                    origin = rig.get(axis, '-PosAct')
                    # Ensure every active move is long enough to observe;
                    # switch sign when a randomized endpoint is too close.
                    if abs(origin-target) < .16:
                        target = -.3 if origin >= 0 else .3
                    self.assertLess(rig.get(axis, '-CfgDLLM-RB'), target)
                    self.assertLess(target, rig.get(axis, '-CfgDHLM-RB'))
                    rig.trace.append({'action': 'randomized transition', 'seed': seed,
                                      'index': index, 'operation': op, 'axis': axis,
                                      'target': target, 'velocity': velocity,
                                      'positions': positions()})
                    rig.put(axis, '.VELO', velocity)
                    if op == 'motor':
                        rig.move(axis, target)
                    elif op == 'native':
                        rig.native_move(axis, target, velocity=velocity)
                    elif op in ('stop', 'disable'):
                        with observe_motion(rig, axis):
                            complete = rig.start_move(axis, target)
                            wait_checked(rig, lambda: rig.get(axis, '.DMOV') == 0
                                         and abs(rig.get(axis, '-PosAct')-origin) > .025,
                                         'randomized interruption during motion', 8)
                            self.assertFalse(complete.is_set())
                            if op == 'stop':
                                rig.put(axis, '.STOP', 1)
                            else:
                                rig.put(axis, '-EnaCmd', 0)
                            wait_checked(rig, lambda: complete.is_set() and terminal(),
                                         'interrupted motor callback completes', 10)
                            self.assertGreater(abs(rig.get(axis, '-PosAct')-target), .035)
                            if op == 'disable':
                                rig.wait_drive_disabled(axis)
                            held = positions()
                            stationary_dwell(rig, held, seconds=.3)
                            rig.put(axis, '-EnaCmd', 1)
                            wait_checked(rig, lambda: rig.get(axis, '-EnaAct') == 1,
                                         're-enable after interruption', 10)
                            stationary_dwell(rig, held, seconds=.3)
                    elif op == 'idle_cycle':
                        held = positions()
                        for _ in range(2):
                            rig.put(axis, '-EnaCmd', 1)
                            wait_checked(rig, lambda: rig.get(axis, '-EnaAct') == 1,
                                         'idle drive enable', 10)
                            rig.put(axis, '.STOP', 1)
                            rig.put(axis, '-EnaCmd', 0)
                            rig.wait_drive_disabled(axis)
                            stationary_dwell(rig, held, seconds=.3)
                    else:
                        held = positions()
                        rig.reset()
                        stationary_dwell(rig, held, seconds=.3)
                    dwell()
            # Fresh motion in both ownership modes after the complete sequence.
            for axis in ('TR_LO', 'TR_HI', 'CENTERY', 'GAPY'):
                origin = rig.get(axis, '-PosAct')
                target = origin + (-.08 if origin > 0 else .08)
                rig.move(axis, target)
                rig.move(axis, origin)
                dwell()
            rig.trace.append({'action': 'randomized sequence completed', 'seed': seed})
        except Exception:
            rig.trace.append({'action': 'randomized failure before cleanup',
                              'seed': seed, 'snapshot': rig.snapshot()})
            raise
        finally:
            errors = rig.stop_all()
            for axis, velocity in previous.items():
                rig.put(axis, '.VELO', velocity)
            self.assertFalse(errors, str(errors))

    def test_randomized_seed_17(self):
        self.run_sequence(17)

    def test_randomized_seed_43(self):
        self.run_sequence(43)

    def test_randomized_seed_101(self):
        self.run_sequence(101)
