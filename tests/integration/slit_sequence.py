"""Shared sequence acceptance tests with bounded physical-axis motion."""
import unittest
from contextlib import nullcontext, contextmanager
import time
from slit_motion_checks import observe_motion

FIELDS = ("Enable", "Action", "Axis", "Position", "Velocity", "Acceleration",
          "Deceleration", "TimeoutMs", "Name", "Transition", "OnError", "Args")
TEXT = ("Name", "Transition", "OnError", "Args")

def row(action=0, **kw):
    result = dict.fromkeys(FIELDS, 0)
    result.update(dict.fromkeys(TEXT, ""))
    result.update(Action=action, Axis=-1)
    result.update(kw)
    return result

# Matches the dedicated startup sequence, no axes or physical outputs.
BASE = {i: row(9, Enable=1, TimeoutMs=600, Name="Wait time", Transition="Done", OnError="Abort") for i in (0, 4)}
NAMES = ("test_sequence_capacity_and_startup", "test_sequence_sparse_readback",
         "test_sequence_runtime_edit_and_revision", "test_sequence_compile_arm_execute",
         "test_sequence_stop_and_reset", "test_sequence_soft_trigger",
         "test_sequence_lo_round_trip", "test_sequence_hi_round_trip",
         "test_sequence_lo_position_trigger",
         "test_sequence_lo_stop_blocking", "test_sequence_lo_stop_nonblocking",
         "test_sequence_lo_reset_motion", "test_sequence_lo_timeout_motion",
         "test_sequence_lo_shared_axis")


