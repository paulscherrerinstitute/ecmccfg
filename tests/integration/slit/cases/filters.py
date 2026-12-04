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
        # Continuous sampler: Samples is a read-only block length, not a
        # finite capture command. Match frame IDs and accumulate fresh blocks.
        from .sampler import SamplerSession
        sampler = SamplerSession(self.rig)
        self.assertEqual(self.rig.get(self.axis, '-SetEncIdCmd-RB'), 2)
        sources = {1: f'ax{self.number}.enc.actpos', 2: f'ax{self.number}.enc.actvel'}
        with sampler.configured(sources, divisor=1, publish_rate=10):
            session = sampler.start()
            blocks = sampler.frames((1, 2), session, blocks=15, timeout=10)
            position, velocity = [], []
            for pos, vel in blocks:
                self.assertEqual(pos[:6], vel[:6])
                position.extend(pos[6:])
                velocity.extend(vel[6:])
            self.assertGreaterEqual(len(position), 1500)
            return position, velocity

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
