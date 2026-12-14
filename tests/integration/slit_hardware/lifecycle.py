"""Bounded command cancellation on real slit hardware; no injected faults."""
import time
import unittest

from slit_recovery import motor_idle, master_stationary


NAMES = (
    'test_pending_lo_stop',
    'test_pending_hi_disable',
    'test_pending_center_stop',
    'test_pending_center_disable',
    'test_pending_lo_stop_reset',
    'test_pending_hi_stop_reset',
    'test_pending_gap_disable',
    'test_pending_gap_stop',
    'test_pending_hi_stop',
    'test_master_finite_auto_disable',
    'test_master_hold_and_single_disable',
)


class LifecycleTests(unittest.TestCase):
    def cancel(self, axis, disable=False, reset=False, repeats=1):
        rig = self.rig
        axes = tuple(rig.profile['axes'])
        tolerance = rig.profile['tolerance']
        with rig.native_configuration(axis):
            for index in range(repeats):
                rig.stop_and_disable_axes()
                positions = {a: rig.get(a, '-PosAct') for a in axes}
                origin = positions[axis]
                target = rig.origins[axis] + rig.profile['step']/2
                recovery = rig.origins[axis] - rig.profile['step']/2
                rig.validate_target(axis, target)
                rig.validate_target(axis, recovery)
                self.assertGreater(abs(target-origin), 2*tolerance)
                self.assertEqual(rig.text_command(
                    f'GetAxisEnableAutoEnable({rig.profile["axes"][axis]})', query=True), 1)
                for field, value in (('-ExeCmd', 0), ('-MtnCmd', 3),
                                     ('-MtnCmdData', 0),
                                     ('-TgtVelCmd', rig.profile['velocity']),
                                     ('-TgtPosCmd', target)):
                    rig.native_put(axis, field, value)
                # Validate via native_put before triggering. Observe a queued
                # request, not merely an already moving axis with Busy high.
                rig.native_put(axis, '-ExeCmd', 1, expected=target)
                # Read the packed status in one CA operation. The virtual
                # axis may already be enabled while its physical slaves wake.
                # Use native bits (not the derived BusyLocal/BusyGlobal PVs).
                busy, local_busy, global_busy = 1 << 3, 1 << 21, 1 << 22
                enabled = 1 << 1
                observed = []
                def pending():
                    word = int(rig.get(axis, '-Stat'))
                    velocity = rig.get(axis, '-VelAct')
                    position = rig.get(axis, '-PosAct')
                    last_word = int(rig.get(axis, '-Stat'))
                    if len(observed) < 20:
                        observed.append((word, last_word, velocity, position))
                    required = busy | global_busy
                    forbidden = local_busy
                    if axis in rig.profile['physical']:
                        forbidden |= enabled
                    return ((word & required) == required
                            and (last_word & required) == required
                            and not ((word | last_word) & forbidden)
                            and abs(velocity) < .005
                            and abs(position-origin) <= tolerance)
                try:
                    rig.wait(pending, axis+' pending auto-enable before motion', 3)
                except AssertionError as error:
                    # Capture evidence before the context manager stops axes.
                    status = {a: hex(int(rig.get(a, '-Stat'))) for a in axes}
                    snapshot = rig.snapshot()
                    rig.trace.append({'action': 'pending observation failed',
                                      'axis': axis, 'cycle': index,
                                      'target': target, 'origin': origin,
                                      'samples': observed, 'status_words': status,
                                      'snapshot': snapshot})
                    raise AssertionError(f'{error}; cycle={index}; '
                                         f'status_words={status}; '
                                         f'samples={observed}; snapshot={snapshot}') from error
                if disable:
                    rig.native_put(axis, '-EnaCmd', 0)
                else:
                    rig.put(axis, '.STOP', 1)
                def terminal():
                    return (motor_idle(rig, axes)
                            and (not disable or
                                 (rig.get(axis, '-EnaAct') == 0
                                  and rig.get(axis, '-EnaCmd-RB') == 0
                                  and (axis not in rig.profile['physical']
                                       or not rig.drive_enable_commanded(axis))))
                            and (not disable or axis in rig.profile['physical']
                                 or self.group_released()))
                rig.wait(terminal, axis+' cancelled pending request reaches standstill', 10)
                stopped = {a: rig.get(a, '-PosAct') for a in axes}
                self.assertGreater(abs(stopped[axis]-target), tolerance)
                def hold(seconds):
                    end = time.monotonic()+seconds
                    while time.monotonic() < end:
                        rig.healthy()
                        self.assertTrue(terminal(), 'cancelled request restarted')
                        for a, position in stopped.items():
                            self.assertAlmostEqual(rig.get(a, '-PosAct'), position,
                                                   delta=tolerance)
                        time.sleep(.02)
                hold(.6)
                if reset:
                    # No STOP, SYNC or new target between reset and the hold.
                    # Only reset a healthy stationary axis; no fault injection.
                    rig.client.put(rig.prefix+axis+'-RstCmd', 1)
                    hold(.6)
                rig.trace.append({'action': 'pending startup cancelled',
                                  'axis': axis, 'disable': disable, 'reset': reset,
                                  'cycle': index, 'target': target,
                                  'snapshot': rig.snapshot()})
                rig.sync_motor(axis)
                rig.native_move(axis, recovery, recovery)
                rig.native_move(axis, rig.origins[axis], rig.origins[axis])

    def test_pending_lo_stop(self): self.cancel('TR_LO')
    def test_pending_hi_disable(self): self.cancel('TR_HI', disable=True)
    def test_pending_center_stop(self): self.cancel('CENTERY', repeats=3)
    def test_pending_center_disable(self): self.cancel('CENTERY', disable=True, repeats=3)
    def test_pending_lo_stop_reset(self): self.cancel('TR_LO', reset=True)
    def test_pending_hi_stop_reset(self): self.cancel('TR_HI', reset=True)

    def group_released(self):
        rig = self.rig
        return (int(rig.read('SM00-Stat')) & 0xffff == 0
                and motor_idle(rig, tuple(rig.profile['axes']))
                and all(rig.get(a, '-EnaAct') == 0
                        and rig.get(a, '-EnaCmd-RB') == 0
                        and rig.get(a, '-Blocked') == 0
                        and rig.get(a, '-TrjSrcTyp-RB') == 0
                        for a in rig.profile['axes']))

    def test_pending_gap_stop(self): self.cancel('GAPY', repeats=3)
    def test_pending_hi_stop(self): self.cancel('TR_HI', repeats=3)

    def test_pending_gap_disable(self):
        self.cancel('GAPY', disable=True, repeats=3)

    def test_master_hold_and_single_disable(self):
        self.master_hold(-1)

    def test_master_finite_auto_disable(self):
        # Below the default 10 s state-machine watchdog.
        self.master_hold(6)

    def master_hold(self, delay):
        rig = self.rig
        axes = tuple(rig.profile['axes'])
        step = rig.profile['step']/2
        tolerance = rig.profile['tolerance']
        rig.stop_and_disable_axes()
        transport = rig.open_text_commands()
        saved = {}
        try:
            for axis in ('CENTERY', 'GAPY'):
                number = rig.profile['axes'][axis]
                saved[number] = rig.text_command(f'GetAxisAutoDisableAfterTime({number})', query=True)
                rig.text_command(f'Cfg.SetAxisAutoDisableAfterTime({number},{delay})')
                self.assertEqual(rig.text_command(f'GetAxisAutoDisableAfterTime({number})', query=True), delay)
            def ready():
                rig.healthy()
                return (int(rig.read('SM00-Stat')) & 0xffff in (8, 16, 32)
                        and all(rig.get(a, '-EnaAct') and rig.get(a, '-EnaCmd-RB') for a in axes)
                        and all(rig.get(a, '-TrjSrcTyp-RB') == 1 for a in rig.profile['physical']))
            def hold(predicate, seconds):
                started = time.monotonic()
                positions = {a: rig.get(a, '-PosAct') for a in axes}
                while time.monotonic()-started < seconds:
                    try:
                        rig.healthy()
                        self.assertTrue(predicate(), 'group ownership or enable changed during hold')
                        for a, pos in positions.items():
                            self.assertAlmostEqual(rig.get(a, '-PosAct'), pos, delta=tolerance)
                    except AssertionError as error:
                        # Capture live evidence before finally issues STOP/disable.
                        fields = ('-Stat', '-Busy', '-EnaAct', '-EnaCmd-RB',
                                  '-TrjSrcTyp-RB', '-Blocked', '-VelAct',
                                  '-PosAct', '-PosSet', '-AtTarget', '-ErrId',
                                  '-WrnId', '.DMOV', '.MOVN', '.MIP', '.PACT')
                        evidence = {'elapsed': time.monotonic()-started,
                                    'master': axis, 'target': target,
                                    'SM00-Stat': rig.read('SM00-Stat'),
                                    'SM00-StateCmd': rig.read('SM00-StateCmd'),
                                    'SM00-EnaCmd': rig.read('SM00-EnaCmd'),
                                    'axes': {a: {f: rig.get(a, f) for f in fields} for a in axes},
                                    'auto_disable_after': {
                                        a: rig.text_command(
                                            f'GetAxisAutoDisableAfterTime({rig.profile["axes"][a]})',
                                            query=True) for a in ('CENTERY', 'GAPY')},
                                    'initial_positions': positions}
                        rig.trace.append({'action': 'master hold failed', **evidence})
                        raise AssertionError(f'{error}; live hold diagnostics: {evidence}') from error
                    time.sleep(.05)
            for axis in ('CENTERY', 'GAPY'):
                origin = rig.origins[axis]
                for target in (origin+step, origin-step, origin):
                    rig.validate_target(axis, target)
                    complete = rig.start(axis, target, retained_master=True)
                    rig.finish(axis, target, complete, retained_master=True)
                    rig.wait(lambda: ready() and master_stationary(rig), 'ready MASTER after move')
                    if delay > 0:
                        hold(lambda: ready() and master_stationary(rig, check_velocity=False), 4)
                        rig.wait(self.group_released, 'timer releases both masters and blades', 5)
                        hold(self.group_released, .6)
                    elif target == origin+step:
                        hold(lambda: ready() and master_stationary(rig, check_velocity=False), 12)
                if delay > 0:
                    continue
                rig.native_put(axis, '-EnaCmd', 0)
                rig.wait(self.group_released, 'one master disable releases entire group', 15)
                hold(self.group_released, .6)
                # Restart from IDLE without a reset; bounded physical move.
                blade = 'TR_LO'
                target = rig.origins[blade]+step
                rig.validate_target(blade, target)
                rig.move(blade, target)
                rig.move(blade, rig.origins[blade])
                rig.stop_and_disable_axes()
        finally:
            try:
                # External slaves remain Busy until ownership is released.
                # Stop the masters before issuing disable; never wait for
                # native slave Busy=0 while the source is still external.
                rig.stop_all(retry=True)
                rig.wait_configuration(lambda: all(
                    rig.get(a, '-Busy') == 0 and abs(rig.get(a, '-VelAct')) < .005
                    for a in ('CENTERY', 'GAPY')) and all(
                    abs(rig.get(a, '-VelAct')) < .005 for a in rig.profile['physical']),
                    'master and physical standstill before releasing ownership')
                for a in ('CENTERY', 'GAPY'):
                    rig.client.put(rig.prefix+a+'-EnaCmd', 0)
                rig.wait_configuration(self.group_released, 'MASTER released during cleanup')
            finally:
                try:
                    for number, value in saved.items():
                        rig.text_command(f'Cfg.SetAxisAutoDisableAfterTime({number},{value:g})')
                finally:
                    rig.close_text_commands(transport)
