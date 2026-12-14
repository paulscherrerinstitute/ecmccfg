from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent/'integration'))
from slit_ds402_observe import Recovery, Sample


class ObservationTests(unittest.TestCase):
    def test_recovery(self):
        idle = Sample(True, False, False, False, 0, .1, 0)
        for event in ('bus', 'fault'):
            for phase in ('enable', 'motion', 'master'):
                with self.subTest(event=event, phase=phase):
                    check = Recovery(event, phase, .015)
                    moving = phase != 'enable'
                    active = Sample(True, True, moving, True, .2 if moving else 0,
                                    .1, 0, phase == 'master', phase == 'master')
                    interrupted = idle._replace(online=event != 'bus', error=0x14655 if event == 'fault' else 0)
                    self.assertFalse(check.update(0, active))
                    self.assertFalse(check.update(.1, interrupted))
                    self.assertFalse(check.update(.2, idle))
                    self.assertTrue(check.update(1.3, idle))
                    with self.assertRaises(AssertionError):
                        check.update(1.4, active)

    def test_missing_event_and_failed_stop(self):
        c = Recovery('bus', 'motion', .015)
        active = Sample(True, True, True, True, .1, .2, 0)
        self.assertFalse(c.update(0, active))
        self.assertFalse(c.update(1, active))
        self.assertFalse(c.update(2, active._replace(online=False)))
        with self.assertRaises(AssertionError):
            c.update(8, active)