class SequenceTests(unittest.TestCase):
    def pv(self, suffix):
        return self.rig.prefix + "TestSeq-" + suffix

    def get(self, suffix):
        return self.rig.client.get(self.pv(suffix))

    def put(self, suffix, value):
        self.rig.client.put(self.pv(suffix), value)

    def fresh(self, suffix):
        self.put(suffix + ".PROC", 1)
        self.assertEqual(self.get(suffix + ".SEVR"), 0, suffix)
        if suffix in ("Read-" + f for f in TEXT):
            pv = self.rig.client.pv(self.pv(suffix))
            value = pv.get(use_monitor=False, timeout=self.rig.client.timeout)
            self.assertIsNotNone(value, suffix)
            if isinstance(value, str):
                return value.split("\0", 1)[0]
            return bytes(int(v) & 255 for v in value).split(b"\0", 1)[0].decode()
        return self.get(suffix)

    def read_step(self, index):
        self.put("Read-Index", index)
        self.put("Read-Cmd", 1)
        self.assertEqual(self.get("Read-Cmd.SEVR"), 0)
        return {f: self.fresh("Read-" + f) for f in FIELDS}

    def write_step(self, index, data):
        self.assertEqual(self.fresh("Running"), 0)
        self.put("Edit-Index", index)
        for f in FIELDS:
            value = data[f]
            self.put("Edit-" + f, list(value.encode() + b"\0") if f in TEXT else value)
        self.put("Edit-Apply", 1)
        self.assertEqual(self.get("Edit-Apply.SEVR"), 0)
        self.assertEqual(self.read_step(index), data)

    def wait(self, predicate, label, timeout=8):
        self.rig.wait(predicate, label, timeout)

    def reset(self):
        self.put("Cmd-Stop", 1)
        self.wait(lambda: self.fresh("Running") == 0, "sequence stops")
        self.put("Cmd-Reset", 1)
        self.wait(lambda: self.fresh("State") == 0, "sequence resets")

    def restore(self):
        self.reset()
        for i, data in enumerate(self.original):
            if self.read_step(i) != data:
                self.write_step(i, data)
        self.reset()

    def setUp(self):
        self.rig.guard()
        self.assertEqual(self.fresh("MaxSteps"), 8)
        self.assertEqual(self.fresh("Running"), 0, "dedicated test sequence already running")
        self.original = [self.read_step(i) for i in range(8)]
        # Refuse to execute arbitrary pre-existing configuration. Tests only
        # own a sequence with two startup waits and otherwise empty slots.
        for i, data in enumerate(self.original):
            self.assertEqual(data, BASE.get(i, row()), f"unexpected startup step {i}")
        self.addCleanup(self.restore)
        self.reset()

    def configure(self, rows):
        for i in range(8):
            data = rows.get(i, row())
            if self.read_step(i) != data:
                self.write_step(i, data)

    def start(self):
        self.put("Cmd-Compile", 1)
        self.wait(lambda: not self.fresh("CompileBusy") and self.fresh("Valid") == 1,
                  "sequence compiles")
        self.put("Cmd-Arm", 1)
        self.wait(lambda: self.fresh("Armed") == 1, "sequence arms")
        self.put("Cmd-Start", 1)

    def test_sequence_capacity_and_startup(self):
        self.assertEqual(self.get("MaxSteps"), 8)
        self.assertGreater(self.fresh("CfgRevision"), 0)
        self.assertEqual(self.original[0]["Action"], 9)
        self.assertEqual(self.original[4]["Action"], 9)

    def test_sequence_sparse_readback(self):
        rev = self.fresh("CfgRevision")
        self.read_step(0)
        self.put("Read-Next", 1)
        self.wait(lambda: self.get("Read-Index") == 4, "read next skips empty slots")
        self.assertEqual(self.fresh("Read-Enable"), 1)
        self.put("Read-Prev", 1)
        self.wait(lambda: self.get("Read-Index") == 0, "read previous skips empty slots")
        self.assertEqual(self.fresh("CfgRevision"), rev)

    def test_sequence_runtime_edit_and_revision(self):
        rev = int(self.fresh("CfgRevision"))
        data = row(9, TimeoutMs=100, Name="disabled wait", Args="test=1")
        self.write_step(7, data)
        self.assertEqual((int(self.fresh("CfgRevision"))-rev) % (2**32), 2)
        self.assertEqual(self.read_step(7), data)

    def test_sequence_compile_arm_execute(self):
        self.configure({0: row(9, Enable=1, TimeoutMs=900),
                        4: row(9, Enable=1, TimeoutMs=900)})
        rev = self.fresh("CfgRevision")
        self.start()
        self.wait(lambda: self.fresh("Running") and self.fresh("StepIndex") == 0, "step zero active")
        self.wait(lambda: self.fresh("Running") and self.fresh("StepIndex") == 4, "sparse step active")
        self.wait(lambda: self.fresh("State") == 3, "sequence done")
        self.assertEqual(self.fresh("ErrorId"), 0)
        self.assertEqual(self.fresh("CfgRevision"), rev)

    def test_sequence_stop_and_reset(self):
        self.configure({0: row(9, Enable=1, TimeoutMs=5000)})
        self.start()
        self.wait(lambda: self.fresh("Running") == 1, "sequence running")
        self.reset()
        self.assertEqual(self.fresh("ErrorId"), 0)

    def test_sequence_soft_trigger(self):
        # The exact generic trigger argument mapping is verified via
        # startup configuration in a separate dedicated sequence below.
        prefix = self.rig.prefix + "TestTrig-"
        get = lambda s: self.rig.client.get(prefix+s)
        put = lambda s,v: self.rig.client.put(prefix+s,v)
        self.assertEqual(get("MaxSteps"), 8)
        self.assertEqual(get("Running"), 0)
        # Verify every slot before issuing any command; never execute an\n        # arbitrary sequence on the hardware fixture.\n        original_pv = self.pv\n        try:\n            self.pv = lambda suffix: prefix + suffix\n            for i in range(8):\n                data = self.read_step(i)\n                if i == 0:\n                    self.assertEqual(data["Action"], 13)\n                    self.assertEqual(data["Enable"], 1)\n                    self.assertIn("item=soft", data["Args"].split(";"))\n                elif i == 1:\n                    self.assertEqual(data["Action"], 12)\n                    self.assertEqual(data["Enable"], 1)\n                else:\n                    self.assertEqual(data, row())\n        finally:\n            self.pv = original_pv
        def cleanup():
            put("Cmd-Stop", 1)
            self.wait(lambda: get("Running") == 0, "trigger sequence stops")
            put("Cmd-Reset", 1)
        self.addCleanup(cleanup)
        before = get("Trigger0Count")
        put("Cmd-Compile", 1)
        self.wait(lambda: not get("CompileBusy") and get("Valid"), "trigger sequence compiled")
        put("Cmd-Arm", 1)
        self.wait(lambda: get("Armed") == 1, "trigger sequence armed")
        put("Cmd-Start", 1)
        self.wait(lambda: get("State") == 3, "trigger sequence done")
        self.assertEqual(get("ErrorId"), 0)
        self.wait(lambda: (int(get("Trigger0Count"))-int(before)) % (2**32) == 5,
                  "five soft triggers")


    def physical_motion(self, axis, triggers=False):
        r = self.rig
        hardware = hasattr(r, "validate_target")
        if not hardware:
            r.prepare(self.loop)
        context = r.native_configuration(axis) if hardware else nullcontext()
        with context:
            origin = r.get(axis, "-PosAct")
            distance = min(.4, r.profile.get("step", .4))
            velocity = min(.2, r.profile.get("velocity", .2))
            tolerance = r.profile.get("tolerance", .015)
            self.assertGreater(distance, 4*tolerance)
            target = origin + distance
            if hardware:
                r.healthy()
                r.validate_target(axis, origin)
                r.validate_target(axis, target)
                r.touched.add(axis)
                r.stop_requested = False
            else:
                for position in (origin, target):
                    self.assertLess(r.get(axis, "-CfgDLLM-RB"), position)
                    self.assertLess(position, r.get(axis, "-CfgDHLM-RB"))
            axis_id = r.profile["axes"][axis]
            def power():
                return row(2, Enable=1, Axis=axis_id, TimeoutMs=8000, Args="enable=1;wait=1")
            def move(action, position):
                return row(action, Enable=1, Axis=axis_id, Position=position,
                           Velocity=velocity, Acceleration=1, Deceleration=1,
                           TimeoutMs=15000, Args="wait=1")
            # A long dwell makes the intermediate endpoint observable via CA.
            rows = {0: power(), 2: move(4, target),
                    4: row(9, Enable=1, TimeoutMs=1800),
                    5: power(), 6: move(5, -distance)}
            if triggers:
                # Three thresholds inside the travel, never a physical output.
                rows[1] = row(11, Enable=1, Axis=axis_id,
                              Position=origin+distance/4, Velocity=distance/4,
                              Acceleration=origin+3*distance/4,
                              Args="id=0;item=soft;value=1")
                rows[3] = row(12, Enable=1, TimeoutMs=3000, Args="id=0")
            self.configure(rows)
            before = int(self.fresh("Trigger0Count")) if triggers else None
            try:
                with observe_motion(r, axis) as expectation:
                    def checked(predicate):
                        self.assertEqual(self.fresh("ErrorId"), 0, "sequence error")
                        self.assertEqual(r.get(axis, "-ErrId"), 0, "axis error")
                        position = r.get(axis, "-PosAct")
                        self.assertGreaterEqual(position, origin-2*tolerance)
                        self.assertLessEqual(position, target+2*tolerance)
                        return predicate()
                    self.start()
                    self.wait(lambda: checked(lambda: self.fresh("Running") == 1
                              and self.fresh("StepIndex") == 2
                              and abs(r.get(axis, "-PosAct")-origin) > tolerance),
                              "absolute sequence move observed", 12)
                    self.wait(lambda: checked(lambda: self.fresh("StepIndex") == 4
                              and abs(r.get(axis, "-PosAct")-target) <= tolerance),
                              "absolute endpoint during dwell", 15)
                    expectation.finish(target)
                    self.wait(lambda: checked(lambda: self.fresh("State") == 3
                              and r.get(axis, "-Busy") == 0
                              and abs(r.get(axis, "-PosAct")-origin) <= tolerance),
                              "relative move returns to origin", 25)
                    expectation.finish(origin)
                    if triggers:
                        self.assertEqual((int(self.fresh("Trigger0Count"))-before) % (2**32), 3)
            finally:
                # Stop the sequence first so that it cannot issue another move.
                # Independent axis STOP remains a fallback for failed tests.
                try:
                    self.reset()
                finally:
                    errors = r.stop_all()
                    if errors:
                        raise RuntimeError("axis cleanup failed: " + str(errors))
            if hardware:
                r.sync_motor(axis)
            else:
                r.sync_motor_record(axis)
            r.kinematics()

    def test_sequence_lo_round_trip(self):
        self.physical_motion("TR_LO")

    def test_sequence_hi_round_trip(self):
        self.physical_motion("TR_HI")

    def test_sequence_lo_position_trigger(self):
        self.physical_motion("TR_LO", triggers=True)


    @contextmanager
    def stop_fixture(self):
        r, axis = self.rig, "TR_LO"
        hardware = hasattr(r, "validate_target")
        if not hardware:
            r.prepare(self.loop)
        with (r.native_configuration(axis) if hardware else nullcontext()):
            origin = r.get(axis, "-PosAct")
            tolerance = r.profile.get("tolerance", .015)
            distance = min(.4, r.profile.get("step", .4))
            velocity = min(.08, r.profile.get("velocity", .08))
            target = origin + distance
            self.assertGreater(distance, 8*tolerance)
            if hardware:
                r.healthy()
                for pos in (origin, target):
                    r.validate_target(axis, pos)
                r.touched.add(axis)
                r.stop_requested = False
            else:
                for pos in (origin, target):
                    self.assertLess(r.get(axis, "-CfgDLLM-RB"), pos)
                    self.assertLess(pos, r.get(axis, "-CfgDHLM-RB"))
            axis_id = r.profile["axes"][axis]
            try:
                with observe_motion(r, axis):
                    yield axis, axis_id, origin, target, velocity, tolerance
            finally:
                try:
                    self.reset()
                finally:
                    errors = r.stop_all()
                    if errors:
                        raise RuntimeError("axis fallback cleanup failed: " + str(errors))
            # Return only after a successful assertion and confirmed stop.
            if hardware:
                r.sync_motor(axis)
            else:
                r.sync_motor_record(axis)
            # The sequence may already have returned within position tolerance.
            # Do not require observable motion for a sub-tolerance correction.
            if abs(r.get(axis, "-PosAct") - origin) > tolerance:
                r.move(axis, origin)
            self.assertAlmostEqual(r.get(axis, "-PosAct"), origin, delta=tolerance)
            r.kinematics()

    def motion_rows(self, axis_id, target, velocity, blocking=True, timeout=15000):
        return {
            0: row(2, Enable=1, Axis=axis_id, TimeoutMs=8000,
                   Args="enable=1;wait=1"),
            2: row(4, Enable=1, Axis=axis_id, Position=target,
                   Velocity=velocity, Acceleration=.5, Deceleration=.5,
                   TimeoutMs=timeout, Args="wait=" + str(int(blocking))),
            4: row(9, Enable=1, TimeoutMs=12000),
        }

    def wait_moving(self, axis, origin, target, tolerance, blocking):
        r = self.rig
        def moving():
            self.assertEqual(self.fresh("ErrorId"), 0)
            self.assertEqual(r.get(axis, "-ErrId"), 0)
            p = r.get(axis, "-PosAct")
            return (self.fresh("Running") == 1
                    and self.fresh("StepIndex") == (2 if blocking else 4)
                    and r.get(axis, "-Busy") == 1
                    and origin+tolerance < p < target-3*tolerance)
        self.wait(moving, "sequence owns moving axis", 12)

    def assert_motion_stopped(self, axis, origin, target, tolerance, state):
        r = self.rig
        # No independent axis STOP is issued before this assertion.
        self.wait(lambda: self.fresh("State") == state
                  and self.fresh("Running") == 0
                  and r.get(axis, "-Busy") == 0
                  and abs(r.get(axis, "-VelAct")) < .01,
                  "sequence abort decelerates axis", 6)
        stopped = r.get(axis, "-PosAct")
        self.assertGreater(stopped, origin)
        self.assertLess(stopped, target-tolerance, "axis reached original destination")
        deadline = time.monotonic() + .5
        def stable():
            self.assertEqual(r.get(axis, "-ErrId"), 0)
            self.assertEqual(r.get(axis, "-Busy"), 0)
            self.assertAlmostEqual(r.get(axis, "-PosAct"), stopped, delta=tolerance)
            return time.monotonic() >= deadline
        self.wait(stable, "no restart after sequence abort", 2)

    def exercise_abort(self, blocking, command, state):
        with self.stop_fixture() as (axis, axis_id, origin, target, velocity, tol):
            timeout = 1500 if command is None else 15000
            self.configure(self.motion_rows(axis_id, target, velocity, blocking, timeout))
            self.start()
            self.wait_moving(axis, origin, target, tol, blocking)
            if command:
                self.put("Cmd-" + command, 1)
            self.assert_motion_stopped(axis, origin, target, tol, state)
            if state == 4:
                self.assertNotEqual(self.fresh("ErrorId"), 0)

    def test_sequence_lo_stop_blocking(self):
        self.exercise_abort(True, "Stop", 5)

    def test_sequence_lo_stop_nonblocking(self):
        self.exercise_abort(False, "Stop", 5)

    def test_sequence_lo_reset_motion(self):
        self.exercise_abort(True, "Reset", 0)

    def test_sequence_lo_timeout_motion(self):
        self.exercise_abort(True, None, 4)

    @contextmanager
    def secondary_sequence(self):
        # Reuse the trigger fixture only after reading its full configuration.
        # Restore every slot regardless of test success.
        other = SequenceTests("test_sequence_capacity_and_startup")
        other.rig = self.rig
        other.pv = lambda suffix: self.rig.prefix + "TestTrig-" + suffix
        self.assertEqual(other.fresh("MaxSteps"), 8)
        self.assertEqual(other.fresh("Running"), 0)
        other.original = [other.read_step(i) for i in range(8)]
        self.assertEqual(other.original[0]["Action"], 13)
        self.assertEqual(other.original[1]["Action"], 12)
        self.assertTrue(all(data == row() for data in other.original[2:]))
        try:
            other.reset()
            yield other
        finally:
            other.restore()

    def test_sequence_lo_shared_axis(self):
        r = self.rig
        with self.stop_fixture() as (axis, axis_id, origin, target, velocity, tol):
            with self.secondary_sequence() as other:
                rows = self.motion_rows(axis_id, target, velocity, False)
                self.configure(rows)
                # Both definitions reference the same axis. B's first step
                # is a wait, allowing STOP of B while A is moving.
                other.configure({0: row(9, Enable=1, TimeoutMs=12000), 2: rows[2]})
                other.start()
                self.start()
                self.wait_moving(axis, origin, target, tol, False)
                other.put("Cmd-Stop", 1)
                other.wait(lambda: other.fresh("State") == 5, "second sequence stopped")
                before = r.get(axis, "-PosAct")
                self.wait(lambda: r.get(axis, "-Busy") == 1
                          and r.get(axis, "-PosAct") > before+tol,
                          "stopping second sequence does not stop owner", 3)
                # Restart B with the move selected directly, without editing
                # the table during the short bounded motion window.
                other.reset()
                other.put("Cmd-Arm", 1)
                other.wait(lambda: other.fresh("Armed") == 1, "second sequence rearmed")
                other.put("Cmd-StepSet", 2)
                other.wait(lambda: other.fresh("StepIndex") == 2, "second sequence selected move")
                other.put("Cmd-Start", 1)
                other.wait(lambda: other.fresh("State") == 4, "shared-axis conflict rejected")
                self.assertNotEqual(other.fresh("ErrorId"), 0)
                self.assertEqual(self.fresh("Running"), 1)
                self.wait(lambda: r.get(axis, "-Busy") == 0
                          and abs(r.get(axis, "-PosAct")-target) <= tol,
                          "owner reaches original target despite conflict", 12)
                self.put("Cmd-Stop", 1)
                self.wait(lambda: self.fresh("State") == 5, "first sequence stopped")
                # Ownership must be reusable after the first motion completes.
                other.reset()
                other.configure(self.motion_rows(axis_id, origin, velocity, True))
                other.start()
                other.wait(lambda: r.get(axis, "-Busy") == 1
                           and r.get(axis, "-PosAct") < target-tol,
                           "second sequence acquires axis", 12)
                self.put("Cmd-Stop", 1)
                other.wait(lambda: r.get(axis, "-Busy") == 0
                           and abs(r.get(axis, "-PosAct")-origin) <= tol,
                           "old owner STOP cannot interrupt new owner", 15)
                other.reset()
