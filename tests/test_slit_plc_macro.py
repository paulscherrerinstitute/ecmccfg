"""Exercise real EPICS MSI expansion of the installed-layout slit PLC."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SlitPlcMacroTests(unittest.TestCase):
    def test_skip_softlim_variants(self):
        msi = shutil.which('msi')
        if not msi:
            self.skipTest('EPICS msi is required')
        source = ROOT/'plc_lib/master_slave/axis_kin_slit.plc_inc'
        fixture = ROOT/'tests/integration/slit/ioc/cfg/axis_main.plc'
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copyfile(source, Path(tmp)/source.name)
            for value in (None, 0, 1):
                with self.subTest(value=value):
                    macros = 'AX_CEN=12,AX_GAP=13,AX_LO=5,AX_HI=6'
                    if value is not None:
                        macros += ',SKIP_SOFTLIM='+str(value)
                    result = subprocess.run(
                        [msi, '-I', tmp, '-V', '-M', macros, str(fixture)],
                        check=True, capture_output=True, text=True)
                    expanded = result.stdout
                    self.assertNotIn('${', expanded)
                    guard = re.search(r'if\s*\(static\.disableDynamicSoftlimitCalcs\s+or\s+([01])\s*\)\s*\{\s*return\s*\[\]\s*;\s*\}', expanded)
                    self.assertIsNotNone(guard, expanded)
                    self.assertEqual(int(guard.group(1)), value or 0)
                    for statement in ('ax12.enc.actpos', 'ax13.enc.actpos',
                                      'ax5.traj.extsetpos', 'ax6.traj.extsetpos',
                                      'ax12.mon.ilockfwd', 'ax12.mon.ilockbwd',
                                      'ax13.mon.ilockfwd', 'ax13.mon.ilockbwd'):
                        self.assertIn(statement, expanded[:guard.start()])
                    for axis in (12, 13):
                        for field in ('lowsoftlim', 'highsoftlim',
                                      'lowsoftlimenable', 'highsoftlimenable'):
                            self.assertRegex(expanded[guard.end():],
                                             rf'ax{axis}\.mon\.{field}\s*:=')


if __name__ == '__main__':
    unittest.main()
