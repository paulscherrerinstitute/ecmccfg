"""Independent status-word negative controls."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'integration'))
from slit.cases.motor_compliance import status_matches

# Independent literal masks, deliberately flip each required bit.
cases = (
    (0x122, dict(done=True, moving=False, power=True, encoder=True,
                 problem=False, comm_error=False)),
    (0x521, dict(direction=True, done=False, moving=True, power=True,
                 problem=False, encoder=True)),
    (0x302, dict(done=True, problem=True, moving=False, power=False)),
    (0x106, dict(high_limit=True, low_limit=False)),
    (0x2102, dict(high_limit=False, low_limit=True)),
    (0x410a, dict(home=True, homed=True, encoder=True)),
)
masks = dict(direction=0x1, done=0x2, high_limit=0x4, home=0x8,
             power=0x20, encoder=0x100, problem=0x200, moving=0x400,
             comm_error=0x1000, low_limit=0x2000, homed=0x4000)
for word, expected in cases:
    assert status_matches(word, **expected)
    for name in expected:
        assert not status_matches(word ^ masks[name], **expected), name
print('Motor compliance: independent MSTA masks and bit-specific negative controls passed.')
