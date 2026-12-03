from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'integration'))
from slit.extended_check import TIMING, summarize


class TimingTests(unittest.TestCase):
    def test_units_and_cycle_fraction(self):
        rows = [{key: 100000 for key in TIMING}, {key: 150000 for key in TIMING}]
        self.assertAlmostEqual(summarize(rows, 1000)['peak_execution_fraction'], .15)
        self.assertAlmostEqual(summarize(rows, 2000)['peak_execution_fraction'], .30)

    def test_invalid_observations(self):
        with self.assertRaises(ValueError):
            summarize([], 1000)
        with self.assertRaises(AssertionError):
            summarize([{key: float('nan') for key in TIMING}], 1000)


if __name__ == '__main__':
    unittest.main()
