"""Hardware motion, controlled stall recovery and opt-in limit homing checks."""
import time
import unittest
from .lifecycle import LifecycleTests, NAMES as LIFECYCLE_NAMES
from contextlib import ExitStack, contextmanager
from .command_burst import CommandBurstTests
from .motor_compliance import HardwareMotorTests, MOTOR_NAMES
from .homing import HomingTests, HOMING_NAMES
from .softlimits import SoftLimitModeTests, SOFT_LIMIT_NAMES
from .pv_rates import PVRateTests
from slit_recovery import concurrent_physical_moves, motor_idle, idle_disable_cycles
from slit_recovery import StallCases, CoupledStopCases, STALL_NAMES, COUPLED_STOP_NAMES, stall_alarm, stop_blade_during_virtual
from slit_pvt import PVTInterruptions, PVT_INTERRUPTION_NAMES, run_interrupted_profile
from slit_virtual_motion import VIRTUAL_AXES, VIRTUAL_MOTION_NAMES, VirtualMotionCases


class StatusTests(unittest.TestCase):
    def test_ethercat_slave_status(self):
        # Read the published values without processing the records. A forced
        # read would hide an I/O interrupt missed during EtherCAT startup.
        self.assertEqual(self.rig.read('m0-LinkUp'), 1, 'm0-LinkUp')
        for station in (0, 5, 9, 12, 14, 25) + ((19,) if self.rig.profile['schema'] == 2 else ()):
            base = f'm0s{station:03d}-'
            status = int(self.rig.read(base + 'Stat'))
            self.assertEqual(status & 0x3f, 0x23,
                             f'{base}Stat = 0x{status:x}; expected online, operational and AL state OP')
            for field in ('Online', 'Operational', 'Alstate-Op'):
                pv = base + field
                self.assertEqual(self.rig.read(pv), 1, pv)

    def test_idle_status_and_kinematics(self):
        self.assertTrue(self.rig.healthy())
        self.assertTrue(self.rig.idle())
        self.rig.kinematics()


class MotorCurrentTests(unittest.TestCase):
    def test_el7031_motor_current_readback(self):
        self.rig.require_disabled_for_reference()
        # Use the component values from the fixture, independently of the upload.
        settings = (
                (12, 'MotorCurrent', '0x8010:01', 'U16', 1000),
                (12, 'StandbyCurrent', '0x8010:02', 'U16', 500),
                (12, 'SpeedRange', '0x8012:05', 'U8', 1),
                (9, 'BissCrcPolynomial', '0x8008:11', 'U32', 67))
        if self.rig.profile['schema'] == 2:
            settings += ((19, 'MotorCurrent', '0x8011:34', 'U32', 1000),
                         (19, 'StandbyRatio', '0x8010:72', 'U16', 500))
        for slave, name, address, datatype, expected in settings:
            self.check_sdo(slave, name, address, datatype, expected)

    def check_sdo(self, slave, name, address, datatype, expected):
        rig = self.rig
        base = f'm0s{slave:03d}-SDO-{name}-'
        label = f'slave {slave} {name} ({address}, {datatype})'

        def refresh(field):
            rig.client.put(rig.prefix + base + field + '.PROC', 1)
            if rig.read(base + field + '.SEVR'):
                raise AssertionError(base + field + ' record alarm')
            return rig.read(base + field)

        self.assertEqual(refresh('Bsy'), 0, label + ' SDO already active')
        rig.client.put(rig.prefix + base + 'RdCmd', 1)
        self.assertEqual(rig.read(base + 'RdCmd.SEVR'), 0, label + ' SDO read request failed')
        # Process the busy record on demand. A short transfer can complete
        # between polls, and a CA get alone could return its cached idle value.
        rig.wait(lambda: refresh('Bsy') == 0, label + ' SDO upload completes', 5)
        error = int(refresh('ErrId'))
        self.assertEqual(error, 0, f'{label} SDO upload failed with 0x{error:x}')
        actual = refresh('Val-RB')
        rig.trace.append({'action': 'startup SDO readback', 'setting': name,
                          'slave': slave, 'address': address, 'datatype': datatype,
                          'expected': expected, 'actual': actual})
        self.assertEqual(actual, expected, label + ' startup readback')


