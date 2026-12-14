"""Pure index-crossing and distinct EL5102/EL7062 latch protocol checks."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/simulation'))
sys.path.insert(0, str(ROOT / 'tests/integration'))

import touch_probe
from slit.instrumentation import IndexEncoders


model = IndexEncoders.__new__(IndexEncoders)
model.config = {'counts_per_mm': 4096, 'index_period_mm': .125}
model.probe = touch_probe.Model()
model.el5102_armed = model.el5102_stored = False
model.el5102_latch = 0
model.el5102_capture = model.el7062_capture = None
model.previous_counts = None

# Establish position, arm both protocols, then cross the first positive-going
# index after the simulated low limit (-0.375 mm = -1536 counts).
model.step((0, 0), -.4)
model.step((1, 17), -.39)
feedback = model.step((1, 17), -.37)
assert feedback['old_latch'] == feedback['new_latch'] == (-1536 & 0xffffffff)
assert feedback['old_status'] == 1
assert feedback['new_status'] == 3  # enabled plus positive position stored

# Both are single-shot and retain the first result until explicitly disarmed.
retained = model.step((1, 17), -.24)
assert retained['old_latch'] == retained['new_latch'] == (-1536 & 0xffffffff)
cleared = model.step((0, 0), -.23)
assert cleared['old_status'] == cleared['new_status'] == 0

print('EL5102 legacy latch and EL7062 touch-probe index simulation passed.')


# Exercise actual auxiliary publish methods with acknowledged writes and a
# deterministic clock. Status edges force payload publication even when the
# capture value itself has not changed.
from types import SimpleNamespace
from unittest.mock import patch
from slit.instrumentation import FeedbackPublisher, ProbeAxis

def check_publication(owner, keys, publish, status_key):
    clock = SimpleNamespace(now=1.0)
    events = []
    class PV:
        connected = write_access = True
        result = 1
        def __init__(self, key): self.pvname = key
        def put(self, value, *, wait, timeout):
            assert wait and timeout == .2
            events.append((self.pvname, value))
            return self.result
    owner.pvs = {key: PV(key) for key in keys}
    owner.publisher = FeedbackPublisher(.2)
    values = dict.fromkeys(keys, 0)
    with patch('slit.instrumentation.time.monotonic', lambda: clock.now):
        publish(values)
        assert events == list(values.items())
        events.clear()
        publish(values)
        assert not events
        values[keys[0]] = 12
        publish(values)
        assert events == [(keys[0], 12)]
        events.clear()
        values[status_key] = 1
        publish(values)
        assert events == list(values.items())
        events.clear()
        clock.now += .51
        for key in keys:
            publish(values)
            assert events == [(key, values[key])]
            events.clear()
        publish(values)
        assert not events
        owner.pvs[keys[0]].connected = False
        try: publish(values)
        except RuntimeError: pass
        else: raise AssertionError('unchanged disconnected PV ignored')
        owner.pvs[keys[0]].connected = True
        owner.pvs[keys[0]].write_access = False
        try: publish(values)
        except RuntimeError: pass
        else: raise AssertionError('lost write access ignored')
        owner.pvs[keys[0]].write_access = True
        values[keys[0]] = 13
        owner.pvs[keys[0]].result = -1
        try: publish(values)
        except RuntimeError: pass
        else: raise AssertionError('failed write ignored')
        assert owner.publisher.confirmed[keys[0]] == 12
        owner.pvs[keys[0]].result = 1
        events.clear()
        publish(values)
        assert events == [(keys[0], 13)]
        events.clear()
        values[status_key] = 0
        publish(values)
        assert events == list(values.items())

index_keys = ('old_position', 'old_latch', 'new_position', 'new_latch',
              'old_status', 'new_status')
check_publication(model, index_keys, model.publish, 'new_status')
probe_axis = ProbeAxis.__new__(ProbeAxis)
drive_writes = []
probe_axis.io = SimpleNamespace(publish=drive_writes.append)
probe_keys = ('positive', 'negative', 'positive_time', 'negative_time', 'status')
check_publication(probe_axis, probe_keys,
                  lambda values: probe_axis.publish(('drive', SimpleNamespace(**values))),
                  'status')
assert len(drive_writes) == 10 + len(probe_keys) and set(drive_writes) == {'drive'}
print('Auxiliary publication: initial and periodic refresh, changed values, latch ordering, connection/access checks, synchronous failure and retry passed.')
