"""Shared bounded asyn profile-move exercise for the separate slit runners."""
import math
import time
from slit_motion_checks import observe_motion

TRIGGER_READBACK = "m0s005-BO05-RB"


def profile_geometry(origin, amplitude, velocity, acceleration):
    """Match ECMC's fixed-time averaged-slope cubics, including their extrema."""
    if not all(math.isfinite(v) for v in (origin, amplitude, velocity, acceleration)):
        raise ValueError('finite PVT geometry required')
    if min(amplitude, velocity, acceleration) <= 0: raise ValueError('positive PVT settings required')
    dt = max(1., 3*amplitude/velocity, math.sqrt(12*amplitude/acceleration))
    positions = [origin, origin, origin+amplitude, origin-amplitude, origin, origin]
    slopes = [(b-a)/dt for a, b in zip(positions, positions[1:])]
    velocities = [slopes[0]]+[(a+b)/2 for a, b in zip(slopes, slopes[1:])]+[slopes[-1]]
    extrema, peak_velocity, peak_acceleration = list(positions), 0., 0.
    for x0, x1, v0, v1 in zip(positions, positions[1:], velocities, velocities[1:]):
        a, b, c = 2*x0-2*x1+(v0+v1)*dt, -3*x0+3*x1-(2*v0+v1)*dt, v0*dt
        roots = []
        if abs(a) > 1e-14:
            discriminant = 4*b*b-12*a*c
            if discriminant >= 0:
                roots = [(-2*b+sign*math.sqrt(discriminant))/(6*a) for sign in (-1, 1)]
        elif abs(b) > 1e-14: roots = [-c/(2*b)]
        for u in roots:
            if 0 < u < 1: extrema.append(((a*u+b)*u+c)*u+x0)
        candidates = [0., 1.]+([-b/(3*a)] if abs(a) > 1e-14 and 0 < -b/(3*a) < 1 else [])
        peak_velocity = max(peak_velocity, *(abs((3*a*u*u+2*b*u+c)/dt) for u in candidates))
        peak_acceleration = max(peak_acceleration, abs(2*b/dt**2), abs((6*a+2*b)/dt**2))
    if peak_velocity > velocity*(1+1e-9) or peak_acceleration > acceleration*(1+1e-9):
        raise ValueError('PVT cubic exceeds requested velocity/acceleration bound')
    return dict(positions=positions, interval=dt, extrema=extrema,
                peak_velocity=peak_velocity, peak_acceleration=peak_acceleration,
                duration=dt*(len(positions)-1)+2.)


def array_value(client, name):
    value = client.pv(name).get(use_monitor=False, timeout=client.timeout)
    if value is None: return []
    values = list(value)
    if not all(math.isfinite(v) for v in values): raise AssertionError('non-finite PVT array: '+name)
    return values


def check_profile_support(client, prefix, axes):
    """Read-only capability check before either runner performs setup writes."""
    try:
        if client.get(prefix+'PVT-MaxSize') < 6:
            raise RuntimeError('PVT buffers require at least six points')
        if client.get(prefix+'PVT-ExecuteState') != 0:
            raise RuntimeError('PVT controller already executing')
        for axis in axes: client.get(prefix+axis+'-PVT-UseAxis')
        client.get(prefix+'PVT-SftTrg')
        if client.get(prefix+TRIGGER_READBACK) != 0:
            raise RuntimeError('PVT trigger output must be low before testing')
    except Exception as error:
        raise RuntimeError('PVT preflight failed: deploy the updated slit axis YAML and restart the IOC; '+str(error)) from error


