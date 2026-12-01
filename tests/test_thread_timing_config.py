"""Thread timing PV names and compatibility wiring."""
from pathlib import Path
import re
import unittest
ROOT=Path(__file__).resolve().parents[1]

class ThreadTiming(unittest.TestCase):
    def test_links(self):
        db=(ROOT/'db/core/ecmcGeneral.db').read_text()
        names=re.findall(r'record\(ai,"\$\(P\)(MCU-Thd(?:Lat|Prd|Exe|Snd)(?:Min|Max))"\)',db)
        self.assertEqual(len(set(names)),8)
        self.assertEqual(db.count('THREAD_TIMING_PORT='),8)
        self.assertEqual(db.count('THREAD_TIMING_PREFIX='),8)
        self.assertEqual(db.count('THREAD_TIMING_SUFFIX='),8)
        script=(ROOT/'general/general.cmd').read_text()
        self.assertIn('THREAD_TIMING_RTLOG=1',script)
        self.assertIn('THREAD_TIMING_WINDOW_MS=1000',script)
        self.assertIn('THREAD_TIMING_PORT=${ECMC_THREAD_TIMING_PORT}',script)

if __name__=='__main__':
    unittest.main()
