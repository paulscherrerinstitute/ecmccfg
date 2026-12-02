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
        self.assertEqual(db.count('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.'),15)
        self.assertIn('record(ai,"$(P)MCU-ThdExeAvg")',db)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.avg',db)
        self.assertIn('record(ai,"$(P)MCU-ThdExeNoCbAvg")',db)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.noCallbacks.avg',db)
        self.assertIn('record(ai,"$(P)MCU-ThdExeNoCbMax")',db)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.noCallbacks.max',db)
        self.assertIn('record(ai,"$(P)MCU-ThdExeNoCbCnt")',db)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.noCallbacks.count',db)
        self.assertIn('record(ai,"$(P)MCU-ThdExeCbAvg")',db)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.callbacks.avg',db)
        self.assertIn('record(ai,"$(P)MCU-ThdExeCbMax")',db)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.callbacks.max',db)
        self.assertIn('record(ai,"$(P)MCU-ThdExeCbCnt")',db)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.callbacks.count',db)
        import xml.etree.ElementTree as ET
        plot=ET.parse(ROOT/'qt/ecmcMain.ui').find('.//widget[@name="castripplot_3"]')
        self.assertEqual(plot.find('property[@name="channels"]/string').text.split(';'),
                         ['$(IOC):MCU-ThdExeMax','$(IOC):MCU-ThdExeMin','$(IOC):MCU-ThdExeAvg'])
        self.assertNotIn('THREAD_TIMING_PREFIX',db)
        script=(ROOT/'general/general.cmd').read_text()
        self.assertNotIn('THREAD_TIMING_RTLOG',script)
        self.assertIn('THREAD_TIMING_WINDOW_MS=100',script)
        self.assertIn('RTLOG_PORT=${ECMC_RTLOG_PORT=ecmcRTLog}',script)

if __name__=='__main__':
    unittest.main()