def _run_profile(rig, axis, amplitude, velocity, validate, triggers=False, interruption=None):
    """Build/execute/read back one physical-axis profile; restore its controls."""
    axes = list(rig.profile['axes'])
    prefix, client = rig.prefix, rig.client
    origin = rig.get(axis, '-PosAct')
    tolerance = rig.profile.get('tolerance', .015)
    geometry = profile_geometry(origin, amplitude, velocity, rig.get(axis, '.ACCS'))
    for point in geometry['extrema']: validate(axis, point)
    if client.get(prefix+'PVT-ExecuteState') != 0: raise RuntimeError('PVT controller already executing')
    for name in axes:
        if rig.get(name, '.DIR') != 0 or rig.get(name, '.OFF') != 0:
            raise RuntimeError('PVT case requires original DIR/OFF coordinates')
    if rig.get(axis, '-AutoExecuteOnTargetPos-RB') != 0:
        raise RuntimeError('PVT case requires execute-on-target-write disabled')
    if client.get(prefix+'PVT-MaxSize') < len(geometry['positions']):
        raise RuntimeError('PVT buffers too small; restart with updated IOC YAML')
    scalar_keys = ('NumPoints', 'NumPulses', 'StartPulses', 'EndPulses', 'TimeMode',
                   'FixedTime', 'Acceleration', 'MoveMode')
    saved = {prefix+'PVT-'+key: client.get(prefix+'PVT-'+key) for key in scalar_keys}
    saved.update({prefix+name+'-PVT-UseAxis': rig.get(name, '-PVT-UseAxis') for name in axes})
    arrays = {prefix+name+'-PVT-Positions': array_value(client, prefix+name+'-PVT-Positions') for name in axes}
    arrays[prefix+'PVT-Times'] = array_value(client, prefix+'PVT-Times')
    native = {field: rig.get(axis, field) for field in ('-MtnCmd', '-MtnCmdData', '-TgtVelCmd', '-TgtPosCmd')}
    expected_pulses = 3 if triggers else 0
    pulse_counts = []
    output_levels = [0]
    output_edges = []
    if client.get(prefix+TRIGGER_READBACK) != 0:
        raise RuntimeError('PVT trigger output is not low before execution')
    successful = False
    lows, highs = origin, origin
    verdict = {}
    interrupted = None
    try:
        for name in axes:
            client.put(prefix+name+'-PVT-UseAxis', int(name == axis))
            flat = [rig.get(name, '-PosAct')]*len(geometry['positions'])
            client.put(prefix+name+'-PVT-Positions', geometry['positions'] if name == axis else flat)
        for key, value in (('NumPoints', len(geometry['positions'])), ('NumPulses', expected_pulses),
                           ('StartPulses', 3 if triggers else 1),
                           ('EndPulses', 5 if triggers else len(geometry['positions'])),
                           ('TimeMode', 0), ('FixedTime', geometry['interval']),
                           ('Acceleration', 1.), ('MoveMode', 0)):
            client.put(prefix+'PVT-'+key, value)
        client.put(prefix+'PVT-Times', [geometry['interval']]*len(geometry['positions']))
        rig.wait(lambda: client.get(prefix+'PVT-BuildStatus') == 0, 'PVT new data invalidates previous build', 5)
        client.put(prefix+'PVT-Build', 1)
        rig.wait(lambda: client.get(prefix+'PVT-BuildState') == 0
                 and client.get(prefix+'PVT-BuildStatus') == 1, 'PVT build succeeds', 10)
        if client.get(prefix+'PVT-Build.SEVR'): raise AssertionError('PVT build record alarm')
        client.put(prefix+axis+'-EnaCmd', 1)
        rig.wait(lambda: rig.get(axis, '-EnaAct') == 1, axis+' enabled before profile', 10)
        client.put(prefix+'PVT-Execute', 1, wait=False, notify=False)
        rig.wait(lambda: client.get(prefix+'PVT-ExecuteState') in (1, 2, 3), 'PVT execution becomes active', 5)
        # Read the input record once: its I/O Intr callbacks normally publish
        # pulse increments, and a previous run's count may still be cached.
        client.put(prefix+'PVT-SftTrg.PROC', 1)
        rig.wait(lambda: client.get(prefix+'PVT-SftTrg') == 0, 'PVT trigger counter resets before first pulse', 5)
        def finished():
            nonlocal lows, highs, interrupted
            for name in axes:
                if rig.get(name, '-ErrId'): raise AssertionError(name+': controller fault during PVT')
            count = client.get(prefix+'PVT-SftTrg')
            if count != int(count) or not 0 <= count <= expected_pulses:
                raise AssertionError('PVT unexpected software trigger count: '+str(count))
            if pulse_counts and count < pulse_counts[-1]:
                raise AssertionError('PVT trigger counter decreased during execution')
            if not pulse_counts or count != pulse_counts[-1]: pulse_counts.append(count)
            level = client.get(prefix+TRIGGER_READBACK)
            if level not in (0, 1): raise AssertionError('PVT invalid trigger output level')
            if not triggers and level: raise AssertionError('PVT output pulsed with triggers disabled')
            if level != output_levels[-1]:
                output_levels.append(level)
                output_edges.append({'level': level, 'count': count, 'time': time.monotonic()})
            position = rig.get(axis, '-PosAct')
            lows, highs = min(lows, position), max(highs, position)
            validate(axis, position)
            state, status = client.get(prefix+'PVT-ExecuteState'), client.get(prefix+'PVT-ExecuteStatus')
            if interruption is not None:
                method, phase = interruption
                ready = (count == 0 and level == 0) if phase == 'before_first_pulse' else (level == 1 and count > 0 and abs(position-origin) > 2*tolerance)
                if state in (1, 2, 3) and rig.get(axis, '-Busy') and ready:
                    interrupted = interrupt_and_verify(rig, axis, method, phase, geometry, validate)
                    return True
            if status in (2, 3, 4): raise AssertionError('PVT execution failed/aborted/timed out: '+str(status))
            if rig.get(axis, '.LVIO') or rig.get(axis, '.SEVR'):
                raise AssertionError(axis+': motor limit violation/alarm during PVT')
            verdict.update(state=state, status=status, minimum=lows, maximum=highs,
                           point=client.get(prefix+'PVT-CurrentPoint'), pulses=count, expected_pulses=expected_pulses)
            return (state == 0 and status == 1 and rig.get(axis, '-Busy') == 0
                    and rig.get(axis, '.DMOV') == 1 and rig.get(axis, '.MOVN') == 0
                    and rig.get(axis, '-AtTarget') == 1 and abs(position-origin) <= tolerance
                    and abs(rig.get(axis, '.RBV')-origin) <= tolerance)
        rig.wait(finished, 'PVT completes and returns to its start', geometry['duration']+15)
        if interruption is not None:
            if interrupted is None: raise AssertionError('PVT finished without reaching the requested interruption phase')
            successful = True
            return interrupted
        rig.wait(lambda: client.get(prefix+'PVT-SftTrg') == expected_pulses,
                 'PVT software trigger count matches requested pulses', 5)
        if client.get(prefix+TRIGGER_READBACK) != 0:
            raise AssertionError('PVT trigger output remains high after completion')
        if triggers and output_levels != [0, 1, 0, 1, 0, 1, 0]:
            raise AssertionError('PVT expected three output pulses, observed levels '+str(output_levels))
        if lows >= origin-amplitude/2 or highs <= origin+amplitude/2:
            raise AssertionError('PVT must physically traverse both sides of its starting coordinate')
        if client.get(prefix+'PVT-Execute.SEVR'): raise AssertionError('PVT execute record alarm')
        client.put(prefix+'PVT-Readback', 1)
        rig.wait(lambda: client.get(prefix+'PVT-ReadbackState') == 0
                 and client.get(prefix+'PVT-ReadbackStatus') == 1, 'PVT readback succeeds', 10)
        readbacks = array_value(client, prefix+axis+'-PVT-Readbacks')
        if len(readbacks) < 2: raise AssertionError('PVT returned no useful readback samples')
        if triggers:
            expected_samples = geometry['positions'][2:5]
            if len(readbacks) != expected_pulses:
                raise AssertionError(f'PVT expected {expected_pulses} pulse-latched samples, got {len(readbacks)}')
            for index, (actual, expected) in enumerate(zip(readbacks, expected_samples)):
                if abs(actual-expected) > tolerance:
                    raise AssertionError(f'PVT trigger sample {index+1}: {actual} differs from {expected}')
        rig.kinematics()
        rig.trace.append({'action': 'PVT completed', 'axis': axis, 'geometry': geometry,
                          'verdict': dict(verdict), 'trigger_counts': pulse_counts, 'output_edges': output_edges, 'readbacks': readbacks, 'snapshot': rig.snapshot()})
        successful = True
    finally:
        errors = []
        if not successful:
            rig.trace.append({'action': 'PVT failed', 'axis': axis,
                              'geometry': geometry, 'verdict': dict(verdict), 'output_edges': output_edges})
            try: client.put(prefix+'PVT-Abort', 1, wait=False, notify=False)
            except Exception as error: errors.append(str(error))
            for name in axes:
                try: client.put(prefix+name+'.STOP', 1, wait=False, notify=False)
                except Exception as error: errors.append(str(error))
        try:
            client.put(prefix+axis+'-EnaCmd', 0)
            # Restoration must also work when a controller error remains latched.
            end = time.monotonic()+10
            while rig.get(axis, '-Busy') or rig.get(axis, '-EnaAct'):
                if time.monotonic() >= end: raise RuntimeError('PVT cleanup did not reach disabled standstill')
                time.sleep(.02)
        except Exception as error: errors.append(str(error))
        try:
            end = time.monotonic()+5
            while client.get(prefix+TRIGGER_READBACK) != 0:
                if time.monotonic() >= end:
                    raise RuntimeError('PVT cleanup: trigger output did not return low')
                time.sleep(.02)
        except Exception as error: errors.append(str(error))
        for name in axes:
            try: client.put(prefix+name+'-PVT-UseAxis', 0)
            except Exception as error: errors.append(str(error))
        for name, values in arrays.items():
            if values:
                try: client.put(name, values)
                except Exception as error: errors.append(str(error))
        for name, value in saved.items():
            try: client.put(name, value)
            except Exception as error: errors.append(str(error))
        try:
            if rig.get(axis, '-AutoExecuteOnTargetPos-RB') != 0:
                raise RuntimeError('refusing PVT target restoration with execute-on-write active')
            client.put(prefix+axis+'-ExeCmd', 0)
            for field, value in native.items(): client.put(prefix+axis+field, value)
        except Exception as error: errors.append(str(error))
        if errors: raise RuntimeError('PVT cleanup: '+'; '.join(errors))


