from contextlib import contextmanager

from slit_virtual_motion import VirtualMotionCases
from .base import SlitCase


class VirtualTests(VirtualMotionCases, SlitCase):
    virtual_step = .3
    dual_virtual_step = .3
    virtual_velocity = .4
    virtual_tolerance = .015

    @contextmanager
    def virtual_motion_session(self, axes, native):
        rig = self.rig
        self.assertEqual(rig.stop_all(), [])
        rig.wait(lambda: all(rig.get(axis, '-EnaAct') == 0
                             and rig.get(axis, '-EnaCmd-RB') == 0 for axis in rig.names),
                 'virtual motion starts with all axes disabled')
        for axis in axes:
            rig.sync_motor_record(axis)
        yield
        if native:
            for axis in axes:
                rig.sync_motor_record(axis)

    def validate_virtual_blades(self, center, gap):
        self.validate_virtual_target('TR_LO', center-gap/2)
        self.validate_virtual_target('TR_HI', center+gap/2)

    def validate_virtual_target(self, axis, target):
        rig = self.rig
        self.assertLess(rig.get(axis, '-CfgDLLM-RB'), target, axis)
        self.assertLess(target, rig.get(axis, '-CfgDHLM-RB'), axis)

    def virtual_native_put(self, axis, field, value, expected=None):
        self.rig.put(axis, field, value)

    def send_virtual_motor_target(self, axis, position):
        return self.rig.put(axis, '.VAL', position)

    def virtual_motor_position(self, axis, position):
        return position
