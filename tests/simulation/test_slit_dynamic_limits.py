"""Negative controls for the live central slit PLC limit verdict."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'integration'))
from slit.cases.softlimit_sync import SoftLimitSyncTests


class Fake:
    def __init__(self):
        # Independent hand-calculated bounds at center=.15, gap=.3:
        # LO in [-.65,.45], HI in [-.35,.75].
        self.values = {
            'CENTERY': dict(zip(('-CfgDLLM-RB', '-CfgDHLM-RB',
                                 '-SftLimBwdEna-RB', '-SftLimFwdEna-RB'),
                                (-.5, .6, 1, 0))),
            'GAPY': dict(zip(('-CfgDLLM-RB', '-CfgDHLM-RB',
                              '-SftLimBwdEna-RB', '-SftLimFwdEna-RB'),
                             (-.6, 1.2, 1, 0))),
        }

    def get(self, axis, field):
        return self.values[axis][field]

    def check_native_error(self, axis):
        pass

    def wait(self, predicate, description, timeout):
        if not predicate():
            raise AssertionError(description)

    def assert_stays(self, predicate, description, seconds):
        self.wait(predicate, description, seconds)


def check(rig):
    case = SoftLimitSyncTests()
    case.rig = rig
    case.dynamic_limits_match(.15, .3, (-.65, .45), (-.35, .75), (1, 0))


check(Fake())
for axis, field, bad in (
        ('CENTERY', '-CfgDLLM-RB', -.65),
        ('CENTERY', '-CfgDHLM-RB', .45),
        ('GAPY', '-CfgDLLM-RB', -1.0),
        ('GAPY', '-CfgDHLM-RB', 1.6),
        ('GAPY', '-SftLimFwdEna-RB', 1),
        ('CENTERY', '-SftLimBwdEna-RB', 0)):
    rig = Fake()
    rig.values[axis][field] = bad
    try:
        check(rig)
    except AssertionError:
        pass
    else:
        raise AssertionError('accepted incorrect virtual limit: '+axis+field)
print('Dynamic slit limits: asymmetric bounds and both enable directions; incorrect readbacks rejected.')

# Closed-loop preparation can leave nonzero trajectory coordinates even
# when motor targets are zero. These are the logged failure coordinates.
rig = Fake()
rig.values['CENTERY'].update({'-PosSet': .0015869140625,
    '-CfgDLLM-RB': -.9998779296875, '-CfgDHLM-RB': .9998779296875,
    '-SftLimFwdEna-RB': 1})
rig.values['GAPY'].update({'-PosSet': -.000244140625,
    '-CfgDLLM-RB': -1.996826171875, '-CfgDHLM-RB': 1.996826171875,
    '-SftLimFwdEna-RB': 1})
case = SoftLimitSyncTests()
case.rig = rig
case.dynamic_limits_match(*case.slit_setpoints(), (-1.,1.), (-1.,1.))
try:
    case.dynamic_limits_match(0.,0.,(-1.,1.),(-1.,1.))
except AssertionError:
    pass
else:
    raise AssertionError('incorrect exact-zero assumption was accepted')
