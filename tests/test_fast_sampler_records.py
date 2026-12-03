from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class SamplerRecords(unittest.TestCase):
    def test_channel_contract(self):
        db=(ROOT/'db/core/ecmcFastSampler.db').read_text()
        for i in range(1,33):
            self.assertIn(f'MCU-Sampler-Source{i}"',db)
            self.assertIn(f'MCU-Sampler-Data{i}"',db)
        self.assertEqual(db.count('field(NELM, "4096")'),32)
        self.assertEqual(db.count('field(SCAN, "I/O Intr")'),64)
        self.assertEqual(db.count('field(NELM, "4102")'),32)
        for i in range(1,33):
            self.assertIn(f'field(INP, "@asyn(ecmcSampler,0,5)SAMPLER_FRAME{i}")',db)
        for param in ("PUBLISH_RATE", "PUBLISH_RATE_ACT", "SEQUENCE", "FIRST_CYCLE", "DROPPED"):
            self.assertIn(f"SAMPLER_{param}",db)
        self.assertEqual(db.count('field(DTYP, "asynOctetWrite")'),32)
        for i in range(1,33):
            self.assertIn(f'record(waveform,"$(P)MCU-Sampler-Source{i}")',db)
            self.assertIn(f'field(INP, "@asyn(ecmcSampler,0,5)SAMPLER_SOURCE{i}")',db)
    def test_hw_options_constant_link(self):
        db=(ROOT/"db/core/ecmcEcSlave.template").read_text()
        self.assertIn('field(INP,["${HWOptions=}"])',db)
        self.assertNotIn('field(VAL,"${HWOptions=}")',db)
    def test_optional_port_detection(self):
        startup=(ROOT/"startup.cmd").read_text()
        self.assertIn('${ECMC_FAST_SAMPLER_LOAD=#-}dbLoadRecords("ecmcFastSampler.db"',startup)
        self.assertFalse((ROOT/"src/ecmcFastSampler.cpp").exists())
        self.assertFalse((ROOT/"dbd/ecmcFastSampler.dbd").exists())
if __name__=='__main__': unittest.main()
