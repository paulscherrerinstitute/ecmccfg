"""Exercise automatic sequence creation policy without IOC or hardware."""
from pathlib import Path
import unittest
from test_ex72xx_opt import arguments, expand, expression

ROOT = Path(__file__).resolve().parents[1]


class DefaultMotionSequenceTests(unittest.TestCase):
    def test_inventory_order(self):
        source = (ROOT / 'scripts/setAppMode.cmd').read_text()
        general = (ROOT / 'general/general.cmd').read_text()
        add = (ROOT / 'scripts/addMotionSequence.cmd').read_text()
        self.assertLess(source.index('addMotionSequence.cmd'),
                        source.index('${SCRIPTEXEC} ${ECMC_CONFIG_ROOT}general.cmd'))
        self.assertIn('MOTION_SEQ_COUNT=${ECMC_MOTION_SEQ_COUNT=0}', general)
        self.assertIn('ecmcEpicsEnvSetCalc(ECMC_MOTION_SEQ_COUNT, "$(ECMC_MOTION_SEQ_COUNT=0)+1")', add)

    def test_startup_policy(self):
        source = (ROOT / 'scripts/setAppMode.cmd').read_text()
        block = source.split('#- Default commissioning sequence', 1)[1].split(
            'ecmcFileExist("${ECMC_CONFIG_ROOT}general.cmd",1)', 1)[0].splitlines()[1:]
        for enabled in (None, '0', '1'):
            for registered in (0, 1):
                for core_count in ('0', '1', '16', 'Error: 1'):
                    with self.subTest(enabled=enabled, registered=registered,
                                      core_count=core_count):
                        env = dict(ECMC_MOTION_SEQ_COUNT=str(registered),
                                   ECMC_CONFIG_RETURN_VAL='0',
                                   SCRIPTEXEC='iocshLoad', ECMC_CONFIG_ROOT='')
                        if enabled is not None:
                            env['ECMC_DEFAULT_SEQUENCE'] = enabled
                        calls = []
                        for raw in block:
                            line = expand(raw, env).strip()
                            if not line or line.startswith('#'):
                                continue
                            if line.startswith('ecmcEpicsEnvSetCalcTernary('):
                                args = arguments(line.split('(', 1)[1][:-1])
                                env[args[0]] = args[2] if expression(args[1]) else args[3]
                            elif line == 'ecmcConfig "GetMotionSeqCount()"':
                                calls.append('probe')
                                env['ECMC_CONFIG_RETURN_VAL'] = core_count
                            elif line.startswith('iocshLoad addMotionSequence.cmd '):
                                self.assertIn('SEQ_ID=0,MAX_STEPS=32,RECORD_PREFIX=UserSequence-', line)
                                calls.append('create')
                            elif line.startswith('epicsEnvUnset('):
                                env.pop(line.split('(', 1)[1][:-1], None)
                            else:
                                self.fail(line)
                        expected = []
                        if enabled != '0' and not registered:
                            expected.append('probe')
                            if core_count == '0':
                                expected.append('create')
                        self.assertEqual(calls, expected)
                        self.assertNotIn('ECMC_DEFAULT_SEQ_PROBE', env)
                        self.assertNotIn('ECMC_DEFAULT_SEQ_CREATE', env)


if __name__ == '__main__':
    unittest.main()