def run_profile(rig, axis, amplitude, velocity, validate, triggers=False, interruption=None):
    if interruption is not None:
        if interruption[0] not in ('abort', 'stop', 'disable') or interruption[1] not in ('before_first_pulse', 'pulse_high'):
            raise ValueError('unsupported PVT interruption')
        if not triggers: raise ValueError('interruption tests require trigger observation')
    with observe_motion(rig, axis):
        return _run_profile(rig, axis, amplitude, velocity, validate, triggers, interruption)


def interrupt_and_verify(rig, axis, method, phase, geometry, validate):
    client, prefix = rig.client, rig.prefix
    axes = list(rig.profile['axes'])
    tolerance = rig.profile.get('tolerance', .015)
    request = {'position': rig.get(axis, '-PosAct'), 'output': client.get(prefix+TRIGGER_READBACK),
               'pulses': client.get(prefix+'PVT-SftTrg')}
    if method == 'abort': command = prefix+'PVT-Abort'
    elif method == 'stop': command = prefix+axis+'.STOP'
    else: command = prefix+axis+'-EnaCmd'
    # Only the selected stop interface is sent. A fallback abort here would hide
    # a controller that ignored motor STOP or drive disable.
    acceleration = rig.get(axis, '.ACCS')
    # The fixture uses equal acceleration/deceleration. Allow half a second of
    # command/publication latency in addition to the braking-distance bound.
    travel_bound = geometry['peak_velocity']**2/(2*acceleration)+.5*geometry['peak_velocity']+3*tolerance
    stop_timeout = min(10., 2.+geometry['peak_velocity']/acceleration)
    client.put(command, 0 if method == 'disable' else 1, wait=False, notify=False)
    def standstill_blocker():
        for name in axes:
            if rig.get(name, '-ErrId'): raise AssertionError(name+': unexpected native error during PVT interruption')
        position_now = rig.get(axis, '-PosAct')
        validate(axis, position_now)
        if abs(position_now-request['position']) > travel_bound:
            raise AssertionError('PVT exceeded allowed travel after interruption request')
        for suffix in ('PVT-ExecuteState', TRIGGER_READBACK):
            value = client.get(prefix+suffix)
            if value != 0:
                return f'{suffix}={value}, expected 0'
        for name in axes:
            for suffix, expected in (('-Busy', 0), ('.DMOV', 1), ('.MOVN', 0)):
                value = rig.get(name, suffix)
                if value != expected:
                    return f'{name}{suffix}={value}, expected {expected}'
        return None
    def velocity_quiet():
        return abs(rig.get(axis, '-VelAct')) < .005
    rig.wait(lambda: standstill_blocker() is None and velocity_quiet(),
             axis+' PVT '+method+' reaches standstill and lowers trigger', stop_timeout)
    status = client.get(prefix+'PVT-ExecuteStatus')
    if status == 1: raise AssertionError('interrupted PVT was incorrectly reported as successful completion')
    if method == 'abort' and status != 3: raise AssertionError('PVT Abort did not report aborted status')
    if method == 'disable' and rig.get(axis, '-EnaAct') != 0:
        raise AssertionError('PVT disable did not disable the axis')
    controller_error = client.get(prefix+'MCU-ErrId')
    if controller_error not in (0, 0x242003):
        raise AssertionError(f'unexpected controller error after PVT interruption: {int(controller_error):#x}')
    # The native PVT controller can latch AXIS_INTERLOCK on STOP/disable.
    # Acknowledge only that known error, at standstill; never reset an unknown fault.
    if controller_error:
        client.put(prefix+'MCU-ErrRst', 1)
        rig.wait(lambda: client.get(prefix+'MCU-ErrId') == 0, 'expected PVT interlock reset', 5)
    position = rig.get(axis, '-PosAct')
    held_pulses = client.get(prefix+'PVT-SftTrg')
    hold = max(.6, min(2., geometry['interval']+.2))
    def no_replay():
        blocker = standstill_blocker()
        if blocker is not None:
            stage = 'after re-enable' if reenable else 'after interruption'
            raise AssertionError(f'{axis} PVT {method} {phase}: lost standstill {stage}: {blocker}')
        if abs(rig.get(axis, '-PosAct')-position) > tolerance:
            raise AssertionError('interrupted PVT moved after standstill')
        if client.get(prefix+'PVT-SftTrg') != held_pulses:
            raise AssertionError('interrupted PVT emitted another software trigger')
        if client.get(prefix+'PVT-ExecuteStatus') == 1:
            raise AssertionError('interrupted PVT later reported success')
        return True
    for reenable in (False, True):
        if reenable:
            client.put(prefix+axis+'-EnaCmd', 1)
            rig.wait(lambda: no_replay() and rig.get(axis, '-EnaAct') == 1,
                     axis+' re-enables without replaying cancelled profile', 10)
        # Independently published velocity can briefly exceed the noise
        # threshold on stationary hardware. Restart the quiet dwell, but
        # never tolerate a command restart, position drift or extra trigger.
        quiet_since = None
        def quiet_dwell():
            nonlocal quiet_since
            no_replay()
            if not velocity_quiet():
                quiet_since = None
                return False
            now = time.monotonic()
            if quiet_since is None:
                quiet_since = now
            return now-quiet_since >= hold
        rig.wait(quiet_dwell,
                 axis+' cancelled profile remains stopped after '+('enable' if reenable else 'interruption'), hold+5)
    result = {'action': 'PVT interrupted', 'axis': axis, 'method': method, 'phase': phase,
              'request': request, 'stopped_position': position, 'travel_bound': travel_bound,
              'stop_timeout': stop_timeout, 'status': status,
              'controller_error': controller_error, 'snapshot': rig.snapshot()}
    rig.trace.append(result)
    return result


