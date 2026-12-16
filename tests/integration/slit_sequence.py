"""Shared sequence acceptance tests; hardware-safe workflows use only soft triggers and waits."""
import unittest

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
         "test_sequence_stop_and_reset", "test_sequence_soft_trigger")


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
