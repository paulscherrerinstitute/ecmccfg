"""Read-only CA observations for independently occurring DS402 events."""
import argparse
import time
from typing import NamedTuple

from slit.rig import Client


class Sample(NamedTuple):
    online: bool
    command: bool
    enabled: bool
    busy: bool
    velocity: float
    position: float
    error: int
    following: bool = False
    master_busy: bool = False


class Recovery:
    def __init__(self, event, phase, tolerance):
        self.event, self.phase, self.tolerance = event, phase, tolerance
        self.state = 'waiting for event'
        self.previous = None

    def update(self, now, s):
        prev, self.previous = self.previous, s
        if self.state == 'waiting for event':
            if not prev or not prev.online or prev.error:
                return False
            pending = prev.command and not prev.enabled
            moving = prev.enabled and prev.busy and abs(prev.velocity) > .005
            if self.phase == 'master':
                moving = moving and prev.following and prev.master_busy
            if not (pending if self.phase == 'enable' else moving):
                return False
            if self.event == 'bus':
                if s.online:
                    return False
            elif not s.online or s.error != 0x14655:
                return False
            self.state = 'waiting for disabled standstill'
            self.deadline = now + 5
        idle = (not s.command and not s.enabled and not s.busy and
                abs(s.velocity) < .005 and not s.master_busy)
        if self.state == 'waiting for disabled standstill':
            if now > self.deadline:
                raise AssertionError(f'failed to stop and disable: {s}')
            if not idle:
                return False
            self.position = s.position
            self.state = 'waiting for recovery'
        if not idle or abs(s.position-self.position) > self.tolerance:
            raise AssertionError(f'unexpected restart or displacement: {s}')
        if self.state == 'waiting for recovery':
            if not s.online or s.error:
                return False
            self.state = 'checking no replay'
            self.deadline = now + 1
        if not s.online or s.error:
            raise AssertionError(f'recovery lost: {s}')
        return now >= self.deadline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', required=True)
    parser.add_argument('--fixture', required=True, choices=('sim', 'hardware'))
    parser.add_argument('--event', required=True, choices=('bus', 'fault'))
    parser.add_argument('--phase', required=True, choices=('enable', 'motion', 'master'))
    parser.add_argument('--timeout', type=int, default=120)
    args = parser.parse_args()
    sim = args.fixture == 'sim'
    if sim and args.phase == 'master':
        parser.error('SIMSLIT PROBE is independent of the blade group')
    from epics import PV
    client = Client(PV)
    def read(key):
        return client.get(args.prefix+key)
    axis = 'PROBE' if sim else 'TR_HI'
    if (read('MCU-Cfg-Sim-Mode') != int(sim)
            or read('SIM:SlitTest:Schema' if sim else 'HardwareSlitTest:Schema') != (5 if sim else 2)
            or read(axis+'-Id') != (7 if sim else 6)):
        raise RuntimeError('wrong DS402 fixture')
    check = Recovery(args.event, args.phase, .003 if sim else .015)
    deadline = time.monotonic()+args.timeout
    while time.monotonic() < deadline:
        online = bool(read('m0-Stat-OK'))
        if not sim:
            online = online and bool(read('m0s019-Operational'))
        fields = [read(axis+k) for k in ('-EnaCmd-RB', '-EnaAct', '-Busy', '-VelAct', '-PosAct', '-ErrId')]
        master = args.phase == 'master'
        sample = Sample(online, *fields, master and read(axis+'-TrjSrcTyp-RB') == 1,
                        master and any(read(a+'-Busy') for a in ('CENTERY', 'GAPY')))
        if check.update(time.monotonic(), sample):
            print('Observed disabled standstill through recovery and one second without replay')
            return
        time.sleep(.02)
    raise TimeoutError(check.state)


if __name__ == '__main__':
    main()
