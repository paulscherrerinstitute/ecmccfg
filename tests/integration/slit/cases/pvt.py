"""Real asyn profile Build/Execute/Readback through the coupled simulation IOC."""
from contextlib import contextmanager
from .base import SlitCase
from slit_recovery import motor_idle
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
