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
        src=(ROOT/'src/ecmcFastSampler.cpp').read_text()
        self.assertLess(src.index('if (!connected) return;'),src.index('dbLoadRecords('))
        self.assertIn('ecmccfgLoadSampler("ecmcFastSampler.db"',(ROOT/'startup.cmd').read_text())
if __name__=='__main__': unittest.main()
