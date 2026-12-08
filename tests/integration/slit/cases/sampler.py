"""Continuous non-RT sampler acceptance through real EPICS records."""
from contextlib import contextmanager
import math
import time

from .base import SlitCase


class SamplerSession:
    def __init__(self, rig):
        self.rig = rig
        self.client = rig.client
        self.prefix = rig.prefix+'MCU-Sampler-'

    def put(self, field, value):
        self.client.put(self.prefix+field, value)

    def scalar(self, field):
        self.put(field+'.PROC', 1)
        return self.client.get(self.prefix+field)

    def waveform(self, field):
        value = self.client.pv(self.prefix+field).get(
            use_monitor=False, timeout=self.client.timeout)
        return [] if value is None else list(value)

    def source(self, slot, name):
        self.put('Source'+str(slot), list(name.encode('ascii'))+[0])

    def stop(self):
        if self.scalar('State') in (1, 2):
            self.put('Cmd', 0)
            self.rig.wait(lambda: self.scalar('State') in (3, 4, 5),
                          'continuous sampler stops', 5)
        # State can become terminal before the publisher releases its last
        # block; retry the idle acknowledgement rather than racing it.
        def release():
            try:
                self.put('Cmd', 2)
                return self.scalar('State') == 0
            except RuntimeError:
                return False
        self.rig.wait(release, 'sampler publisher releases session', 5)

    @contextmanager
    def configured(self, sources, divisor=1, publish_rate=10):
        self.assert_idle()
        saved = {key: self.client.get(self.prefix+key)
                 for key in ('Divisor', 'PublishRate', 'FrameMode')}
        names = {}
        for slot in range(1, 33):
            raw = self.waveform('Source'+str(slot))
            names[slot] = bytes(int(v) for v in raw).split(b'\0', 1)[0].decode('ascii')
        try:
            for slot in range(1, 33):
                self.source(slot, sources.get(slot, ''))
            self.put('Divisor', divisor)
            self.put('PublishRate', publish_rate)
            self.put('FrameMode', 1)
            yield
        finally:
            self.stop()
            for slot, name in names.items():
                self.source(slot, name)
            for key, value in saved.items():
                self.put(key, value)

    def assert_idle(self):
        if self.scalar('State') != 0:
            raise AssertionError('sampler must be idle before test')

    def start(self):
        previous = self.scalar('Session')
        self.put('Cmd', 1)
        self.rig.wait(lambda: self.scalar('Session') != previous
                      and self.scalar('State') in (1, 2),
                      'continuous sampler starts a fresh session', 5)
        return self.scalar('Session')

    def frames(self, slots, session, blocks=5, timeout=8):
        # Callback publication is staggered across channels. Match embedded
        # sequence IDs rather than assuming sequential CA reads are atomic.
        pending = {slot: {} for slot in slots}
        seen = set()
        result = []
        deadline = time.monotonic()+timeout
        while len(result) < blocks and time.monotonic() < deadline:
            self.rig.plant.check()
            for slot in slots:
                frame = self.waveform('Frame'+str(slot))
                if len(frame) <= 6 or frame[0] != session:
                    continue
                if not all(math.isfinite(v) for v in frame):
                    raise AssertionError('nonfinite sampler frame')
                seq = int(frame[1])
                if seq not in seen:
                    pending[slot][seq] = frame
            common = set.intersection(*(set(pending[s]) for s in slots))
            for seq in sorted(common):
                result.append([pending[s].pop(seq) for s in slots])
                seen.add(seq)
            if len(result) < blocks:
                time.sleep(.005)
        if len(result) < blocks:
            raise AssertionError(f'only {len(result)} matched sampler blocks, expected {blocks}')
        return result[:blocks]


class SamplerTests(SlitCase):
    def test_sampler_continuous_frames_and_rate(self):
        rig = self.rig
        sampler = SamplerSession(rig)
        # Duplicate source in widely separated callback groups, plus velocity.
        sources = {1: 'ax5.enc.actpos', 17: 'ax5.enc.actpos',
                   32: 'ax5.enc.actvel'}
        for divisor, publish, samples in ((1, 10, 100), (2, 20, 25)):
            with self.subTest(divisor=divisor), sampler.configured(sources, divisor, publish):
                session = sampler.start()
                self.assertEqual(sampler.scalar('Samples'), samples)
                self.assertAlmostEqual(sampler.scalar('Rate'), 1000/divisor)
                self.assertAlmostEqual(sampler.scalar('PublishRateAct'), publish)
                frames = sampler.frames(tuple(sources), session)
                for block in frames:
                    for frame in block:
                        self.assertEqual(len(frame), samples+6)
                        self.assertEqual(frame[:6], block[0][:6])
                        self.assertEqual(frame[3], 1000/divisor)
                        self.assertEqual(frame[4], divisor)
                    self.assertEqual(block[0][6:], block[1][6:])
                for before, after in zip(frames, frames[1:]):
                    delta = after[0][1]-before[0][1]
                    self.assertGreater(delta, 0)
                    self.assertEqual(after[0][2]-before[0][2], delta*samples*divisor)
                sampler.stop()
                sequence = sampler.scalar('Sequence')
                rig.assert_stays(lambda: sampler.scalar('State') == 0
                                 and sampler.scalar('Sequence') == sequence,
                                 'stopped sampler publishes no further blocks', .3)

    def test_sampler_all_32_channels(self):
        sampler = SamplerSession(self.rig)
        sources = {slot: 'ax5.enc.actpos' for slot in range(1, 33)}
        with sampler.configured(sources, publish_rate=5):
            session = sampler.start()
            blocks = sampler.frames(tuple(sources), session, blocks=2, timeout=15)
            for block in blocks:
                self.assertEqual(len(block[0]), 206)
                self.assertTrue(all(frame == block[0] for frame in block))

    def test_sampler_invalid_source_and_recovery(self):
        sampler = SamplerSession(self.rig)
        with sampler.configured({1: 'ax5.enc.actpos', 32: 'ax9999.invalid'}):
            previous = sampler.scalar('Session')
            try:
                sampler.put('Cmd', 1)
            except RuntimeError:
                pass
            self.rig.wait(lambda: sampler.scalar('InvalidChannel') == 32,
                          'invalid source reports actual slot', 5)
            self.assertEqual(sampler.scalar('State'), 0)
            self.assertEqual(sampler.scalar('Session'), previous)
            sampler.source(32, 'ax5.enc.actpos')
            session = sampler.start()
            self.assertEqual(sampler.scalar('InvalidChannel'), 0)
            for block in sampler.frames((1, 32), session, blocks=2):
                self.assertEqual(block[0], block[1])