class MotionTests(unittest.TestCase):
    def round_trip(self, axis):
        origin, step = self.rig.origins[axis], self.rig.profile['step']
        for target in (origin+step, origin-step, origin):
            self.rig.move(axis, target)

    def test_physical_lo_both_directions(self): self.round_trip('TR_LO')
    def test_physical_hi_both_directions(self): self.round_trip('TR_HI')

    def test_repeated_motor_targets(self):
        axis = 'TR_LO'
        origin, step = self.rig.origins[axis], self.rig.profile['step']
        complete = self.rig.start(axis, origin+step)
        # Keep the original completion request. Extra put-notify requests on
        # an active motor can queue behind it; the burst must use ordinary puts.
        for _ in range(3): self.rig.put(axis, '.VAL', origin+step, notify=False)
        self.rig.finish(axis, origin+step, complete)
        self.rig.move(axis, origin)

    def test_motor_stop_during_move(self):
        axis = 'TR_LO'
        origin, step = self.rig.origins[axis], self.rig.profile['step']
        self.rig.start(axis, origin+step)
        self.rig.wait(lambda: self.rig.get(axis, '-EnaAct') == 1
                      and abs(self.rig.get(axis, '-VelAct')) > min(.005, self.rig.profile['velocity']/10)
                      and abs(self.rig.get(axis, '-PosAct')-origin) > self.rig.profile['tolerance']/2,
                      'physical movement before STOP')
        self.rig.put(axis, '.STOP', 1)
        self.rig.wait(self.rig.idle, 'STOP completes')
        stopped = self.rig.get(axis, '-PosAct')
        self.assertGreater(abs(stopped-origin-step), self.rig.profile['tolerance'],
                           'STOP must halt the move before its destination')
        deadline = time.monotonic()+.5
        while time.monotonic() < deadline:
            self.rig.healthy()
            self.assertTrue(self.rig.idle())
            self.assertAlmostEqual(self.rig.get(axis, '-PosAct'), stopped,
                                   delta=self.rig.profile['tolerance'])
            time.sleep(.02)
        self.rig.move(axis, origin)


