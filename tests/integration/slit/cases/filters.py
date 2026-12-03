"""Native encoder filter configuration, observable smoothing and bypass controls."""
import math
from .settings import SettingsCase


class FilterTests(SettingsCase):
    def setUp(self):
        super().setUp()
        self.encoder(2)
        # Save the flag before a position-window resize implicitly enables it.
        self.saved['EncPosFilterEnable'] = self.query('EncPosFilterEnable')

    def test_velocity_filter_settings(self):
        for size in (1, 25, 100):
            self.config('EncVelFilterSize', size)
            for enabled in (0, 1): self.config('EncVelFilterEnable', enabled)

    def test_position_filter_settings(self):
        for size in (1, 10, 100):
            self.config('EncPosFilterSize', size)
            for enabled in (0, 1): self.config('EncPosFilterEnable', enabled)

    def position(self):
        return self.rig.get(self.axis, '-Enc02-PosAct')

    def capture_encoder_noise(self):
        # Plant updates are slower than the IOC. Bypassed velocity is a
        # one-cycle pulse at each position update, so CA polling can miss it.
        client = self.rig.client
        prefix = self.rig.prefix + 'MCU-Sampler-'
        samples = 1500
        self.rig.wait(lambda: client.get(prefix + 'State') == 0, 'RT sampler idle', 3)
        session = client.get(prefix + 'Session')
        self.assertEqual(self.rig.get(self.axis, '-SetEncIdCmd-RB'), 2,
                         'noise capture requires encoder 2 as active feedback')
        sources = (f'ax{self.number}.enc.actpos', f'ax{self.number}.enc.actvel')
        for channel, source in enumerate(sources, 1):
            client.put(prefix + f'Source{channel}', list(source.encode('ascii')) + [0])
        client.put(prefix + 'Divisor', 1)
        client.put(prefix + 'Samples', samples)
        client.put(prefix + 'Cmd', 1)

        def state():
            client.put(prefix + 'State.PROC', 1)
            return client.get(prefix + 'State')

        try:
            self.rig.wait(lambda: self.healthy() and client.get(prefix + 'Session') != session
                          and state() in (3, 4, 5), 'encoder noise capture completes', 6)
            self.assertEqual(state(), 3, 'encoder noise capture did not finish normally')
            values = []
            for channel in (1, 2):
                name = prefix + f'Data{channel}'
                client.put(name + '.PROC', 1)
                self.assertEqual(client.get(name + '.NORD'), samples, name)
                data = client.pv(name).get(count=samples, use_monitor=False, timeout=client.timeout)
                self.assertIsNotNone(data, name)
                self.assertEqual(len(data), samples, name)
                self.assertTrue(all(math.isfinite(value) for value in data), name)
                values.append(data)
            return values
        finally:
            if state() in (1, 2):
                client.put(prefix + 'Cmd', 0)
                self.rig.wait(lambda: state() in (3, 4, 5), 'RT sampler stops', 3)
            if state() in (3, 4, 5):
                client.put(prefix + 'Cmd', 2)

    def test_position_filter_smooths_a_step_then_bypasses(self):
        self.closed()
        origin = self.position()
        mechanics = self.rig.plant.physical_position(self.axis)
        self.config('EncPosFilterSize', 400)
        self.config('EncPosFilterEnable', 1)
        self.rig.assert_stays(lambda: self.healthy() and abs(self.position()-origin) < .001,
                              'position window filled with steady samples', .6)
        self.rig.plant.inject(self.axis, encoder_bias_mm=.012)
        self.rig.wait(lambda: self.healthy() and .001 < self.position()-origin < .010,
                      'filtered position traverses intermediate values after a raw step', 2)
        self.rig.wait(lambda: abs(self.position()-origin-.012) < .001,
                      'filtered position reaches the injected step', 3)
        self.config('EncPosFilterEnable', 0)
        self.rig.plant.inject(self.axis, encoder_bias_mm=-.012)
        self.rig.wait(lambda: abs(self.position()-origin+.012) < .001,
                      'bypass follows negative raw step', 2)
        self.rig.assert_stays(lambda: self.healthy() and abs(self.position()-origin+.012) < .001,
                              'bypass retains the complete step', .2)
        self.assertAlmostEqual(self.rig.plant.physical_position(self.axis), mechanics, delta=.0005)

    def test_velocity_filter_attenuates_noise_and_bypass_restores_it(self):
        self.closed()
        self.config('EncPosFilterEnable', 0)
        self.config('EncVelFilterSize', 400)
        self.config('EncVelFilterEnable', 0)
        mechanics = self.rig.plant.physical_position(self.axis)
        self.rig.plant.inject(self.axis, encoder_noise_mm=.002)
        def rms():
            position, velocity = self.capture_encoder_noise()
            self.assertGreater(max(position)-min(position), .001,
                               'model must publish real position noise')
            return math.sqrt(sum(value**2 for value in velocity)/len(velocity))
        unfiltered = rms()
        self.assertGreater(unfiltered, .02, 'noise must excite the unfiltered velocity')
        self.config('EncVelFilterEnable', 1)
        self.rig.assert_stays(lambda: self.healthy(), 'velocity window warm-up', .6)
        filtered = rms()
        self.assertLess(filtered, .65*unfiltered, 'velocity filter must attenuate measured noise')
        self.config('EncVelFilterEnable', 0)
        bypass = rms()
        self.assertGreater(bypass, 1.5*filtered, 'bypass must restore velocity noise')
        self.assertAlmostEqual(self.rig.plant.physical_position(self.axis), mechanics, delta=.0005)
        self.rig.trace.append({'action': 'encoder velocity filter noise comparison',
                              'rms_unfiltered': unfiltered, 'rms_filtered': filtered, 'rms_bypass': bypass})

    def test_position_filter_window_resize_changes_step_duration(self):
        self.closed()
        import time
        mechanics = self.rig.plant.physical_position(self.axis)
        self.config('EncPosFilterEnable', 1)
        durations = []
        for size in (200, 800):
            self.config('EncPosFilterSize', size)
            self.rig.plant.inject(self.axis, encoder_bias_mm=0)
            self.rig.assert_stays(lambda: self.healthy(), 'filter window warm-up', 1.1)
            origin = self.position()
            start = time.monotonic()
            self.rig.plant.inject(self.axis, encoder_bias_mm=.012)
            self.rig.wait(lambda: self.healthy() and self.position()-origin >= .0108,
                          'position filter reaches 90 percent of step', 3)
            durations.append(time.monotonic()-start)
            self.rig.wait(lambda: abs(self.position()-origin-.012) < .001,
                          'position filter settles at complete step', 3)
        # CA/plant scheduling adds uncertainty; distinguish the two windows
        # by a broad margin, not an exact RT-cycle count.
        self.assertGreater(durations[1], durations[0]+.2)
        self.assertAlmostEqual(self.rig.plant.physical_position(self.axis), mechanics, delta=.0005)
        self.rig.trace.append({'action': 'position filter window timing',
                              'sizes': [200, 800], 'seconds_to_90_percent': durations})
