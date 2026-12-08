"""Compare standalone ECB and Python/Jinja configuration generation."""
import copy
from decimal import Decimal
import difflib
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts/jinja2'
FIXTURES = ROOT / 'tests/fixtures/yaml_parity'


def commands(text):
    """Keep command order, quoted strings and macros; normalize numeric args."""
    result = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        # Only complete numeric arguments, not numbers inside PV names/macros.
        if line.startswith('ecmcConfigOrDie "Cfg.') or re.fullmatch(
                r'epicsEnvSet\(\w+,\s*[-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?\s*\)', line):
            line = re.sub(r'(?<=[,(])\s*([-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?)\s*(?=[,)])',
                          lambda m: format(Decimal(m[1]).normalize(), 'f'), line)
        if 'dbLoadRecords("ecmcAxisCtrlParams.db",' in line:
            line = re.sub(r'(,(?:KP|KI|KD|KFF)=)([-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?)(?=,)',
                          lambda m: m[1] + format(Decimal(m[2]).normalize(), 'f'), line)
        result.append(line)
    return result


class YamlParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ecb = shutil.which(os.environ.get('ECB', 'ecb'))
        if not cls.ecb:
            raise unittest.SkipTest('ECB is not installed; set ECB to the standalone executable')
        for dependency in ['yaml', 'jinja2', 'cerberus', 'yamllint']:
            if importlib.util.find_spec(dependency) is None:
                raise unittest.SkipTest(f'Missing Python dependency: {dependency}')
        import yaml
        cls.yaml = yaml

    def render(self, source, directory, schema='axis'):
        script, template = {'axis': ('axisYamlJinja2.py', 'axis_main.jinja2'),
                            'encoder': ('encYamlJinja2.py', 'add_encoder.jinja2'),
                            'plc': ('plcYamlJinja2.py', 'plc.jinja2')}[schema]
        outputs = []
        for name, argv in [
            ('python', [sys.executable, str(SCRIPTS / script), '-D', str(source),
                        '-T', str(SCRIPTS / 'templates'), '-o']),
            ('ecb', [self.ecb, '--yaml', str(source), '--schemafile',
                     str(SCRIPTS / 'ecbSchema.json'), '--schema', schema,
                     '--template', str(SCRIPTS / 'templates' / template),
                     '--templatedir', str(SCRIPTS / 'templates'), '--output']),
        ]:
            output = directory / (name + '.cmd')
            process = subprocess.run(argv + [str(output)], cwd=directory,
                                     capture_output=True, text=True, timeout=30)
            outputs.append((name, process, output.read_text() if output.exists() else ''))
        return outputs

    def compare(self, source, schema='axis'):
        with tempfile.TemporaryDirectory() as tmp:
            outputs = self.render(source, Path(tmp), schema)
            for name, process, output in outputs:
                self.assertEqual(process.returncode, 0, f'{name}: {process.stdout}\n{process.stderr}')
                self.assertTrue(commands(output), f'{name} generated no commands')
            python, ecb = (commands(item[2]) for item in outputs)
            self.assertEqual(python, ecb, '\n'.join(difflib.unified_diff(
                python, ecb, fromfile='Python/Jinja', tofile='ECB', lineterm='')))
            return python

    def test_axis_fixtures(self):
        for source in sorted(FIXTURES.glob('*.yaml')):
            with self.subTest(fixture=source.name):
                self.compare(source)

    def test_asyn_publication_groups(self):
        base = self.yaml.safe_load((FIXTURES / 'physical_csv.yaml').read_text())
        for group in (None, -1, 0, 1000, 2147483647):
            with self.subTest(group=group), tempfile.TemporaryDirectory() as tmp:
                document = copy.deepcopy(base)
                if group is not None:
                    document['axis']['asynGroup'] = group
                source = Path(tmp) / 'axis.yaml'
                source.write_text(self.yaml.safe_dump(document))
                generated = self.compare(source)
                lines = [line for line in generated if 'ECMC_ASYN_GROUP_AX' in line]
                expected = [] if group is None else [
                    f'epicsEnvSet(ECMC_ASYN_GROUP_AX${{ECMC_AXIS_NO}},{group})']
                self.assertEqual(lines, expected)

    def test_invalid_asyn_publication_groups(self):
        base = self.yaml.safe_load((FIXTURES / 'physical_csv.yaml').read_text())
        for group in (-2, 2147483648, 1.5, 'invalid'):
            with self.subTest(group=group), tempfile.TemporaryDirectory() as tmp:
                document = copy.deepcopy(base)
                document['axis']['asynGroup'] = group
                source = Path(tmp) / 'axis.yaml'
                source.write_text(self.yaml.safe_dump(document))
                for name, result, _ in self.render(source, Path(tmp)):
                    self.assertNotEqual(result.returncode, 0, name)

    def test_realtime_data_links(self):
        base = self.yaml.safe_load((FIXTURES / 'physical_csv.yaml').read_text())
        for source_name in ('plcs.plc0.static.position', 'ax2.enc.actpos',
                            '${ENC_SOURCE}', 'ec0.s3.Position'):
            with self.subTest(source=source_name), tempfile.TemporaryDirectory() as tmp:
                document = copy.deepcopy(base)
                document['encoder']['position'] = source_name
                document['input']['limit']['forward'] = '${LIMIT_SOURCE}'
                source = Path(tmp) / 'data-links.yaml'
                source.write_text(self.yaml.safe_dump(document))
                output = '\n'.join(self.compare(source))
                self.assertIn(f"('{source_name}' like 'plcs.*')", output)
                self.assertIn(f'Cfg.LinkDataToObject({source_name},ax${{ECMC_AXIS_NO}}.enc.actpos,0)', output)
                self.assertIn('Cfg.LinkEcEntryToObject', output)
                self.assertIn('Cfg.LinkDataToObject(${LIMIT_SOURCE},ax${ECMC_AXIS_NO}.mon.highlim,1)', output)
                self.assertIn('${ECMC_LINK_FALSE}ecmcGetSlaveIdFromEcPath', output)
                self.assertIn('${ECMC_LINK_TRUE}epicsEnvSet(ECMC_SID_TEMP,-1)', output)
                self.assertNotIn('ecmcExit', output)
                source.write_text(self.yaml.safe_dump(dict(encoder=document['encoder'])))
                output = '\n'.join(self.compare(source, 'encoder'))
                self.assertIn(f'Cfg.LinkDataToObject({source_name},ax${{ECMC_AXIS_NO}}.enc.actpos,0)', output)
                self.assertIn('${ECMC_LINK_FALSE}ecmcGetSlaveIdFromEcPath', output)

    def test_repository_yaml_smoke(self):
        manifest = ROOT / 'tests/fixtures/yaml_smoke.txt'
        for line in manifest.read_text().splitlines():
            if not line or line.startswith('#'):
                continue
            schema, relative_path = line.split(maxsplit=1)
            source = ROOT / relative_path
            with tempfile.TemporaryDirectory() as tmp:
                for name, result, output in self.render(source, Path(tmp), schema):
                    with self.subTest(file=relative_path, loader=name):
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        generated = commands(output)
                        self.assertTrue(generated, 'generated no IOC commands')
                        self.assertFalse(any(command.startswith('ecmcExit') for command in generated),
                                         'generated an IOC exit command:\n' + output)

    def test_defaults_and_explicit_homing(self):
        base = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
        minimal = {key: base[key] for key in ['axis', 'encoder', 'trajectory', 'input']}
        homing = copy.deepcopy(minimal)
        homing['homing'] = dict(type=1, position=0.0, velocity=dict(to=2.0, **{'from': 1.0}),
                                acceleration=5.0, deceleration=6.0, timeout=30)
        for name, document in [('defaults', minimal), ('homing', homing)]:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'axis.yaml'
                source.write_text(self.yaml.safe_dump(document))
                generated = self.compare(source)
                self.assertIn('epicsEnvSet(V_DRVL,0)', generated)
                self.assertIn('epicsEnvSet(V_DRVH,0)', generated)

    def test_velocity_difference_drive_delay_without_velocity_monitor(self):
        document = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
        # Keep this generated fixture focused on monitor rendering. Re-dumping
        # integer soft limits exposes an unrelated backend formatting difference
        # (plain epicsEnvSet versus an equivalent calculated zero).
        document.pop('softlimits')
        document['monitoring'].pop('velocity')
        document['monitoring']['velocityDifference'] = {
            'enable': True, 'max': .03,
            'time': {'trajectory': 1000, 'drive': 600},
        }
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'velocity-difference-only.yaml'
            source.write_text(self.yaml.safe_dump(document))
            generated = self.compare(source)
            text = '\n'.join(generated)
            self.assertIn('Cfg.SetAxisMonVelDiffTrajILDelay(${ECMC_AXIS_NO},1000)', text)
            self.assertIn('Cfg.SetAxisMonVelDiffDriveILDelay(${ECMC_AXIS_NO},600)', text)
            self.assertNotIn('Cfg.SetAxisMonMaxVelDriveILDelay', text)

    def test_binary_integer_boolean_flags(self):
        for value in (0, 1):
            document = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
            document.pop('softlimits', None)
            document['axis']['features'] = {'blockCom': value}
            document['monitoring']['target']['enable'] = value
            document['monitoring']['lag']['enable'] = value
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'boolean-flags.yaml'
                source.write_text(self.yaml.safe_dump(document))
                self.compare(source)

    def test_stall_enable_boolean_and_binary_integer(self):
        for value in (True, False, 0, 1):
            document = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
            document.pop('softlimits', None)
            document['monitoring']['stall'] = {
                'enable': value, 'time': {'timeout': 10000, 'factor': 5.0},
            }
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'stall.yaml'
                source.write_text(self.yaml.safe_dump(document))
                generated = '\n'.join(self.compare(source))
                self.assertIn(f'Cfg.SetAxisMonEnableStallMon(${{ECMC_AXIS_NO}},{int(value)})',
                              generated)
                self.assertIn('Cfg.SetAxisMonStallMinTimeOut(${ECMC_AXIS_NO},10000)', generated)
                self.assertIn('Cfg.SetAxisMonStallTimeFactor(${ECMC_AXIS_NO},5)', generated)

    def test_stall_enable_rejects_non_binary_integer(self):
        for value in (-1, 2):
            document = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
            document['monitoring']['stall'] = {'enable': value}
            with self.subTest(value=value), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                source = directory / 'invalid-stall.yaml'
                source.write_text(self.yaml.safe_dump(document))
                for name, result, _ in self.render(source, directory):
                    self.assertNotEqual(result.returncode, 0, name)
                    self.assertIn('stall', result.stdout + result.stderr)

    def test_omitted_lag_time_defaults_to_100_cycles(self):
        document = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
        document.pop('softlimits', None)
        lag = document['monitoring']['lag']
        lag['enable'] = True
        lag.pop('time')
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'lag.yaml'
            source.write_text(self.yaml.safe_dump(document))
            self.assertIn('ecmcConfigOrDie "Cfg.SetAxisMonPosLagTime(${ECMC_AXIS_NO},100)"',
                          self.compare(source))

    def test_monitoring_timing_accepts_milliseconds_and_cycles(self):
        base = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
        base.pop('softlimits', None)
        for modern in (False, True):
            document = copy.deepcopy(base)
            if modern:
                for key in ('lag', 'target', 'velocity'):
                    block = document['monitoring'][key]
                    block['timeMs'] = block.pop('time')
            with self.subTest(modern=modern), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'timing.yaml'
                source.write_text(self.yaml.safe_dump(document))
                generated = '\n'.join(self.compare(source))
                if modern:
                    self.assertIn('ceil(100*${ECMC_EC_SAMPLE_RATE}/1000)', generated)
                    self.assertIn('Cfg.SetAxisMonAtTargetTime(${ECMC_AXIS_NO},${ECMC_TMP_TIME_CYCLES})', generated)
                else:
                    self.assertIn('Cfg.SetAxisMonAtTargetTime(${ECMC_AXIS_NO},100)', generated)
                self.assertNotIn('uses cycles; prefer', generated)

    def test_millisecond_timing_conflict(self):
        document = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
        document.pop('softlimits', None)
        document['monitoring']['target']['timeMs'] = 100
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'conflict.yaml'
            source.write_text(self.yaml.safe_dump(document))
            generated = '\n'.join(self.compare(source))
            self.assertIn('Specify only one of monitoring.target.time and monitoring.target.timeMs', generated)
            self.assertIn('ecmcExit', generated)
            self.assertNotIn('Cfg.SetAxisMonAtTargetTime(', generated)

    def test_omitted_pid_gains_use_defaults(self):
        document = self.yaml.safe_load((FIXTURES / 'physical_csv.yaml').read_text())
        document['controller'] = dict(inner=dict(Kp=5, tol=.125))
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'pid.yaml'
            source.write_text(self.yaml.safe_dump(document))
            generated = self.compare(source)
            self.assertIn('ecmcConfigOrDie "Cfg.SetAxisCntrlKp(${ECMC_AXIS_NO},1)"', generated)
            self.assertIn('ecmcConfigOrDie "Cfg.SetAxisCntrlKi(${ECMC_AXIS_NO},0)"', generated)
            self.assertIn('ecmcConfigOrDie "Cfg.SetAxisCntrlKd(${ECMC_AXIS_NO},0)"', generated)
            self.assertIn('ecmcConfigOrDie "Cfg.SetAxisCntrlInnerParams(${ECMC_AXIS_NO},5,0,0,0.125)"', generated)
            output = '\n'.join(generated)
            self.assertRegex(output, r'ecmcAxisCtrlParams\.db.*KP=1,KI=0,KD=0,KFF=1,')
            self.assertIn("ECMC_MR_PCOF,'clamp(0.0,1.0/100.0,1.0)'", output)
            self.assertIn("ECMC_MR_ICOF,'clamp(0,0.0/100.0,1.0)'", output)
            self.assertIn("ECMC_MR_DCOF,'clamp(0,0.0/100.0,1.0)'", output)

    def test_pid_time_constants(self):
        base = self.yaml.safe_load((FIXTURES / 'physical_csv.yaml').read_text())
        for controller in (
            dict(Kp=10, TiMs=200, TdMs=5, inner=dict(Kp=5, TiMs=500, TdMs=0, tol=.01)),
            dict(Kp=10, TiMs=0, TdMs=0),
            dict(Kp=10, Ki=.05, Kd=50),
            dict(Kp=10, Ki=.05, TdMs=5),
        ):
            document = copy.deepcopy(base)
            document['controller'] = controller
            with self.subTest(controller=controller), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'pid.yaml'
                source.write_text(self.yaml.safe_dump(document))
                for name, process, output in self.render(source, Path(tmp)):
                    self.assertEqual(process.returncode, 0, name + process.stderr)
                    generated = '\n'.join(commands(output))
                    self.assertNotIn('ecmcExit', generated)
                    if controller.get('TiMs') == 200:
                        self.assertRegex(generated, r'10(?:\.0)?\*1000/\(200(?:\.0)?\*\$\{ECMC_EC_SAMPLE_RATE\}\)')
                        self.assertRegex(generated, r'5(?:\.0)?\*1000/\(500(?:\.0)?\*\$\{ECMC_EC_SAMPLE_RATE\}\)')
                        self.assertIn('KI=${ECMC_TMP_PID_KI},', generated)
                        self.assertIn("ECMC_MR_ICOF,'clamp(0,${ECMC_TMP_PID_KI}/100.0,1.0)'", generated)
                        self.assertGreater(generated.rindex('epicsEnvUnset(ECMC_TMP_PID_KI)'),
                                           generated.index('dbLoadRecords(ecmcMotorRecord.template,'))
                    if controller.get('TdMs') == 5:
                        self.assertRegex(generated, r'10(?:\.0)?\*5(?:\.0)?\*\$\{ECMC_EC_SAMPLE_RATE\}/1000')
                        self.assertIn('KD=${ECMC_TMP_PID_KD},', generated)
                        self.assertIn("ECMC_MR_DCOF,'clamp(0,${ECMC_TMP_PID_KD}/100.0,1.0)'", generated)
                        self.assertGreater(generated.rindex('epicsEnvUnset(ECMC_TMP_PID_KD)'),
                                           generated.index('dbLoadRecords(ecmcMotorRecord.template,'))
                    if controller.get('TiMs') == 0:
                        self.assertIn('Cfg.SetAxisCntrlKi(${ECMC_AXIS_NO},0)', generated)
                    if controller.get('TdMs') == 0:
                        self.assertIn('Cfg.SetAxisCntrlKd(${ECMC_AXIS_NO},0)', generated)

    def test_pid_time_constant_conflicts(self):
        for controller in (dict(Ki=0, TiMs=100), dict(Kd=0, TdMs=5),
                           dict(inner=dict(tol=.1, Ki=0, TiMs=100))):
            document = self.yaml.safe_load((FIXTURES / 'physical_csv.yaml').read_text())
            document['controller'] = controller
            with self.subTest(controller=controller), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / 'pid-conflict.yaml'
                source.write_text(self.yaml.safe_dump(document))
                for name, process, output in self.render(source, Path(tmp)):
                    self.assertEqual(process.returncode, 0, name + process.stderr)
                    self.assertIn('Specify only one', output)
                    self.assertIn('ecmcExit', output)

    def test_additional_encoder(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / 'encoder.yaml'
            source.write_text(self.yaml.safe_dump(dict(encoder=dict(
                type=1, bits=32, absBits=24, numerator=360, denominator=16777216,
                position='ec$(MASTER_ID).s$(ENC_SID).positionActual01'))))
            self.compare(source, 'encoder')

    def power_document(self):
        document = self.yaml.safe_load((FIXTURES/'physical_csv.yaml').read_text())
        document['encoder'].update(type=1, bits=32, absBits=26)
        document['monitoring'] = dict(target=dict(enable=True, tolerance=.01, time=100))
        return document

    def test_encoder_power_enabled_and_command_order(self):
        for standalone in (False, True):
            for high in (False, True):
                document = self.power_document()
                document['encoder']['power'] = dict(enable=True, output='ec0.s2.BO05.0',
                    activeHigh=high, startupDelay=.01, startupTimeout=.05, idleDelay=2.0)
                if standalone:
                    document = dict(encoder=document['encoder'])
                    document['encoder']['power']['backup'] = dict(encoder=1, maxPositionDifference=.02)
                with self.subTest(standalone=standalone, high=high), tempfile.TemporaryDirectory() as tmp:
                    source = Path(tmp)/'power.yaml'
                    source.write_text(self.yaml.safe_dump(document))
                    generated = self.compare(source, 'encoder' if standalone else 'axis')
                    def index(command):
                        return next(i for i, line in enumerate(generated) if command in line)
                    self.assertLess(index('Cfg.SetAxisEncPwrDelay(${ECMC_AXIS_NO},0)'),
                                    index('Cfg.SetAxisEncPwrTimeout('))
                    self.assertLess(index('Cfg.SetAxisEncPwrTimeout('),
                                    index('Cfg.SetAxisEncPwrDelay(${ECMC_AXIS_NO},0.01)'))
                    self.assertLess(index('Cfg.SetAxisEncPwrDelay(${ECMC_AXIS_NO},0.01)'),
                                    index('Cfg.SetAxisEncPwrEnable(${ECMC_AXIS_NO},1)'))
                    self.assertIn('Cfg.SetAxisEncPwrPol(${ECMC_AXIS_NO},'+str(int(high))+')',
                                  '\n'.join(generated))
                    self.assertIn('ec0.s2.BO05.0', '\n'.join(generated))
                    if standalone:
                        self.assertLess(index('Cfg.AddAxisEnc('), index('Cfg.SetAxisEncPwrEnable('))
                        self.assertLess(index('Cfg.SetAxisEncPwrEnable('), index('Cfg.SetAxisEncPwrBackup('))
                    else:
                        self.assertLess(index('Cfg.SetAxisMonAtTargetTol('), index('Cfg.SetAxisEncPwrEnable('))
                        self.assertFalse(any('SetAxisEncPwrBackup' in line for line in generated))

    def test_encoder_power_defaults_and_opt_out(self):
        for settings in (None, {}, dict(enable=False), dict(enable=True, output='ec0.s2.BO05.0')):
            document = self.power_document()
            if settings is not None: document['encoder']['power'] = settings
            with self.subTest(settings=settings), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp)/'power.yaml'
                source.write_text(self.yaml.safe_dump(document))
                generated = self.compare(source)
                power = [line for line in generated if 'Cfg.SetAxisEncPwr' in line]
                if settings is None:
                    self.assertEqual(power, [])
                elif not settings.get('enable', False):
                    self.assertEqual(power, ['ecmcConfigOrDie "Cfg.SetAxisEncPwrEnable(${ECMC_AXIS_NO},0)"'])
                else:
                    for expected in ('PwrDelay(${ECMC_AXIS_NO},0.1)', 'PwrTimeout(${ECMC_AXIS_NO},5)',
                                     'PwrOffDelay(${ECMC_AXIS_NO},2)', 'PwrPol(${ECMC_AXIS_NO},1)'):
                        self.assertTrue(any(expected in line for line in power), expected)

    def test_encoder_power_disabled_can_link_output_without_enabling(self):
        for standalone in (False, True):
            document = self.power_document()
            document['encoder']['power'] = dict(enable=False, output='ec0.s2.BO05.0')
            if standalone: document = dict(encoder=document['encoder'])
            with self.subTest(standalone=standalone), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp)/'disabled-power.yaml'
                source.write_text(self.yaml.safe_dump(document))
                generated = self.compare(source, 'encoder' if standalone else 'axis')
                linked = next(i for i, line in enumerate(generated) if 'ax${ECMC_AXIS_NO}.enc.power' in line)
                disabled = next(i for i, line in enumerate(generated) if 'Cfg.SetAxisEncPwrEnable(' in line)
                self.assertIn('ec0.s2.BO05.0', generated[linked])
                self.assertLess(linked, disabled)
                self.assertIn('Cfg.SelectAxisEncConfig(${ECMC_AXIS_NO},${ECMC_ENC_CFG_ID})',
                              '\n'.join(generated))
                self.assertEqual([line for line in generated if 'Cfg.SetAxisEncPwr' in line],
                                 ['ecmcConfigOrDie "Cfg.SetAxisEncPwrEnable(${ECMC_AXIS_NO},0)"'])

    def test_slit_ioc_yaml_settings_replace_startup_overrides(self):
        slit = ROOT/'tests/integration/slit'
        for fixture in ('ioc', 'ioc_hardware'):
            directory = slit/fixture
            startup = (directory/'startup.cmd').read_text()
            self.assertNotIn('Cfg.SetAxisDrvBrake', startup)
            self.assertNotIn('Cfg.SetAxisHome', startup)
            self.assertNotIn('.enc.power)', startup)
            for source in sorted((directory/'cfg').glob('*.yaml')):
                with self.subTest(fixture=fixture, yaml=source.name):
                    document = self.yaml.safe_load(source.read_text())
                    schema = 'axis' if 'axis' in document else 'encoder'
                    if source.name.startswith('profile_'):
                        # Hardware selectors are an opt-in Python/Jinja feature.
                        # Compare the actual profile output with the explicit
                        # legacy configuration, which must pass both loaders.
                        from test_motion_profile_parity import render as render_profile
                        legacy = source.with_name(source.name.removeprefix('profile_'))
                        drive = 14 if '_LO.' in source.name else 12
                        encoder = (9 if 'biss-c' in source.name else
                                   22 if 'el5102' in source.name else
                                   20 if 'el7062' in source.name else drive)
                        channel = 2 if encoder == 20 else 1
                        env = dict(ECMC_EC_MASTER_ID='0', M_ID='0',
                                   DRV_SLAVE=str(drive), ENC_SLAVE=str(encoder),
                                   ENC_SID=str(encoder), ENC_CH=f'{channel:02d}',
                                   ENC_CHANNEL=f'{channel:02d}', ENC_PWR_CH='04')
                        for sid, component, script in (
                                (9, 'EL5042', 'EL5042'),
                                (12, 'EL7031', 'EL7031'),
                                (14, 'EL7041', 'EL7041-0052'),
                                (20, 'EL7062', 'EL7062_OPT'),
                                (22, 'EL5102', 'EL5102')):
                            env[f'ECMC_HW_M0_S{sid}'] = component
                            env[f'ECMC_HW_SCRIPT_M0_S{sid}'] = script
                        self.compare(legacy, schema)
                        generated = render_profile(source, env)
                        self.assertTrue(generated)
                        self.assertFalse(any(line.strip() == 'ecmcExit' for line in generated))
                        # Compare independent explicit and profile renderings;
                        # the profile may additionally configure diagnostic bits.
                        explicit = render_profile(legacy, env)
                        profile_links = [line for line in generated if
                                         'Cfg.Link' in line]
                        for line in explicit:
                            if 'Cfg.Link' in line:
                                self.assertIn(line, profile_links)
                        continue
                    generated = self.compare(source, schema)
                    text = '\n'.join(generated)
                    if source.name.startswith('axis_ax'):
                        label = '01' if '_LO.' in source.name else '02'
                        self.assertIn(f'ec0.s5.binaryOutput{label}', text)
                        self.assertIn('Cfg.SetAxisDrvBrakeEnable(${ECMC_AXIS_NO},1)', text)
                        self.assertIn('Cfg.SetAxisDrvBrakeOpenDelayTime(${ECMC_AXIS_NO},250)', text)
                        self.assertIn('Cfg.SetAxisDrvBrakeCloseAheadTime(${ECMC_AXIS_NO},200)', text)
                        if fixture == 'ioc':
                            self.assertIn('s$(DRV_SLAVE).driveStatus01.13', text)
                            self.assertIn('Cfg.SetAxisHomeSwitchEnable(${ECMC_AXIS_NO},1)', text)
                        else:
                            self.assertNotIn('Cfg.SetAxisHomeSwitchEnable(${ECMC_AXIS_NO},1)', text)
                            self.assertNotIn('.mon.homesensor', text)
                    if fixture == 'ioc' and (source.name.startswith('axis_ax') or source.name == 'biss-c.yaml'):
                        self.assertIn('Cfg.SetAxisHomeSeqId(${ECMC_AXIS_NO},1)', text)
                        self.assertIn('Cfg.SetAxisSeqTimeout(${ECMC_AXIS_NO},12)', text)
                        self.assertIn('Cfg.SetAxisHomeLatchCountOffset(${ECMC_AXIS_NO},1)', text)
                        self.assertIn('Cfg.SetAxisHomePostMoveEnable(${ECMC_AXIS_NO},0)', text)
                    if fixture == 'ioc' and source.name == 'biss-c.yaml':
                        self.assertIn('ec0.s5.binaryOutput${ENC_PWR_CH}', text)
                        self.assertIn('Cfg.SetAxisEncPwrEnable(${ECMC_AXIS_NO},0)', text)
                        self.assertNotIn('Cfg.SetAxisEncPwrEnable(${ECMC_AXIS_NO},1)', text)
                    if fixture == 'ioc' and source.name.startswith('axis_vax'):
                        self.assertIn('Cfg.SetAxisMonSlvCtrlDbTol(${ECMC_AXIS_NO},0.005)', text)
                        self.assertIn('Cfg.SetAxisMonSlvCtrlDbTime(${ECMC_AXIS_NO},600)', text)
            if fixture == 'ioc':
                self.assertIn('ENC_CH=01,ENC_PWR_CH=04', startup)
                self.assertIn('ENC_CH=02,ENC_PWR_CH=03', startup)

    def test_encoder_power_schema_rejects_bad_values(self):
        settings = [dict(enable='not-a-boolean'), dict(startupDelay=-1), dict(startupTimeout=-1),
                    dict(idleDelay=-1), dict(activeHigh='not-a-boolean'), dict(output=17),
                    dict(backup=dict(encoder=0, maxPositionDifference=.02)),
                    dict(backup=dict(encoder=9, maxPositionDifference=.02)),
                    dict(backup=dict(encoder=1)),
                    dict(backup=dict(encoder=1, maxPositionDifference=-1))]
        for power in settings:
            document = self.power_document()
            document['encoder']['power'] = power
            with self.subTest(power=power), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp)/'bad-power.yaml'
                source.write_text(self.yaml.safe_dump(document))
                for name, result, _ in self.render(source, Path(tmp)):
                    self.assertNotEqual(result.returncode, 0, name+' accepted '+str(power))
                    self.assertIn('power', result.stdout+result.stderr)

    def test_encoder_power_startup_guards(self):
        for change, diagnostic in (({}, 'output'), (dict(startupDelay=5, startupTimeout=5), 'startupTimeout'),
                                    (dict(backup=dict(encoder=1,maxPositionDifference=0)), 'maxPositionDifference'),
                                    (dict(incremental=True), 'absolute encoder')):
            document = self.power_document()
            power = dict(enable=True, output='ec0.s2.BO05.0')
            if not change: del power['output']
            elif change.get('incremental'): document['encoder']['type'] = 0
            else: power.update(change)
            document['encoder']['power'] = power
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp)/'guard.yaml'
                source.write_text(self.yaml.safe_dump(document))
                for name, result, output in self.render(source, Path(tmp)):
                    self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                    self.assertIn('ecmcExit', output, name)
                    self.assertIn(diagnostic, output)
                    self.assertNotIn('Cfg.SetAxisEncPwrEnable(${ECMC_AXIS_NO},1)', output)

    def test_axis_plc_file_and_inline_code(self):
        document = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            plc = directory / 'axis.plc'
            plc.write_text('\nax$(AX_ID).enc.actpos:=ax1.enc.actpos;\n')
            document['plc'] = dict(enable=True, file=str(plc),
                                   code=['ax$(AX_ID).traj.setpos:=ax1.traj.setpos;'])
            source = directory / 'axis.yaml'
            source.write_text(self.yaml.safe_dump(document))
            generated = self.compare(source)
            expressions = [line for line in generated if 'Cfg.AppendAxisPLCExpr(' in line]
            self.assertEqual(len(expressions), 2)
            self.assertIn('enc.actpos:=ax1.enc.actpos|', expressions[0])
            self.assertIn('traj.setpos:=ax1.traj.setpos|', expressions[1])

    def test_plc_file_comment_policy_difference(self):
        # ECB 1.6.0 retains file comments; Python's readPlcFile strips them.
        document = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            plc = directory / 'comment.plc'
            plc.write_text('# parity comment\nax1.enc.actpos:=0;\n')
            document['plc'] = dict(enable=True, file=str(plc))
            source = directory / 'axis.yaml'
            source.write_text(self.yaml.safe_dump(document))
            outputs = self.render(source, directory)
            for name, process, _ in outputs:
                self.assertEqual(process.returncode, 0, f'{name}: {process.stderr}')
            python, ecb = (commands(item[2]) for item in outputs)
            comment = 'ecmcConfigOrDie "Cfg.AppendAxisPLCExpr(${ECMC_AXIS_NO})=# parity comment"'
            self.assertNotIn(comment, python)
            self.assertEqual(ecb.count(comment), 1)
            self.assertEqual(python, [line for line in ecb if line != comment])

    def test_invalid_configs_rejected_by_both(self):
        base = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
        missing = copy.deepcopy(base)
        del missing['trajectory']
        wrong_type = copy.deepcopy(base)
        wrong_type['trajectory']['axis']['velocity'] = ['not', 'a', 'number']
        for name, document, diagnostic in [('missing-trajectory', missing, 'trajectory'),
                                           ('wrong-type', wrong_type, 'velocity')]:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                source = directory / 'invalid.yaml'
                source.write_text(self.yaml.safe_dump(document))
                for generator, process, _ in self.render(source, directory):
                    self.assertNotEqual(process.returncode, 0, f'{generator} accepted {name}')
                    # An unrelated startup crash must not count as validation.
                    self.assertIn(diagnostic, process.stdout + process.stderr,
                                  f'{generator} failed without identifying the invalid field')

    def test_unknown_key_policy_difference(self):
        # Python deliberately uses purge_unknown=True; ECB rejects typos.
        # Keep this difference visible rather than claiming full validation parity.
        document = self.yaml.safe_load((FIXTURES / 'virtual_monitoring.yaml').read_text())
        document['axis']['misspelledOption'] = True
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / 'unknown.yaml'
            source.write_text(self.yaml.safe_dump(document))
            python, ecb = self.render(source, directory)
            self.assertEqual(python[1].returncode, 0, python[1].stderr)
            self.assertNotEqual(ecb[1].returncode, 0, 'ECB unexpectedly accepted an unknown key')
            self.assertIn('misspelledOption', ecb[1].stdout + ecb[1].stderr)