class DmovLifecycleTests(unittest.TestCase):
    """Require the complete motor Done/Moving transition on real motion."""

    def motor_lifecycle(self, axis):
        rig = self.rig
        origin, target = rig.origins[axis], rig.origins[axis] + rig.profile['step']
        complete = rig.start(axis, target)
        rig.wait(lambda: rig.get(axis, '-Busy') == 1
                 and rig.get(axis, '.DMOV') == 0
                 and rig.get(axis, '.MOVN') == 1,
                 axis+' motor move exposes Busy=1, DMOV=0 and MOVN=1')
        if complete is not None and complete.is_set():
            raise AssertionError(axis+': put-notify completed while DMOV was still low')
        rig.finish(axis, target, complete)
        rig.move(axis, origin)

    def test_motor_and_native_dmov_lifecycle(self):
        # Motor-record commands cover one physical and one virtual axis.
        self.motor_lifecycle('TR_LO')
        self.motor_lifecycle('CENTERY')

        # Exercise the native path on a physical axis in this lifecycle test.
        axis = 'TR_HI'
        origin, target = self.rig.origins[axis], self.rig.origins[axis] + self.rig.profile['step']
        with self.rig.native_configuration(axis):
            self.rig.native_move(axis, target, target, require_motor_flags=True)
            self.rig.native_move(axis, origin, origin, require_motor_flags=True)


    def test_repeated_short_motor_moves(self):
        rig = self.rig
        axis = 'TR_LO'
        origin = rig.origins[axis]
        step = min(.1, rig.profile['step'])
        if step <= 2 * rig.profile['tolerance']:
            self.skipTest('short move must exceed twice the position tolerance')
        for index, target in enumerate((origin + step, origin) * 4, start=1):
            with self.subTest(move=index, target=target):
                # A fast move may finish between polls. finish still requires
                # the callback, target checks and all axes idle.
                complete = rig.start(axis, target, require_busy=False)
                self.assertIsNotNone(complete, 'motor write must provide a completion callback')
                rig.finish(axis, target, complete)

    def test_motor_lo_idle_stop_disable_cycles_and_recovery(self):
        rig, axis = self.rig, 'TR_LO'
        with rig.native_configuration(axis):
            origin = idle_disable_cycles(
                rig, axis, lambda value: rig.native_put(axis, '-EnaCmd', value),
                lambda: rig.put(axis, '.STOP', 1), rig.wait,
                tolerance=rig.profile['tolerance'])
            # No SYNC or RESET between the terminal-state check and fresh move.
            rig.move(axis, origin + min(.1, rig.profile['step']))
            rig.move(axis, origin)

    def test_motor_hi_idle_stop_disable_cycles_and_recovery(self):
        rig, axis = self.rig, 'TR_HI'
        with rig.native_configuration(axis):
            origin = idle_disable_cycles(
                rig, axis, lambda value: rig.native_put(axis, '-EnaCmd', value),
                lambda: rig.put(axis, '.STOP', 1), rig.wait,
                tolerance=rig.profile['tolerance'])
            rig.move(axis, origin + min(.1, rig.profile['step']))
            rig.move(axis, origin)

    def interrupted_motor_lifecycle(self, disable):
        rig = self.rig
        axis = 'TR_LO'
        origin = rig.origins[axis]
        target = origin + rig.profile['step']
        with rig.native_configuration(axis):
            rig.sync_motor(axis)
            complete = rig.start(axis, target, require_busy=disable)
            self.assertIsNotNone(complete, 'motor write must provide completion callback')
            if disable:
                rig.wait(lambda: rig.get(axis, '-EnaAct') == 1
                         and rig.get(axis, '-Busy') == 1
                         and rig.get(axis, '.DMOV') == 0
                         and abs(rig.get(axis, '-PosAct')-origin) > rig.profile['tolerance']/2,
                         'active motor motion before disable')
                self.assertFalse(complete.is_set())
                rig.native_put(axis, '-EnaCmd', 0)
            else:
                # Ordinary STOP put, without waiting for a busy observation.
                rig.put(axis, '.STOP', 1)
            rig.wait(lambda: complete.is_set() and motor_idle(rig, (axis,))
                     and (not disable or rig.get(axis, '-EnaAct') == 0),
                     'interrupted motor command completes all terminal flags and callback')
            stopped = rig.get(axis, '-PosAct')
            self.assertGreater(abs(stopped-target), rig.profile['tolerance'],
                               'interruption must prevent arrival at original target')
            end = time.monotonic()+.6
            while time.monotonic() < end:
                rig.healthy()
                self.assertTrue(motor_idle(rig, (axis,)), 'terminal motor flags must stay stable')
                self.assertTrue(complete.is_set())
                if disable:
                    self.assertEqual(rig.get(axis, '-EnaAct'), 0)
                self.assertAlmostEqual(rig.get(axis, '-PosAct'), stopped,
                                       delta=rig.profile['tolerance'])
                time.sleep(.02)
            rig.sync_motor(axis)
            # Interruption may occur only a few microns from the origin.
            # Always prove a new, observable movement before returning.
            # Use the opposite side of the already preflighted test envelope.
            recovery = origin - rig.profile['step']/2
            rig.validate_target(axis, recovery)
            self.assertGreater(abs(recovery-rig.get(axis, '-PosAct')),
                               2*rig.profile['tolerance'])
            rig.trace.append({'action': 'interrupted motor recovery',
                              'axis': axis, 'disable': disable,
                              'origin': origin, 'interrupted_position': stopped,
                              'recovery_target': recovery,
                              'snapshot': rig.snapshot()})
            rig.move(axis, recovery)
            rig.move(axis, origin)

    def test_motor_lo_disable_completes_and_recovers(self):
        self.interrupted_motor_lifecycle(disable=True)

    def test_motor_lo_immediate_stop_completes_and_recovers(self):
        self.interrupted_motor_lifecycle(disable=False)