def run_interrupted_profile(rig, axis, amplitude, velocity, validate, method, phase):
    original = rig.get(axis, '-PosAct')
    result = run_profile(rig, axis, amplitude, velocity, validate, triggers=True,
                         interruption=(method, phase))
    # A fresh Build/Execute must reset trigger counting and execute new motion.
    run_profile(rig, axis, amplitude, velocity, validate, triggers=True)
    if abs(rig.get(axis, '-PosAct')-original) > rig.profile.get('tolerance', .015):
        validate(axis, original)
        rig.move(axis, original)
    rig.trace.append({'action': 'PVT interruption recovery completed', 'axis': axis,
                      'method': method, 'phase': phase, 'original': original})
    return result


class PVTInterruptions:
    """Live interruption matrix shared by the independent hardware/SIM runners."""


def _interruption_method(axis, method, phase):
    def exercise(self): self.interrupt_profile(axis, method, phase)
    exercise.__name__ = 'test_pvt_'+('lo' if axis == 'TR_LO' else 'hi')+'_'+method+'_'+phase
    return exercise


PVT_INTERRUPTION_NAMES = []
for _axis in ('TR_LO', 'TR_HI'):
    for _method in ('abort', 'stop', 'disable'):
        for _phase in ('before_first_pulse', 'pulse_high'):
            _function = _interruption_method(_axis, _method, _phase)
            setattr(PVTInterruptions, _function.__name__, _function)
            PVT_INTERRUPTION_NAMES.append(_function.__name__)
PVT_INTERRUPTION_NAMES = tuple(PVT_INTERRUPTION_NAMES)