class CommandComparisonTests(unittest.TestCase):
    def test_equivalent_number_formatting(self):
        self.assertEqual(commands('# comment\n ec mc\n'), ['ec mc'])
        self.assertEqual(commands('ecmcConfigOrDie "Cfg.SetAxisHomeAcc(${AX},20)"'),
                         commands('ecmcConfigOrDie "Cfg.SetAxisHomeAcc(${AX}, 2e1)"'))
        self.assertEqual(commands('epicsEnvSet(ACC,20.0)'), commands('epicsEnvSet(ACC,20)'))

    def test_meaningful_changes_are_not_hidden(self):
        for before, after in [
            ('epicsEnvSet(ACC,20)', 'epicsEnvSet(ACC,21)'),
            ('epicsEnvSet(NAME,"motor (20.0)")', 'epicsEnvSet(NAME,"motor (20)")'),
            ('ecmcConfigOrDie "Cfg.SetAxisHomeAcc(${AX=1},20)"',
             'ecmcConfigOrDie "Cfg.SetAxisHomeAcc(${AX=2},20)"'),
            ('first\nsecond', 'second\nfirst'),
        ]:
            with self.subTest(before=before):
                self.assertNotEqual(commands(before), commands(after))


if __name__ == '__main__':
    unittest.main()
