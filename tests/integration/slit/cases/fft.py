"""SIM-only FFT acceptance against a deterministic cycle-synchronous PLC sine."""
import math
import time
import unittest


class FFTTests(unittest.TestCase):
    def setUp(self):
        self.rig.guard()
        self.client = self.rig.client
        self.prefix = self.rig.prefix + 'Plugin-FFT0-'
        self.addCleanup(self.stop)
        self.stop()
        self.put('Mode-RB', 2)

    def put(self, suffix, value):
        self.client.put(self.prefix + suffix, value)

    def stop(self):
        self.put('Enable', 0)
        self.put('Trigg', 0)

    def acquire(self):
        pv = self.client.pv(self.prefix + 'Spectrum-Amp-Act')
        pv.get(use_monitor=False, timeout=self.client.timeout)
        previous = pv.timestamp
        self.put('Enable', 1)
        self.put('Trigg', 1)
        result = None
        def ready():
            nonlocal result
            result = pv.get(use_monitor=False, timeout=self.client.timeout)
            return (result is not None and len(result) == 129
                    and pv.timestamp != previous and float(result[8]) > .4)
        self.rig.wait(ready, 'FFT sine spectrum published', 5)
        return tuple(float(v) for v in result)

    def test_triggered_spectrum(self):
        self.assertEqual(self.client.get(self.prefix + 'NFFT'), 256)
        spectrum = self.acquire()
        self.assertTrue(all(math.isfinite(v) for v in spectrum))
        self.assertAlmostEqual(spectrum[8], .5, delta=.02)
        self.assertLess(max(v for k, v in enumerate(spectrum) if k != 8), .03)
        # Client.get() validates scalar PVs only; read the waveform directly.
        rate = self.client.get(self.prefix + 'SampleRate-Act')
        pv = self.client.pv(self.prefix + 'Spectrum-X-Axis-Act')
        axis = None

        def axis_ready():
            nonlocal axis
            axis = pv.get(use_monitor=False, timeout=self.client.timeout)
            return (axis is not None and len(axis) == 129
                    and all(math.isfinite(float(v)) for v in axis)
                    and abs(float(axis[8]) - rate * 8 / 256) <= .001)

        self.rig.wait(axis_ready, 'FFT frequency axis published', 5)
        for k, frequency in enumerate(axis):
            self.assertAlmostEqual(float(frequency), rate * k / 256, delta=.001)

    def test_repeated_trigger(self):
        self.acquire()
        time.sleep(.4)
        self.put('Trigg', 0)
        self.acquire()
