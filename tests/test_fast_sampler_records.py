from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class SamplerRecords(unittest.TestCase):
    def test_channel_contract(self):
        db=(ROOT/'db/core/ecmcFastSampler.db').read_text()
        for i in range(1,33):
            self.assertIn(f'MCU-Sampler-Source{i}"',db)
            self.assertIn(f'MCU-Sampler-Data{i}"',db)
        self.assertEqual(db.count('field(NELM, "65536")'),32)
    def test_optional_port_detection(self):
        startup=(ROOT/"startup.cmd").read_text()
        self.assertIn('${ECMC_FAST_SAMPLER_LOAD=#-}dbLoadRecords("ecmcFastSampler.db"',startup)
        self.assertFalse((ROOT/"src/ecmcFastSampler.cpp").exists())
        self.assertFalse((ROOT/"dbd/ecmcFastSampler.dbd").exists())
if __name__=='__main__': unittest.main()
