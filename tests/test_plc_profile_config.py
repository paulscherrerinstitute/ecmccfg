"""Check PLC timing record and panel channel consistency."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]

class TestPLCProfile(unittest.TestCase):
    def test_channels(self):
        db=(ROOT/'db/core/ecmcPlcProfile.db').read_text()
        records=set(re.findall(r'record\(\w+,"\$\(P\)PLC\$\(Index2Char\)-(Profile\w+)"\)',db))
        self.assertEqual(len(records),13)
        ui=ET.parse(ROOT/'qt/ecmcPLCxx.ui')
        channels={node.text.split('-')[-1] for node in ui.findall('.//property[@name="channel"]/string') if node.text and '-Profile' in node.text}
        self.assertEqual(records,channels)
        self.assertEqual(db.count('PORT=ecmcRTLog'),13)
        self.assertIn('PLC_PROFILE=1',(ROOT/'scripts/loadPLCFile.cmd').read_text())
        self.assertIn('sub_panel_height = 402',(ROOT/'qt/ecmc_start_plc_overview.py').read_text())

if __name__=='__main__':
    unittest.main()
