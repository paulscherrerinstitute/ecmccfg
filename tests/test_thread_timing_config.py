"""Thread timing PV names and logger-only wiring."""
from pathlib import Path
import re
import unittest
ROOT=Path(__file__).resolve().parents[1]

class ThreadTiming(unittest.TestCase):
    def test_links(self):
        db=(ROOT/'db/core/ecmcGeneral.db').read_text()
        names=re.findall(r'record\(ai,"\$\(P\)(MCU-Thd(?:Lat|Prd|Exe|Snd)(?:Min|Max))"\)',db)
        self.assertEqual(len(set(names)),8)
        self.assertEqual(db.count('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.'),8)
        self.assertNotIn('THREAD_TIMING_PREFIX',db)
        script=(ROOT/'general/general.cmd').read_text()
        self.assertNotIn('THREAD_TIMING_RTLOG',script)
        self.assertIn('THREAD_TIMING_WINDOW_MS=1000',script)
        self.assertIn('RTLOG_PORT=${ECMC_RTLOG_PORT=ecmcRTLog}',script)

if __name__=='__main__':
    unittest.main()
