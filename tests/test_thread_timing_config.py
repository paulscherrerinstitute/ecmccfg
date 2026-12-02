"""Thread timing PV names and logger-only wiring."""
from pathlib import Path
import re
import unittest
ROOT=Path(__file__).resolve().parents[1]

class ThreadTiming(unittest.TestCase):
    def test_links(self):
        db=(ROOT/'db/core/ecmcGeneral.db').read_text()
        profile=(ROOT/'db/core/ecmcAsynProfile.db').read_text()
        names=re.findall(r'record\(ai,"\$\(P\)(MCU-Thd(?:Lat|Prd|Exe|Snd)(?:Min|Max))"\)',db)
        self.assertEqual(len(set(names)),8)
        self.assertEqual(db.count('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.'),9)
        self.assertIn('record(ai,"$(P)MCU-ThdExeAvg")',db)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.avg',db)
        self.assertIn('record(ai,"$(P)MCU-ThdExeNoCbAvg")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.noCallbacks.avg',profile)
        self.assertIn('record(ai,"$(P)MCU-ThdExeNoCbMax")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.noCallbacks.max',profile)
        self.assertIn('record(ai,"$(P)MCU-ThdExeNoCbCnt")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.noCallbacks.count',profile)
        self.assertIn('record(ai,"$(P)MCU-ThdExeCbAvg")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.callbacks.avg',profile)
        self.assertIn('record(ai,"$(P)MCU-ThdExeCbMax")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.callbacks.max',profile)
        self.assertIn('record(ai,"$(P)MCU-ThdExeCbCnt")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.execute.callbacks.count',profile)
        self.assertEqual(profile.count('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.'),42)
        self.assertIn('record(ai,"$(P)MCU-AsynProfile")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.profile.enabled',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynDispatchAvg")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.dispatch.avg',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynDispatchMax")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.dispatch.max',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynDispatchCnt")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.dispatch.count',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynScalarAvg")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.scalar.avg',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynScalarMax")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.scalar.max',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynEmptyCnt")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.scalar.empty.count',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynEmptyAvg")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.scalar.empty.avg',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynEmptyMax")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.scalar.empty.max',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynBusyCnt")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.scalar.busy.count',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynBusyAvg")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.scalar.busy.avg',profile)
        self.assertIn('record(ai,"$(P)MCU-AsynBusyMax")',profile)
        self.assertIn('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.scalar.busy.max',profile)
        for bucket in ('0to9','10to19','20to49','50to79','80plus'):
            for suffix, param in (('Cnt','count'),('ExeAvg','execute.avg'),('ExeMax','execute.max'),
                                  ('DispAvg','dispatch.avg'),('DispMax','dispatch.max'),('DispCnt','dispatch.count')):
                self.assertIn(f'record(ai,"$(P)MCU-AsynW{bucket}-{suffix}")',profile)
                self.assertIn(f'$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.asyn.workload.{bucket}.{param}',profile)
        self.assertNotRegex(db,r'MCU-(?:Asyn|ThdExe(?:NoCb|Cb))')
        self.assertEqual(len(re.findall(r'^record\(',profile,re.M)),48)
        self.assertEqual(profile.count('$(RTLOG_PORT=ecmcRTLog),0,$(TIMEOUT))ecmc.thread.'),48)
        import xml.etree.ElementTree as ET
        plot=ET.parse(ROOT/'qt/ecmcMain.ui').find('.//widget[@name="castripplot_3"]')
        self.assertEqual(plot.find('property[@name="channels"]/string').text.split(';'),
                         ['$(IOC):MCU-ThdExeMax','$(IOC):MCU-ThdExeMin','$(IOC):MCU-ThdExeAvg'])
        self.assertNotIn('THREAD_TIMING_PREFIX',db)
        script=(ROOT/'general/general.cmd').read_text()
        self.assertNotIn('THREAD_TIMING_RTLOG',script)
        self.assertIn("""ecmcEpicsEnvSetCalcTernary(ECMC_TEMP_ASYN_PROFILE_CMD,"'${ECMC_THREAD_ASYN_PROFILE=0}'='1'","","#- ")""",script)
        self.assertEqual(script.count('dbLoadRecords("ecmcAsynProfile.db"'),1)
        self.assertIn('${ECMC_TEMP_ASYN_PROFILE_CMD}dbLoadRecords("ecmcAsynProfile.db"',script)
        self.assertIn('${ECMC_TEMP_ASYN_PROFILE_CMD}ecmcFileExist("ecmcAsynProfile.db"',script)
        self.assertIn('epicsEnvUnset(ECMC_TEMP_ASYN_PROFILE_CMD)',script)
        self.assertIn('THREAD_TIMING_WINDOW_MS=100',script)
        self.assertIn('RTLOG_PORT=${ECMC_RTLOG_PORT=ecmcRTLog}',script)

if __name__=='__main__':
    unittest.main()
