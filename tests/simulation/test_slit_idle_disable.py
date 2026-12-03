"""Negative controls for the shared live idle STOP/disable verdict."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'integration'))
from slit_recovery import idle_disable_cycles


class Fake:
    profile = {'axes': {'TR_LO': 5, 'TR_HI': 6, 'CENTERY': 12, 'GAPY': 13}}

    def __init__(self, defect=None):
        self.defect, self.now, self.stops = defect, 0., 0
        self.fields = {a: {'.DMOV': 1, '.MOVN': 0, '.MIP': 0, '.PACT': 0,
                          '-Busy': 0, '-VelAct': 0, '-PosAct': 0,
                          '-EnaAct': 0, '-EnaCmd-RB': 0, '-ErrId': 0,
                          '.SEVR': 0} for a in self.profile['axes']}

    def get(self, axis, field):
        return self.fields[axis][field]

    def enable(self, value):
        f = self.fields['TR_LO']
        f['-EnaAct'] = f['-EnaCmd-RB'] = value
        if not value and self.defect == 'stuck':
            f['.DMOV'] = 0
        if not value and self.defect == 'ignored_disable':
            f['-EnaAct'] = 1

    def stop(self):
        self.stops += 1

    def wait(self, predicate, description):
        if not predicate():
            raise AssertionError(description)

    def sleep(self, seconds):
        self.now += seconds
        if self.defect == 'replay':
            self.fields['TR_LO']['-Busy'] = 1
        if self.defect == 'other_axis':
            self.fields['TR_HI']['-PosAct'] = .1
        if self.defect == 'pact':
            self.fields['TR_LO']['.PACT'] = 1


def run(fake):
    return idle_disable_cycles(fake, 'TR_LO', fake.enable, fake.stop, fake.wait,
                               tolerance=.015, clock=lambda: fake.now, sleep=fake.sleep)


good = Fake()
assert run(good) == 0 and good.stops == 6
for defect in ('stuck', 'ignored_disable', 'replay', 'other_axis', 'pact'):
    try:
        run(Fake(defect))
    except AssertionError:
        pass
    else:
        raise AssertionError('idle disable test accepted ' + defect)
print('Idle disable lifecycle: stuck DMOV, ignored disable, replay, drift and PACT rejected.')