class VirtualTests(VirtualMotionCases, MotionTests):
    def test_center_both_directions(self): self.round_trip('CENTERY')
    def test_gap_both_directions(self): self.round_trip('GAPY')

    @property
    def virtual_step(self):
        return self.rig.profile['step'] / 2

    @property
    def dual_virtual_step(self):
        # Center and half-gap add on one blade. Keep that excursion below
        # the center-only test excursion, with room for the hardware switch.
        return self.virtual_step / 2

    @property
    def virtual_velocity(self):
        # A blade can see center velocity plus half the gap velocity.
        return self.rig.profile['velocity'] / 1.5

    @property
    def virtual_tolerance(self):
        return self.rig.profile['tolerance']

    @contextmanager
    def virtual_motion_session(self, axes, native):
        rig = self.rig
        with ExitStack() as session:
            session.callback(rig.stop_and_disable_axes)
            rig.stop_and_disable_axes()
            rig.healthy()
            for axis in axes:
                rig.sync_motor(axis)
                if native:
                    session.enter_context(rig.native_configuration(axis))
                else:
                    if axis not in rig.saved_velocity:
                        rig.saved_velocity[axis] = rig.get(axis, '.VELO')
                    rig.put(axis, '.VELO', self.virtual_velocity)
            yield
            if native:
                for axis in axes:
                    rig.sync_motor(axis)

    def validate_virtual_blades(self, center, gap):
        self.rig.validate_target('TR_LO', center-gap/2)
        self.rig.validate_target('TR_HI', center+gap/2)

    def validate_virtual_target(self, axis, target):
        self.rig.validate_target(axis, target)

    def virtual_native_put(self, axis, field, value, expected=None):
        self.rig.native_put(axis, field, value, expected)

    def send_virtual_motor_target(self, axis, position):
        return self.rig.put(axis, '.VAL', self.virtual_motor_position(axis, position))

    def virtual_motor_position(self, axis, position):
        return self.rig.user_position(axis, position)


class EncoderPowerTests(unittest.TestCase):
    def test_real_encoder_sleep_wake_and_backup(self):
        rig = self.rig
        cfg = rig.profile['encoder_power']
        axis, enc = cfg['axis'], cfg['encoder']
        stem = f'-Enc0{enc}'
        self.assertEqual(rig.get(axis, '-EncMode-RB'), 0, 'select Startup configuration before this group')
        self.assertEqual(rig.get(axis, rig.encoder_force_suffix(True)), 0, 'release Force ON before this group')
        self.assertEqual(rig.get(axis, stem+'-PwrEnable-RB'), 1)
        self.assertEqual(rig.get(axis, stem+'-Absolute'), 1)
        self.assertEqual(rig.get(axis, '-Enc01-Absolute'), 0)
        origin, step = rig.origins[axis], rig.profile['step']
        rig.move(axis, origin+step)
        rig.wait(lambda: rig.get(axis, stem+'-PwrState') == 1
                 and rig.get(axis, '-SetEncIdCmd-RB') == cfg['backup']
                 and rig.get(axis, '-Enc01-Ready') == 1
                 and rig.get(axis, stem+'-PwrOn') == 0,
                 'settled move powers down BiSS and selects tracking encoder', cfg['timeout'])
        complete = rig.start(axis, origin)
        rig.wait(lambda: rig.get(axis, stem+'-PwrState') == 3
                 and rig.get(axis, stem+'-Ready') == 1
                 and rig.get(axis, '-SetEncIdCmd-RB') == enc,
                 'real encoder powers up, becomes ready and is selected', cfg['timeout'])
        rig.finish(axis, origin, complete)


