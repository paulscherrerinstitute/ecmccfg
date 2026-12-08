"""Real asyn profile Build/Execute/Readback through the coupled simulation IOC."""
from contextlib import contextmanager
from .base import SlitCase
from slit_recovery import motor_idle, slave_fault_errors
from slit_motion_checks import observe_motion
from slit_pvt import array_value, profile_geometry, TRIGGER_READBACK
from slit_pvt import run_profile, run_interrupted_profile, PVTInterruptions


class PVTTests(PVTInterruptions, SlitCase):
    def exercise(self, axis, triggers=False):
        def validate(name, target):
            self.assertGreater(target, self.rig.get(name, '-CfgDLLM-RB'))
            self.assertLess(target, self.rig.get(name, '-CfgDHLM-RB'))
            self.assertLess(abs(target), .7, 'PVT cubic stays within simulation travel')
        run_profile(self.rig, axis, .15, .2, validate, triggers=triggers)

    def interrupt_profile(self, axis, method, phase):
        def validate(name, target):
            self.assertGreater(target, self.rig.get(name, '-CfgDLLM-RB'))
            self.assertLess(target, self.rig.get(name, '-CfgDHLM-RB'))
            self.assertLess(abs(target), .7, 'PVT recovery stays within simulation travel')
        run_interrupted_profile(self.rig, axis, .15, .2, validate, method, phase)

    def test_pvt_lo_round_trip(self): self.exercise('TR_LO')
    def test_pvt_hi_round_trip(self): self.exercise('TR_HI')

    def test_pvt_lo_triggers(self): self.exercise('TR_LO', triggers=True)
    def test_pvt_hi_triggers(self): self.exercise('TR_HI', triggers=True)

    @contextmanager
    def dual_profile_settings(self):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        axes = tuple(rig.profile['axes'])
        self.assertEqual(client.get(prefix+'PVT-ExecuteState'), 0)
        saved = {prefix+'PVT-'+key: client.get(prefix+'PVT-'+key)
                 for key in ('NumPoints', 'NumPulses', 'StartPulses', 'EndPulses',
                             'TimeMode', 'FixedTime', 'Acceleration', 'MoveMode')}
        saved.update({prefix+a+'-PVT-UseAxis': rig.get(a, '-PVT-UseAxis') for a in axes})
        arrays = {prefix+a+'-PVT-Positions': array_value(client, prefix+a+'-PVT-Positions')
                  for a in axes}
        arrays[prefix+'PVT-Times'] = array_value(client, prefix+'PVT-Times')
        try:
            yield
        finally:
            # Stop before changing controller configuration, even on failure.
            if client.get(prefix+'PVT-ExecuteState') != 0:
                client.put(prefix+'PVT-Abort', 1, wait=False, notify=False)
            errors = rig.stop_all()
            rig.wait(lambda: client.get(prefix+'PVT-ExecuteState') == 0
                     and client.get(prefix+TRIGGER_READBACK) == 0,
                     'PVT cleanup reaches idle with trigger low', 10)
            for a in axes:
                client.put(prefix+a+'-PVT-UseAxis', 0)
            for key, values in arrays.items():
                if values:
                    client.put(key, values)
            for key, value in saved.items():
                client.put(key, value)
            self.assertFalse(errors, str(errors))

    def configure_dual_profile(self, selected):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        # Identical timing with different signed amplitudes; all extrema
        # remain inside the dedicated simulated rig's travel envelope.
        geometry = profile_geometry(0, .15, .2, .2)
        shape = geometry['positions']
        origins = {a: rig.get(a, '-PosAct') for a in rig.profile['axes']}
        profiles = {a: [origins[a]+factor*x for x in shape]
                    for a, factor in zip(selected, (1., -.6))}
        for a in origins:
            self.assertEqual(rig.get(a, '.DIR'), 0)
            self.assertEqual(rig.get(a, '.OFF'), 0)
            client.put(prefix+a+'-PVT-UseAxis', int(a in selected))
            client.put(prefix+a+'-PVT-Positions', profiles.get(a, [origins[a]]*len(shape)))
        for key, value in (('NumPoints', len(shape)), ('NumPulses', 0),
                           ('StartPulses', 1), ('EndPulses', len(shape)),
                           ('TimeMode', 0), ('FixedTime', geometry['interval']),
                           ('Acceleration', 1.), ('MoveMode', 0)):
            client.put(prefix+'PVT-'+key, value)
        client.put(prefix+'PVT-Times', [geometry['interval']]*len(shape))
        rig.wait(lambda: client.get(prefix+'PVT-BuildStatus') == 0,
                 'changed PVT data invalidates previous build', 5)
        return origins, profiles, geometry

    def test_pvt_two_physical_axes_synchronized(self):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        selected = ('TR_LO', 'TR_HI')
        with self.dual_profile_settings():
            origins, profiles, geometry = self.configure_dual_profile(selected)
            for a, factor in zip(selected, (1., -.6)):
                for x in geometry['extrema']:
                    target = origins[a]+factor*x
                    self.assertLess(abs(target), .7)
                    self.assertLess(rig.get(a, '-CfgDLLM-RB'), target)
                    self.assertLess(target, rig.get(a, '-CfgDHLM-RB'))
            client.put(prefix+'PVT-Build', 1)
            rig.wait(lambda: client.get(prefix+'PVT-BuildState') == 0
                     and client.get(prefix+'PVT-BuildStatus') == 1,
                     'two-axis PVT build succeeds', 10)
            for a in selected:
                rig.put(a, '-EnaCmd', 1)
            rig.wait(lambda: all(rig.get(a, '-EnaAct') == 1 for a in selected),
                     'both physical PVT axes enabled', 10)
            client.put(prefix+'PVT-Execute', 1, wait=False, notify=False)
            rig.wait(lambda: client.get(prefix+'PVT-ExecuteState') in (1, 2, 3),
                     'two-axis PVT execution starts', 5)
            client.put(prefix+'PVT-SftTrg.PROC', 1)
            extrema = {a: [origins[a], origins[a]] for a in selected}
            overlap = False
            def finished():
                nonlocal overlap
                for a in origins:
                    rig.check_native_error(a)
                for a in selected:
                    position = rig.get(a, '-PosAct')
                    self.assertLess(abs(position), .7)
                    extrema[a][0] = min(extrema[a][0], position)
                    extrema[a][1] = max(extrema[a][1], position)
                overlap |= all(rig.get(a, '-Busy') == 1
                               and abs(rig.get(a, '-VelAct')) > .01 for a in selected)
                self.assertEqual(client.get(prefix+TRIGGER_READBACK), 0)
                self.assertEqual(client.get(prefix+'PVT-SftTrg'), 0)
                status = client.get(prefix+'PVT-ExecuteStatus')
                self.assertNotIn(status, (2, 3, 4))
                return (client.get(prefix+'PVT-ExecuteState') == 0 and status == 1
                        and motor_idle(rig, origins)
                        and all(abs(rig.get(a, '-PosAct')-origins[a]) < .015
                                for a in selected))
            rig.wait(finished, 'both PVT axes complete and return', geometry['duration']+15)
            self.assertTrue(overlap, 'both physical axes must move concurrently')
            for a in selected:
                self.assertLess(extrema[a][0], origins[a]-.04)
                self.assertGreater(extrema[a][1], origins[a]+.04)
            client.put(prefix+'PVT-Readback', 1)
            rig.wait(lambda: client.get(prefix+'PVT-ReadbackState') == 0
                     and client.get(prefix+'PVT-ReadbackStatus') == 1,
                     'multi-axis PVT readback succeeds', 10)
            for a in selected:
                self.assertGreaterEqual(len(array_value(client, prefix+a+'-PVT-Readbacks')), 2)
            rig.kinematics()
            rig.assert_stays(finished, 'completed multi-axis profile remains idle', .3)
            rig.trace.append({'action': 'two-axis PVT completed', 'extrema': extrema,
                              'profiles': profiles, 'snapshot': rig.snapshot()})

    def test_pvt_invalid_fixed_time_rejected(self):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        with self.dual_profile_settings():
            origins, _, _ = self.configure_dual_profile(('TR_LO', 'TR_HI'))
            # Do not execute invalid data. Require a fresh build failure and
            # no axis motion, then prove that a corrected build succeeds.
            for interval in (0., -.1):
                client.put(prefix+'PVT-FixedTime', interval)
                rig.wait(lambda: client.get(prefix+'PVT-BuildStatus') == 0,
                         'invalid time invalidates previous build', 5)
                client.put(prefix+'PVT-Build', 1, wait=False, notify=False)
                rig.wait(lambda: client.get(prefix+'PVT-Build.SEVR') != 0
                         or client.get(prefix+'PVT-BuildStatus') == 2,
                         'invalid fixed interval rejected by build', 5)
                def rejected():
                    self.assertNotEqual(client.get(prefix+'PVT-BuildStatus'), 1)
                    self.assertEqual(client.get(prefix+'PVT-ExecuteState'), 0)
                    self.assertEqual(client.get(prefix+TRIGGER_READBACK), 0)
                    return motor_idle(rig, origins) and all(
                        abs(rig.get(a, '-PosAct')-p) < .015 for a, p in origins.items())
                rig.assert_stays(rejected, 'invalid build never moves an axis', .3)
            client.put(prefix+'PVT-FixedTime', 2.5)
            client.put(prefix+'PVT-Build', 1)
            rig.wait(lambda: client.get(prefix+'PVT-BuildState') == 0
                     and client.get(prefix+'PVT-BuildStatus') == 1
                     and client.get(prefix+'PVT-Build.SEVR') == 0,
                     'corrected fixed time builds successfully', 10)

    def virtual_pvt(self, axis):
        rig = self.rig
        physical = ('TR_LO', 'TR_HI')
        origin = {a: rig.get(a, '-PosAct') for a in physical}

        def validate(name, target):
            self.assertLess(abs(target), .7)
            self.assertLess(rig.get(name, '-CfgDLLM-RB'), target)
            self.assertLess(target, rig.get(name, '-CfgDHLM-RB'))
            if name == 'CENTERY':
                gap = origin['TR_HI']-origin['TR_LO']
                blades = (target-gap/2, target+gap/2)
            else:
                center = (origin['TR_LO']+origin['TR_HI'])/2
                blades = (center-target/2, center+target/2)
            for blade, position in zip(physical, blades):
                self.assertLess(abs(position), .7)
                self.assertLess(rig.get(blade, '-CfgDLLM-RB'), position)
                self.assertLess(position, rig.get(blade, '-CfgDHLM-RB'))

        # The shared profile helper also verifies three pulse-latched
        # readbacks, actual excursions in both directions and no trigger replay.
        with observe_motion(rig, axis, rig.get(axis, '-PosAct')):
            run_profile(rig, axis, .15, .2, validate, triggers=True)
        for a in physical:
            self.assertAlmostEqual(rig.get(a, '-PosAct'), origin[a], delta=.025)
        rig.wait(lambda: motor_idle(rig, rig.profile['axes']),
                 'all physical and virtual motor records complete after PVT', 10)
        rig.kinematics()

    def test_pvt_virtual_center_triggers(self):
        self.virtual_pvt('CENTERY')

    def test_pvt_virtual_gap_triggers(self):
        self.virtual_pvt('GAPY')

    def test_pvt_dual_virtual_axes_synchronized(self):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        selected = ('CENTERY', 'GAPY')
        with self.dual_profile_settings():
            origins, profiles, geometry = self.configure_dual_profile(selected)
            # Both virtual profiles share a scalar shape. Check actual cubic
            # extrema, not merely the programmed endpoints, for both blades.
            for x in geometry['extrema']:
                center, gap = origins['CENTERY']+x, origins['GAPY']-.6*x
                for a, target in (('CENTERY', center), ('GAPY', gap),
                                  ('TR_LO', center-gap/2), ('TR_HI', center+gap/2)):
                    self.assertLess(abs(target), .7)
                    self.assertLess(rig.get(a, '-CfgDLLM-RB'), target)
                    self.assertLess(target, rig.get(a, '-CfgDHLM-RB'))
            client.put(prefix+'PVT-Build', 1)
            rig.wait(lambda: client.get(prefix+'PVT-BuildState') == 0
                     and client.get(prefix+'PVT-BuildStatus') == 1,
                     'dual virtual profile builds', 10)
            for a in selected:
                rig.put(a, '-EnaCmd', 1)
            rig.wait(lambda: all(rig.get(a, '-EnaAct') == 1 for a in origins),
                     'virtual masters and physical blades enabled', 10)
            client.put(prefix+'PVT-Execute', 1, wait=False, notify=False)
            rig.wait(lambda: client.get(prefix+'PVT-ExecuteState') in (1, 2, 3),
                     'dual virtual PVT starts', 5)
            client.put(prefix+'PVT-SftTrg.PROC', 1)
            excursion = {a: [0., 0.] for a in origins}
            overlap = False

            def finished():
                nonlocal overlap
                for a in origins:
                    rig.check_native_error(a)
                positions = {a: rig.get(a, '-PosAct') for a in origins}
                for a, position in positions.items():
                    self.assertLess(abs(position), .7)
                    delta = position-origins[a]
                    excursion[a][0] = min(excursion[a][0], delta)
                    excursion[a][1] = max(excursion[a][1], delta)
                # CA reads are not atomic. Check the measured relationship with
                # tracking/publication margin, not a cycle-level timing claim.
                center = positions['CENTERY']-origins['CENTERY']
                gap = positions['GAPY']-origins['GAPY']
                self.assertAlmostEqual(gap, -.6*center, delta=.06)
                self.assertAlmostEqual(positions['TR_LO'],
                                       positions['CENTERY']-positions['GAPY']/2, delta=.06)
                self.assertAlmostEqual(positions['TR_HI'],
                                       positions['CENTERY']+positions['GAPY']/2, delta=.06)
                if all(rig.get(a, '-Busy') == 1 and abs(rig.get(a, '-VelAct')) > .01
                       for a in selected):
                    self.assertTrue(all(rig.get(a, '-TrjSrcTyp-RB') == 1
                                        for a in ('TR_LO', 'TR_HI')))
                    overlap = True
                self.assertEqual(client.get(prefix+TRIGGER_READBACK), 0)
                self.assertEqual(client.get(prefix+'PVT-SftTrg'), 0)
                status = client.get(prefix+'PVT-ExecuteStatus')
                self.assertNotIn(status, (2, 3, 4))
                return (client.get(prefix+'PVT-ExecuteState') == 0 and status == 1
                        and motor_idle(rig, origins)
                        and all(abs(positions[a]-p) < .025 for a, p in origins.items()))

            rig.wait(finished, 'dual virtual PVT completes all four axes',
                     geometry['duration']+15)
            self.assertTrue(overlap, 'both virtual trajectories must overlap')
            for a, (low, high) in excursion.items():
                self.assertLess(low, -.04, a+' negative excursion')
                self.assertGreater(high, .04, a+' positive excursion')
            client.put(prefix+'PVT-Readback', 1)
            rig.wait(lambda: client.get(prefix+'PVT-ReadbackState') == 0
                     and client.get(prefix+'PVT-ReadbackStatus') == 1,
                     'dual virtual PVT readback succeeds', 10)
            for a in selected:
                self.assertGreaterEqual(len(array_value(client, prefix+a+'-PVT-Readbacks')), 2)
            rig.assert_stays(finished, 'dual virtual PVT does not replay', .3)
            rig.kinematics()
            rig.trace.append({'action': 'dual virtual PVT completed',
                              'excursion': excursion, 'profiles': profiles,
                              'snapshot': rig.snapshot()})

    def fault_during_profile(self, injection, expected_error):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        axis, other = 'TR_HI', 'TR_LO'
        original = rig.get(axis, '-PosAct')
        with self.dual_profile_settings():
            origins, _, geometry = self.configure_dual_profile((axis,))
            for x in geometry['extrema']:
                self.assertLess(abs(original+x), .7)
                self.assertLess(rig.get(axis, '-CfgDLLM-RB'), original+x)
                self.assertLess(original+x, rig.get(axis, '-CfgDHLM-RB'))
            client.put(prefix+'PVT-NumPulses', 3)
            client.put(prefix+'PVT-StartPulses', 3)
            client.put(prefix+'PVT-EndPulses', 5)
            client.put(prefix+'PVT-Build', 1)
            rig.wait(lambda: client.get(prefix+'PVT-BuildState') == 0
                     and client.get(prefix+'PVT-BuildStatus') == 1,
                     'fault-injection profile builds', 10)
            rig.put(axis, '-EnaCmd', 1)
            rig.wait(lambda: rig.get(axis, '-EnaAct') == 1,
                     'drive enabled before PVT fault injection', 10)
            client.put(prefix+'PVT-Execute', 1, wait=False, notify=False)
            rig.wait(lambda: client.get(prefix+'PVT-ExecuteState') in (1, 2, 3),
                     'PVT active before fault', 5)
            client.put(prefix+'PVT-SftTrg.PROC', 1)
            rig.wait(lambda: rig.get(axis, '-Busy') == 1
                     and abs(rig.get(axis, '-PosAct')-original) > .035
                     and client.get(prefix+'PVT-SftTrg') == 0,
                     'real PVT movement before first trigger', geometry['duration'])
            try:
                rig.plant.inject(axis, **injection)
                rig.fault_stopped(axis, expected_error)
                def terminated(require_disabled=True):
                    return (client.get(prefix+'PVT-ExecuteState') == 0
                            and client.get(prefix+TRIGGER_READBACK) == 0
                            and fault_terminal(rig, origins, axis, require_disabled))
                rig.wait(terminated, 'PVT fault terminates all motor records and drive output', 10)
                self.assertIn(client.get(prefix+'PVT-ExecuteStatus'), (2, 3, 4))
                self.assertEqual(rig.get(axis, '-ErrId'), expected_error)
                allowed = slave_fault_errors(rig, axis, expected_error)
                def check_fault_scope():
                    for a in origins:
                        code = int(rig.get(a, '-ErrId'))
                        self.assertIn(code, (0, *allowed.get(a, ())),
                                      f'{a}: unexpected PVT fault {code:#x}')
                    controller_error = int(client.get(prefix+'MCU-ErrId'))
                    self.assertIn(controller_error, (0, 0x242003, *(
                        code for codes in allowed.values() for code in codes)),
                        f'unexpected PVT controller fault {controller_error:#x}')
                    return True
                check_fault_scope()
                stopped = {a: rig.plant.physical_position(a) for a in (axis, other)}
                pulses = client.get(prefix+'PVT-SftTrg')
                self.assertLess(pulses, 3, 'fault must interrupt the profile')
                self.assertLess(abs(stopped[axis]), .7)
                self.assertAlmostEqual(stopped[other], origins[other], delta=.015)

                def held(require_disabled=True):
                    return (check_fault_scope() and terminated(require_disabled)
                            and client.get(prefix+'PVT-SftTrg') == pulses
                            and client.get(prefix+'PVT-ExecuteStatus') in (2, 3, 4)
                            and all(abs(rig.plant.physical_position(a)-p) < .003
                                    for a, p in stopped.items()))
                rig.assert_stays(held, 'faulted PVT remains stopped without further triggers', .6)
                rig.plant.clear_faults()
                rig.wait(lambda: rig.encoder_status(axis) & 4
                         and not rig.drive_status(axis) & 8,
                         'restored encoder and drive status before reset', 5)
                rig.assert_stays(held, 'clearing injection does not replay profile', .5)
                check_fault_scope()
                rig.reset()
                if client.get(prefix+'MCU-ErrId'):
                    client.put(prefix+'MCU-ErrRst', 1)
                    rig.wait(lambda: client.get(prefix+'MCU-ErrId') == 0,
                             'PVT controller error clears', 5)
                def recovered(require_disabled=True):
                    return (held(require_disabled) and motor_idle(rig, origins)
                            and all(rig.get(a, '-ErrId') == 0 for a in origins)
                            and client.get(prefix+'MCU-ErrId') == 0)
                rig.wait(recovered, 'reset restores valid stationary feedback', 5)
                rig.assert_stays(recovered, 'reset does not replay profile or pulses', .6)
                rig.put(axis, '-EnaCmd', 1)
                rig.wait(lambda: rig.get(axis, '-EnaAct') == 1,
                         'drive enables after PVT fault', 10)
                rig.assert_stays(lambda: recovered(False), 're-enable does not replay interrupted PVT', .6)
                rig.trace.append({'action': 'PVT injected fault recovered',
                                  'injection': injection, 'error': expected_error,
                                  'pulses': pulses, 'positions': stopped})
            finally:
                rig.plant.clear_faults()
        # A new profile must genuinely execute and produce new latched samples.
        self.exercise(axis, triggers=True)
        rig.move(axis, original)

    def test_pvt_drive_fault_interruption(self):
        self.fault_during_profile({'drive_fault': True}, 0x1460e)

    def test_pvt_lost_enable_interruption(self):
        self.fault_during_profile({'acknowledge_enable': False}, 0x14317)

    def test_pvt_encoder_not_ready_interruption(self):
        if self.loop != 'closed':
            self.skipTest('requires primary EL5042 encoder feedback')
        self.fault_during_profile({'ready': False}, 0x14417)

    def build_array_profile(self, positions, times):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        axis = 'TR_LO'
        self.assertEqual(len(positions), len(times))
        for a in rig.profile['axes']:
            client.put(prefix+a+'-PVT-UseAxis', int(a == axis))
            client.put(prefix+a+'-PVT-Positions',
                       positions if a == axis else [rig.get(a, '-PosAct')]*len(times))
        for key, value in (('NumPoints', len(times)), ('NumPulses', 0),
                           ('StartPulses', 1), ('EndPulses', len(times)),
                           ('TimeMode', 1), ('FixedTime', 1.),
                           ('Acceleration', .5), ('MoveMode', 0)):
            client.put(prefix+'PVT-'+key, value)
        client.put(prefix+'PVT-Times', times)
        names = [prefix+'PVT-Times'] + [prefix+a+'-PVT-Positions'
                                      for a in rig.profile['axes']]
        lengths = {name: {'capacity': int(client.get(name+'.NELM')),
                          'written': int(client.get(name+'.NORD'))}
                   for name in names}
        self.assertTrue(all(v['written'] == len(times) for v in lengths.values()),
                        f'PVT waveform length mismatch: requested={len(times)}, actual={lengths}')
        rig.wait(lambda: client.get(prefix+'PVT-BuildStatus') == 0,
                 'array profile data invalidates old build', 5)
        client.put(prefix+'PVT-Build', 1)
        def diagnostics():
            result = {key: client.get(prefix+'PVT-'+key)
                      for key in ('BuildState', 'BuildStatus', 'Build.SEVR',
                                  'NumPoints', 'MaxSize')}
            raw = client.pv(prefix+'PVT-BuildMessage').get(
                use_monitor=False, timeout=client.timeout, as_string=True)
            result.update(message=str(raw), waveforms=lengths)
            return result
        def built():
            state = client.get(prefix+'PVT-BuildState')
            status = client.get(prefix+'PVT-BuildStatus')
            severity = client.get(prefix+'PVT-Build.SEVR')
            if status == 2 or severity >= 2:
                self.fail(f'PVT build rejected: {diagnostics()}')
            return state == 0 and status == 1 and severity == 0
        try:
            rig.wait(built, 'array profile builds', 10)
        except AssertionError as error:
            raise AssertionError(f'{error}\nPVT build diagnostics: {diagnostics()}') from error

    def execute_array_profile(self, origin, duration, minimum_excursion):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        axis = 'TR_LO'
        other = rig.get('TR_HI', '-PosAct')
        rig.put(axis, '-EnaCmd', 1)
        rig.wait(lambda: rig.get(axis, '-EnaAct') == 1, 'array PVT enabled', 10)
        client.put(prefix+'PVT-Execute', 1, wait=False, notify=False)
        rig.wait(lambda: client.get(prefix+'PVT-ExecuteState') in (1, 2, 3),
                 'fresh array PVT execution active', 5)
        client.put(prefix+'PVT-SftTrg.PROC', 1)
        extrema = [origin, origin]
        active = False

        def finished():
            nonlocal active
            for a in rig.profile['axes']:
                rig.check_native_error(a)
            pos = rig.get(axis, '-PosAct')
            self.assertLess(abs(pos-origin), .3)
            self.assertAlmostEqual(rig.get('TR_HI', '-PosAct'), other, delta=.015)
            extrema[0] = min(extrema[0], pos)
            extrema[1] = max(extrema[1], pos)
            active |= bool(rig.get(axis, '-Busy') and abs(rig.get(axis, '-VelAct')) > .005)
            self.assertEqual(client.get(prefix+TRIGGER_READBACK), 0)
            self.assertEqual(client.get(prefix+'PVT-SftTrg'), 0)
            status = client.get(prefix+'PVT-ExecuteStatus')
            self.assertNotIn(status, (2, 3, 4))
            return (client.get(prefix+'PVT-ExecuteState') == 0 and status == 1
                    and motor_idle(rig, rig.profile['axes'])
                    and abs(pos-origin) < .015)

        rig.wait(finished, 'array profile completes at origin', duration+20)
        self.assertTrue(active, 'profile must actually move')
        self.assertGreater(extrema[1]-origin, minimum_excursion)
        self.assertLess(extrema[0]-origin, -minimum_excursion)
        client.put(prefix+'PVT-Readback', 1)
        rig.wait(lambda: client.get(prefix+'PVT-ReadbackState') == 0
                 and client.get(prefix+'PVT-ReadbackStatus') == 1,
                 'array profile readback completes', 10)
        self.assertGreaterEqual(len(array_value(client, prefix+axis+'-PVT-Readbacks')), 2)
        rig.assert_stays(finished, 'array profile remains idle', .3)
        rig.kinematics()
        rig.trace.append({'action': 'array PVT completed', 'extrema': extrema,
                          'duration': duration})

    def test_pvt_variable_time_and_reexecute_without_build(self):
        rig = self.rig
        origin = rig.get('TR_LO', '-PosAct')
        # Duplicate points at both ends give zero endpoint slopes. Different
        # intervals and a middle dwell exercise the array-time path.
        positions = [origin+x for x in (0, 0, .10, .10, .10, -.10, 0, 0)]
        times = [1.2, 1.6, .8, 1.1, 2.4, 1.8, 1.2, .7]
        with self.dual_profile_settings():
            self.build_array_profile(positions, times)
            for repetition in range(2):
                with self.subTest(execution=repetition+1):
                    self.assertEqual(rig.client.get(rig.prefix+'PVT-BuildStatus'), 1)
                    self.execute_array_profile(origin, sum(times)+1, .04)
                    # No Build, waveform writes or other invalidating settings
                    # between executions; the same prepared object is reused.

    def test_pvt_maximum_profile_points(self):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        origin = rig.get('TR_LO', '-PosAct')
        allocated = int(client.get(prefix+'PVT-MaxSize'))
        # MaxSize is shared driver storage for positions, readbacks and pulses.
        # CA trajectory capacity is limited separately by each waveform NELM.
        capacities = {name: int(client.get(name+'.NELM'))
                      for name in [prefix+'PVT-Times'] +
                      [prefix+a+'-PVT-Positions' for a in rig.profile['axes']]}
        count = min([allocated]+list(capacities.values()))
        rig.trace.append({'action': 'PVT capacity', 'driver': allocated,
                          'waveforms': capacities, 'trajectory': count})
        self.assertGreaterEqual(count, 8)
        self.assertLessEqual(count, 256, 'dedicated fixture has bounded test duration')
        import math
        with self.dual_profile_settings():
            for size in (count-1, count):
                with self.subTest(points=size):
                    positions = [origin] + [origin+.08*math.sin(2*math.pi*i/(size-3))
                                             for i in range(size-2)] + [origin]
                    times = [.25]*size
                    self.build_array_profile(positions, times)
                    self.execute_array_profile(origin, sum(times)+1, .035)

    def assert_invalid_profile_cannot_execute(self):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        origins = {a: rig.get(a, '-PosAct') for a in rig.profile['axes']}
        # Execute the invalidated profile on purpose. Do not pre-enable axes:
        # an incorrectly accepted stale profile would enable them itself.
        self.assertNotEqual(client.get(prefix+'PVT-BuildStatus'), 1)
        client.put(prefix+'PVT-Execute', 1, wait=False, notify=False)
        rig.wait(lambda: client.get(prefix+'PVT-Execute.SEVR') >= 2,
                 'invalidated profile execute rejected', 5)
        def idle():
            self.assertEqual(client.get(prefix+'PVT-ExecuteState'), 0)
            self.assertEqual(client.get(prefix+TRIGGER_READBACK), 0)
            self.assertTrue(motor_idle(rig, rig.profile['axes']))
            for a, origin in origins.items():
                rig.check_native_error(a)
                self.assertAlmostEqual(rig.get(a, '-PosAct'), origin, delta=.015)
            return True
        rig.assert_stays(idle, 'invalidated profile cannot start motion', .6)

    def test_pvt_oversized_profile_rejected(self):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        origin = rig.get('TR_LO', '-PosAct')
        positions = [origin+x for x in (0, 0, .1, -.1, 0, 0)]
        times = [2.]*len(positions)
        with self.dual_profile_settings():
            self.build_array_profile(positions, times)
            max_points = int(client.get(prefix+'PVT-MaxSize'))
            # EPICS longout clamps requests at DRVH. Test the public record
            # boundary as well as the driver's rejection of insufficient data.
            client.put(prefix+'PVT-NumPoints', max_points+1)
            requested = int(client.get(prefix+'PVT-NumPoints'))
            self.assertLessEqual(requested, max_points)
            self.assertGreater(requested, len(times))
            rig.wait(lambda: client.get(prefix+'PVT-BuildStatus') == 0,
                     'oversized point request invalidates build', 5)
            self.assert_invalid_profile_cannot_execute()
            client.put(prefix+'PVT-Build', 1, wait=False, notify=False)
            rig.wait(lambda: client.get(prefix+'PVT-BuildState') == 0
                     and client.get(prefix+'PVT-BuildStatus') == 2,
                     'insufficient waveform data rejected with terminal failure', 5)
            self.assert_invalid_profile_cannot_execute()
            self.build_array_profile(positions, times)
            self.execute_array_profile(origin, sum(times)+1, .04)

    def test_pvt_invalid_array_time_and_length_rejected(self):
        rig = self.rig
        client, prefix = rig.client, rig.prefix
        origin = rig.get('TR_LO', '-PosAct')
        positions = [origin+x for x in (0, 0, .1, -.1, 0, 0)]
        times = [2.]*len(positions)
        with self.dual_profile_settings():
            for invalid in ([2., 0., 2., 2., 2., 2.],
                            [2., -1., 2., 2., 2., 2.], times[:-1]):
                # Establish a valid previous build before each invalidation.
                self.build_array_profile(positions, times)
                client.put(prefix+'PVT-Times', invalid)
                rig.wait(lambda: client.get(prefix+'PVT-BuildStatus') == 0,
                         'invalid array invalidates previous build', 5)
                client.put(prefix+'PVT-Build', 1, wait=False, notify=False)
                rig.wait(lambda: client.get(prefix+'PVT-Build.SEVR') != 0
                         or client.get(prefix+'PVT-BuildStatus') == 2,
                         'invalid time array rejected', 5)
                self.assertNotEqual(client.get(prefix+'PVT-BuildStatus'), 1)
                self.assert_invalid_profile_cannot_execute()
                self.assertEqual(client.get(prefix+'PVT-ExecuteState'), 0)
                self.assertEqual(client.get(prefix+TRIGGER_READBACK), 0)
                self.assertTrue(motor_idle(rig, rig.profile['axes']))
                self.assertAlmostEqual(rig.get('TR_LO', '-PosAct'), origin, delta=.015)
            self.build_array_profile(positions, times)
            self.execute_array_profile(origin, sum(times)+1, .04)


def fault_terminal(rig, axes, failed_axis, require_disabled=True):
    """Invalid encoder feedback cannot establish physical standstill."""
    if not all(rig.get(a, '-Busy') == 0 and rig.get(a, '.DMOV') == 1
               and rig.get(a, '.MOVN') == 0 and rig.get(a, '.MIP') == 0
               and rig.get(a, '.PACT') == 0 for a in axes):
        return False
    # Check independent drive outputs and the simulator's actual mechanics.
    # Virtual feedback is derived from both blades and can also be stale.
    for a in rig.profile['physical']:
        if not rig._drive_stationary(a):
            return False
        if a != failed_axis and abs(rig.get(a, '-VelAct')) >= .005:
            return False
    if not require_disabled:
        return True
    slave = rig.profile['physical'][failed_axis]['drive_slave']
    base = rig.prefix + f'SIM:ec0:s{slave}:'
    return (rig.get(failed_axis, '-EnaAct') == 0
            and int(rig.client.get(base+'driveControl01')) & 1 == 0
            and rig.client.get(base+'velocitySetpoint01') == 0
            and rig.brake(failed_axis) == 0)
