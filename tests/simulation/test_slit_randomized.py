"""Offline checks of deterministic bounded sequence generation."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'integration'))
from slit.cases.randomized import sequence, OPERATIONS


class SequenceTests(unittest.TestCase):
    def test_fixed_seed_reproducibility(self):
        for seed in (17, 43, 101):
            self.assertEqual(sequence(seed), sequence(seed))
        self.assertNotEqual(sequence(17), sequence(43))
        self.assertNotEqual(sequence(43), sequence(101))

    def test_every_round_exercises_every_operation(self):
        for seed in range(100):
            steps = sequence(seed)
            self.assertEqual(len(steps), 12)
            for start in (0, 6):
                self.assertCountEqual([s[0] for s in steps[start:start+6]], OPERATIONS)
            for _, axis, target, velocity in steps:
                self.assertIn(axis, ('TR_LO', 'TR_HI'))
                self.assertLessEqual(abs(target), .3)
                self.assertGreater(velocity, 0)
                self.assertLessEqual(velocity, .12)


if __name__ == '__main__':
    unittest.main()