class NativeTests(unittest.TestCase):
    def exercise(self, axis, on_write=False, auto_enable=False):
        rig, origin, step = self.rig, self.rig.origins[axis], self.rig.profile['step']
        with rig.native_configuration(axis):
            if on_write:
                rig.native_put(axis, '-MtnCmd', 3)
                rig.native_put(axis, '-MtnCmdData', 0)
                rig.native_put(axis, '-TgtVelCmd', rig.profile['velocity'])
                before = rig.get(axis, '-PosAct')
                rig.native_put(axis, '-TgtPosCmd', origin+step)
                rig.holds_position(axis, before)
                rig.set_auto_execute(axis, 1)
                rig.holds_position(axis, before)
            if auto_enable:
                number = rig.profile['axes'][axis]
                self.assertEqual(rig.text_command(f'GetAxisEnableAutoEnable({number})', query=True), 1)
                rig.disable_axis(axis)
            rig.native_move(axis, origin+step, origin+step, on_write=on_write)
            if auto_enable: self.assertEqual(rig.get(axis, '-EnaAct'), 1)
            rig.native_move(axis, origin-step, origin-step, on_write=on_write)
            # Identical relative target writes must each execute a fresh move.
            rig.native_move(axis, step, origin, command=2, on_write=on_write)
            rig.native_move(axis, step, origin+step, command=2, on_write=on_write)
            rig.native_move(axis, origin, origin, on_write=on_write)

    def test_native_lo_absolute_and_relative(self): self.exercise('TR_LO')
    def test_native_hi_absolute_and_relative(self): self.exercise('TR_HI')
    def test_target_write_lo_absolute_and_repeated_relative(self): self.exercise('TR_LO', on_write=True)
    def test_target_write_hi_absolute_and_repeated_relative(self): self.exercise('TR_HI', on_write=True)
    def test_target_write_lo_auto_enable(self): self.exercise('TR_LO', on_write=True, auto_enable=True)
    def test_target_write_hi_auto_enable(self): self.exercise('TR_HI', on_write=True, auto_enable=True)


class MotorCoordinateTests(unittest.TestCase):
    def exercise(self, axis):
        rig, origin, step = self.rig, self.rig.origins[axis], self.rig.profile['step']
        with rig.motor_coordinates(axis) as saved:
            for direction, offset in ((0, step/2), (1, -step/2)):
                rig.select_motor_coordinates(axis, direction, offset)
                for dial in (origin+step, origin-step, origin):
                    rig.move(axis, dial)
                    self.assertAlmostEqual(rig.get(axis, '.DVAL'), dial, delta=rig.profile['tolerance'])
                    self.assertAlmostEqual(rig.get(axis, '.RBV'), offset+(-1 if direction else 1)*dial,
                                           delta=rig.profile['tolerance'])
                    for field in ('-CfgDLLM-RB', '-CfgDHLM-RB'):
                        self.assertAlmostEqual(rig.get(axis, field), saved[field], delta=1e-6)

    def test_motor_lo_offset_and_direction(self): self.exercise('TR_LO')
    def test_motor_hi_offset_and_direction(self): self.exercise('TR_HI')


class PVTTests(PVTInterruptions, unittest.TestCase):
    def exercise(self, axis, triggers=False):
        from slit_pvt import run_profile
        self.rig.touched.add(axis)
        run_profile(self.rig, axis, self.rig.profile['step']/2,
                    self.rig.profile['velocity'], self.rig.validate_target, triggers=triggers)

    def interrupt_profile(self, axis, method, phase):
        self.rig.touched.add(axis)
        run_interrupted_profile(self.rig, axis, self.rig.profile['step']/2,
                                self.rig.profile['velocity'], self.rig.validate_target, method, phase)

    def test_pvt_lo_round_trip(self): self.exercise('TR_LO')
    def test_pvt_hi_round_trip(self): self.exercise('TR_HI')
    def test_pvt_lo_triggers(self): self.exercise('TR_LO', triggers=True)
    def test_pvt_hi_triggers(self): self.exercise('TR_HI', triggers=True)


