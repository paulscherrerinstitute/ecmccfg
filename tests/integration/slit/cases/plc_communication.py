"""Live PLC mailbox, long command transport and passive diagnostic protocol."""
import time
from .base import SlitCase


class PLCCommunicationTests(SlitCase):
    local = 'static.long_variable_name_for_testing'
    global_name = 'global.slitCommunicationTest'

    def command(self, command):
        client, prefix = self.rig.client, self.rig.prefix
        self.assertLess(len(command.encode('ascii')), 512)
        client.put(prefix+'MCU-CmdLong.BOUT', list(command.encode('ascii'))+[0])
        result = client.pv(prefix+'MCU-CmdLong.AINP').get(
            as_string=True, use_monitor=False, timeout=client.timeout)
        self.assertIsNotNone(result)
        return str(result).strip()

    def echo(self, name):
        field = 'echo' if name == self.local else 'globalEcho'
        return self.rig.client.get(self.rig.prefix+'SIM:SlitTest:PLC:'+field)

    def write(self, name, value):
        token = int(self.command('GetPLCWriteToken()'))+1
        self.assertEqual(self.command(f'WritePLCVarOnce(2,{name},{value:.17g},{token})'), 'OK')
        def applied():
            status = int(self.command(f'GetPLCWriteStatus({token})'))
            self.assertIn(status, (1, 2, 3))
            return status == 3
        self.rig.wait(applied, 'PLC mailbox applies token '+str(token), 3)
        self.rig.wait(lambda: abs(self.echo(name)-value) <= max(1e-12, abs(value)*1e-12),
                      'PLC execution echoes applied scalar', 3)
        return token

    def test_plc_long_scalar_writes(self):
        for name in (self.local, self.global_name):
            original = self.echo(name)
            try:
                for value in (0., 1., 100000., -100000., .123456789012, -1e-8, 1e12):
                    with self.subTest(name=name, value=value):
                        token = self.write(name, value)
                        self.assertEqual(int(self.command(f'GetPLCWriteStatus({token})')), 3)
            finally:
                self.write(name, original)

    def test_plc_write_during_motion(self):
        rig = self.rig
        original = self.echo(self.local)
        velocity = rig.get('TR_LO', '.VELO')
        try:
            rig.put('TR_LO', '.VELO', .05)
            complete = rig.start_move('TR_LO', .45)
            rig.wait(lambda: rig.get('TR_LO', '-PosAct') > .02,
                     'physical move active before PLC requests', 5)
            for value in (100000., -100000., .125):
                self.write(self.local, value)
                self.assertEqual(rig.get('TR_LO', '-Busy'), 1)
                self.assertFalse(complete.is_set())
                self.assertAlmostEqual(rig.get('TR_LO', '.VAL'), .45, delta=.001)
                for a in rig.names:
                    rig.check_native_error(a)
            rig.wait(lambda: complete.is_set() and rig.get('TR_LO', '.DMOV') == 1
                     and abs(rig.get('TR_LO', '-PosAct')-.45) < .015,
                     'motion completes original target after PLC writes', 20)
            rig.move('TR_LO', 0)
        finally:
            rig.stop_all()
            rig.put('TR_LO', '.VELO', velocity)
            self.write(self.local, original)

    def diagnostic(self, token):
        client, prefix = self.rig.client, self.rig.prefix+'PLC02-'
        # The shared diagnostic service admits one request per second.
        time.sleep(1.1)
        client.put(prefix+'DiagCmd', token)
        def ready():
            client.put(prefix+'DiagStat.PROC', 1)
            return client.get(prefix+'DiagStat') == token
        self.rig.wait(ready, 'matching PLC diagnostic token', 5)
        client.put(prefix+'DiagData.PROC', 1)
        raw = client.pv(prefix+'DiagData').get(use_monitor=False, timeout=client.timeout)
        self.assertIsNotNone(raw)
        payload = bytes(int(v)&255 for v in raw)
        self.assertEqual(len(payload), client.get(prefix+'DiagData.NORD'))
        return payload

    def test_plc_metadata_and_snapshot_waveform(self):
        token = int(time.monotonic()*1000)%2000000000+1
        payload = self.diagnostic(token)
        header, length, body = payload.split(b'\n', 2)
        self.assertEqual(header, f'ECMCPLC1 {token}'.encode())
        size = int(length)
        self.assertEqual(body[size:size+1], b'\n')
        self.assertIn(self.local.encode(), body[:size])
        variables = [line.decode().split('\t', 1) for line in body[size+1:].splitlines()]
        index = variables.index(['L', self.local])
        original = self.echo(self.local)
        try:
            self.write(self.local, 100000.125)
            page = index//32
            snapshot_token = -(64*(token%30000000+1)+page)
            snapshot = self.diagnostic(snapshot_token)
            header, *rows = snapshot.decode().splitlines()
            magic, received, start, count = header.split()
            self.assertEqual(magic, 'ECMCPLCV1')
            self.assertEqual(int(received), snapshot_token)
            self.assertEqual(int(start), page*32)
            self.assertEqual(int(count), len(rows))
            self.assertTrue(0 < len(rows) <= 32)
            self.assertAlmostEqual(float(rows[index%32]), 100000.125)
        finally:
            self.write(self.local, original)
