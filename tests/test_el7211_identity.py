"""Regression for independent EL7211-9014 identity with shared CSV templates."""
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
HW = ROOT / 'hardware/Beckhoff_7XXX'
DB = ROOT / 'db/Beckhoff_7XXX'


class EL7211IdentityTests(unittest.TestCase):
    def test_identity_and_unchanged_pdo_mapping(self):
        legacy = (HW / 'EL/ecmcEL7211-0010.cmd').read_text()
        corrected = (HW / 'EL/ecmcEL7211-9014.cmd').read_text()
        self.assertRegex(corrected, r'epicsEnvSet\("ECMC_EC_HWTYPE"\s*,?\s*"EL7211-9014"\)')
        for key in ('ECMC_EC_VENDOR_ID', 'ECMC_EC_PRODUCT_ID', 'ECMC_EC_COMP_TYPE'):
            pattern = rf'epicsEnvSet\("{key}"\s*,?\s*"([^"]+)"\)'
            self.assertEqual(re.search(pattern, corrected)[1], re.search(pattern, legacy)[1])
        for source in (legacy, corrected):
            self.assertIn('ecmcEX72XX_CSV.cmd', source)
        commands = lambda source: re.findall(r'^\s*ecmcConfigOrDie\s+"([^"]+)"', source, re.M)
        self.assertEqual(commands(corrected), commands(legacy))
        self.assertEqual((DB / 'ecmcEL7211-9014.substitutions').read_text(),
                         (DB / 'ecmcEL7211-0010.substitutions').read_text())

    def test_expanded_database_preserves_records_and_links(self):
        msi = shutil.which('msi')
        if not msi:
            self.skipTest('EPICS msi required')
        def database(hardware):
            macros = ('ECMC_P=TEST:,PORT=ECMC,ADDR=0,TIMEOUT=1,MASTER_ID=0,'
                      'SLAVE_POS=1,HWTYPE=' + hardware)
            result = subprocess.run([msi, '-I', str(DB), '-M', macros,
                                     '-S', str(DB / ('ecmc'+hardware+'.substitutions'))],
                                    capture_output=True, text=True, check=True)
            self.assertEqual(result.stderr, '')
            self.assertNotRegex(result.stdout, r'\$[({]')
            return result.stdout
        old, new = database('EL7211-0010'), database('EL7211-9014')
        self.assertEqual(old.replace('EL7211-0010', 'EL7211-9014'), new)
        names = re.findall(r'record\(\w+,\s*"([^"]+)"', new)
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue({'TEST:Drv01-Cmd', 'TEST:Drv01-Stat', 'TEST:Drv01-Spd',
                         'TEST:Enc01-PosAct'} <= set(names))
        common = (HW / 'ecmcEX72XX_CSV.cmd').read_text()
        fields = set(re.findall(r'Cfg\.EcAddEntryDT\([^\n]*,(\w+)\)', common))
        links = set(re.findall(r'/ec0\.s1\.(\w+)[?=]', new))
        self.assertEqual(links, {'driveControl01', 'driveStatus01',
                                 'velocitySetpoint01', 'positionActual01'})
        self.assertLessEqual(links, fields)


if __name__ == '__main__':
    unittest.main()