class BrakeTests(unittest.TestCase):
    def applied(self, axis):
        self.rig.wait(lambda: self.rig.brake(axis) == 0
                      and not self.rig.drive_enable_commanded(axis)
                      and self.rig.get(axis, '-EnaAct') == 0,
                      axis+' brake applied and amplifier disabled')

    def release_and_apply(self, axis):
        rig = self.rig
        with rig.native_configuration(axis):
            self.applied(axis)
            before = rig.get(axis, '-PosAct')
            rig.client.put(rig.prefix+axis+'-EnaCmd', 1, wait=False, notify=False)
            rig.wait(lambda: rig.drive_enable_commanded(axis) and rig.brake(axis) == 0,
                     axis+' amplifier on before delayed brake release')
            self.assertAlmostEqual(rig.get(axis, '-PosAct'), before, delta=rig.profile['tolerance'])
            rig.trace.append({'action': 'brake opening phase', 'axis': axis})
            rig.wait(lambda: rig.brake(axis) == 1 and rig.get(axis, '-EnaAct') == 1,
                     axis+' brake released after opening delay')
            rig.holds_position(axis, before)
            rig.client.put(rig.prefix+axis+'-EnaCmd', 0, wait=False, notify=False)
            rig.wait(lambda: rig.brake(axis) == 0 and rig.drive_enable_commanded(axis),
                     axis+' brake applied before amplifier disable')
            rig.trace.append({'action': 'brake closing phase', 'axis': axis})
            self.applied(axis)
            rig.holds_position(axis, before)

    def motion(self, axis, stop=False):
        rig, origin = self.rig, self.rig.origins[axis]
        with rig.native_configuration(axis):
            self.applied(axis)
            target = origin+rig.profile['step']
            complete = rig.start(axis, target)
            def moving():
                velocity = abs(rig.get(axis, '-VelAct'))
                if velocity > .005:
                    self.assertEqual(rig.brake(axis), 1, axis+': brake applied during movement')
                return (rig.get(axis, '-Busy') == 1 and velocity > .005
                        and abs(rig.get(axis, '-PosAct')-origin) > rig.profile['tolerance'])
            rig.wait(moving, axis+' actual movement with brake released')
            if stop: rig.put(axis, '.STOP', 1)
            def stopped():
                # Busy includes encoder/drive power-up, so test the brake while
                # the axis actually moves, including STOP deceleration.
                if abs(rig.get(axis, '-VelAct')) > .005:
                    self.assertEqual(rig.brake(axis), 1, axis+': brake applied during movement')
                    self.assertEqual(rig.drive_enable_commanded(axis), 1)
                return rig.idle()
            rig.wait(stopped, axis+' movement stops with brake released')
            if stop:
                position = rig.get(axis, '-PosAct')
                self.assertGreater(abs(position-target), rig.profile['tolerance'])
                rig.settle_after_stop(axis, position)
                rig.holds_position(axis, position, context='post-STOP hold')
            else:
                rig.finish(axis, target, complete)
            self.applied(axis)  # Normal drive auto-disable must apply the brake.
            rig.trace.append({'action': 'brake applied after STOP' if stop else 'brake applied after move',
                              'axis': axis, 'snapshot': rig.snapshot()})
            # Return normally, also checking release throughout the return move.
            complete = rig.start(axis, origin)
            rig.wait(stopped, axis+' return movement stops with brake released')
            rig.finish(axis, origin, complete)
            self.applied(axis)

    def test_brake_lo_release_and_application(self): self.release_and_apply('TR_LO')
    def test_brake_hi_release_and_application(self): self.release_and_apply('TR_HI')
    def test_brake_lo_motion_and_auto_disable(self): self.motion('TR_LO')
    def test_brake_hi_motion_and_auto_disable(self): self.motion('TR_HI')
    def test_brake_lo_stop_and_auto_disable(self): self.motion('TR_LO', stop=True)
    def test_brake_hi_stop_and_auto_disable(self): self.motion('TR_HI', stop=True)


