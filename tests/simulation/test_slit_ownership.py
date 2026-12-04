"""Independent endpoint and negative-control checks for ownership transitions."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'integration'))
from slit.cases.sync import ownership_endpoints, endpoints_match, OWNERSHIP_SEQUENCE

initial = {'TR_LO': -.2, 'TR_HI': .4, 'CENTERY': .1, 'GAPY': .6}
cases = (
    ('CENTERY', .2, (-.1, .5, .2, .6)),
    ('GAPY', -.2, (.2, 0, .1, -.2)),
    ('TR_LO', .1, (.1, .4, .25, .3)),
    ('TR_HI', -.1, (-.2, -.1, -.15, .1)),
)


class Fake:
    def __init__(self, positions):
        self.positions = dict(positions)

    def get(self, axis, field):
        assert field == '-PosAct'
        return self.positions[axis]


for axis, target, values in cases:
    expected = ownership_endpoints(initial, axis, target)
    independent = dict(zip(initial, values))
    assert all(abs(expected[a]-v) < 1e-9 for a, v in independent.items())
    assert endpoints_match(Fake(independent), expected)
    for wrong_axis in independent:
        wrong = dict(independent)
        wrong[wrong_axis] += .1
        assert not endpoints_match(Fake(wrong), expected), (axis, wrong_axis)
print('Alternating slit ownership: independent endpoint calculations and wrong-axis movement rejected.')

# Walk the actual live sequence from the prepared zero position. A no-op or
# near-deadband command cannot prove acquisition of motion ownership.
positions = dict.fromkeys(initial, 0.)
for axis, target in OWNERSHIP_SEQUENCE:
    assert abs(target-positions[axis]) >= .1-1e-9, (axis, target, positions)
    positions = ownership_endpoints(positions, axis, target)
    assert all(abs(positions[a]) <= .65 for a in ('TR_LO', 'TR_HI'))
assert all(abs(value) < 1e-9 for value in positions.values())
print('Ownership sequence: all commands request observable motion and finish at zero.')