class StallTests(StallCases, unittest.TestCase):
    def exercise_stall(self, axis, trigger):
        with self.rig.native_configuration(axis):
            stall_alarm(self.rig, axis, trigger, self.rig.profile['step'],
                        self.rig.profile['velocity'], self.rig.validate_target)


class CoupledStopTests(CoupledStopCases, unittest.TestCase):
    def exercise_coupled_stop(self, master, blade, interface):
        stop_blade_during_virtual(self.rig, master, blade, interface,
                                  self.rig.profile['step'], self.rig.validate_target)


class ConcurrentTests(unittest.TestCase):
    def exercise(self, primary, secondary):
        concurrent_physical_moves(self.rig, primary, secondary, self.rig.profile['step'],
                                  self.rig.profile['velocity'], self.rig.validate_target)

    def test_lo_moves_while_hi_is_nudged(self): self.exercise('TR_LO', 'TR_HI')
    def test_hi_moves_while_lo_is_nudged(self): self.exercise('TR_HI', 'TR_LO')


from slit_sequence import SequenceTests, NAMES as SEQUENCE_NAMES

GROUPS = {
    'sequence': (SequenceTests, SEQUENCE_NAMES),
    'lifecycle': (LifecycleTests, LIFECYCLE_NAMES),
    'status': (StatusTests, ('test_ethercat_slave_status', 'test_idle_status_and_kinematics')),
    'pv_rates': (PVRateTests, ('test_pv_update_rates_idle', 'test_pv_update_rates_moving_synced_limits')),
    'motor_current': (MotorCurrentTests, ('test_el7031_motor_current_readback',)),
    'command_burst': (CommandBurstTests, ('test_all_axes_command_burst_recovers',)),
    'softlimits': (SoftLimitModeTests, SOFT_LIMIT_NAMES),
    'homing': (HomingTests, HOMING_NAMES),
    'motion': (MotionTests, ('test_physical_lo_both_directions', 'test_physical_hi_both_directions',
                            'test_repeated_motor_targets', 'test_motor_stop_during_move')),
    'dmov': (DmovLifecycleTests, ('test_motor_and_native_dmov_lifecycle', 'test_repeated_short_motor_moves',
                                  'test_motor_lo_disable_completes_and_recovers',
                                  'test_motor_lo_immediate_stop_completes_and_recovers',
                                  'test_motor_lo_idle_stop_disable_cycles_and_recovery',
                                  'test_motor_hi_idle_stop_disable_cycles_and_recovery')),
    'stall': (StallTests, STALL_NAMES),
    'coupled_stop': (CoupledStopTests, COUPLED_STOP_NAMES),
    'concurrent': (ConcurrentTests, ('test_lo_moves_while_hi_is_nudged', 'test_hi_moves_while_lo_is_nudged')),
    'virtual': (VirtualTests, ('test_center_both_directions', 'test_gap_both_directions') + VIRTUAL_MOTION_NAMES),
    'encoder_power': (EncoderPowerTests, ('test_real_encoder_sleep_wake_and_backup',)),
    'native': (NativeTests, ('test_native_lo_absolute_and_relative', 'test_native_hi_absolute_and_relative')),
    'target_write': (NativeTests, ('test_target_write_lo_absolute_and_repeated_relative',
                                  'test_target_write_hi_absolute_and_repeated_relative',
                                  'test_target_write_lo_auto_enable', 'test_target_write_hi_auto_enable')),
    'motor': (MotorCoordinateTests, ('test_motor_lo_offset_and_direction', 'test_motor_hi_offset_and_direction')),
    'brake': (BrakeTests, ('test_brake_lo_release_and_application', 'test_brake_hi_release_and_application',
                           'test_brake_lo_motion_and_auto_disable', 'test_brake_hi_motion_and_auto_disable',
                           'test_brake_lo_stop_and_auto_disable', 'test_brake_hi_stop_and_auto_disable')),
    'pvt': (PVTTests, ('test_pvt_lo_round_trip', 'test_pvt_hi_round_trip',
                       'test_pvt_lo_triggers', 'test_pvt_hi_triggers')+PVT_INTERRUPTION_NAMES),
}


class NoMasterSlaveTests(unittest.TestCase):
    """Physical-only repeats with state-machine management explicitly disabled."""


def standalone_method(cls, original):
    def exercise(self):
        with self.rig.without_state_machine(self.motion_axes[0]):
            # Reuse the same assertions and motion sequence in both modes.
            case = cls(original)
            case.rig = self.rig
            getattr(case, original)()
    exercise.__name__ = 'test_no_sm_'+original[len('test_'):]
    return exercise


standalone_names = []
for group in ('motion', 'native', 'target_write', 'motor', 'encoder_power', 'brake', 'pvt', 'stall'):
    cls, names = GROUPS[group]
    for original in names:
        method = standalone_method(cls, original)
        setattr(NoMasterSlaveTests, method.__name__, method)
        standalone_names.append(method.__name__)
GROUPS['no_sm'] = (NoMasterSlaveTests, tuple(standalone_names))
GROUPS['motor_compliance'] = (HardwareMotorTests, MOTOR_NAMES)


def make_suite(rig, groups, patterns=()):
    tests = []
    for group in groups:
        cls, names = GROUPS[group]
        for name in names:
            test = cls(name)
            if patterns and not any(pattern in test.id() for pattern in patterns): continue
            original = name.replace('test_no_sm_', 'test_', 1) if group == 'no_sm' else name
            test.motion_axes = {
                'test_physical_lo_both_directions': ('TR_LO',),
                'test_physical_hi_both_directions': ('TR_HI',),
                'test_repeated_motor_targets': ('TR_LO',),
                'test_motor_stop_during_move': ('TR_LO',),
                'test_center_both_directions': ('CENTERY',),
                'test_gap_both_directions': ('GAPY',),
                'test_real_encoder_sleep_wake_and_backup': ((rig.profile['encoder_power']['axis'],) if rig else ('TR_LO', 'TR_HI')),
            }.get(original, ('TR_LO',) if '_lo_' in name else ('TR_HI',) if '_hi_' in name else ())
            if group == 'lifecycle': test.motion_axes = ('TR_LO', 'TR_HI', 'CENTERY', 'GAPY')
            if group == 'motor_compliance': test.motion_axes = ('TR_LO', 'TR_HI', 'CENTERY', 'GAPY')
            if group == 'concurrent': test.motion_axes = ('TR_LO', 'TR_HI')
            if group == 'virtual' and name in VIRTUAL_MOTION_NAMES: test.motion_axes = VIRTUAL_AXES
            if group == 'command_burst': test.motion_axes = ('TR_LO', 'TR_HI', 'CENTERY', 'GAPY')
            if group == 'dmov':
                test.motion_axes = ((('TR_HI',) if '_hi_' in name else ('TR_LO',)) if name != 'test_motor_and_native_dmov_lifecycle'
                                    else ('TR_LO', 'TR_HI', 'CENTERY'))
            if name == 'test_pv_update_rates_moving_synced_limits':
                test.motion_axes = ('TR_LO', 'TR_HI')
            if group == 'homing': test.motion_axes = ('TR_HI',)
            if group == 'coupled_stop':
                test.motion_axes = ('CENTERY',) if original.startswith('test_center') else ('GAPY',)
            test.rig = rig
            tests.append(test)
    return unittest.TestSuite(tests)
