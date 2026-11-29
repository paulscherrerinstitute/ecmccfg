"""Offline native command/feedback bridges for opt-in mechanical simulation.

No CA calls. A future transport owner must exclusively own each selected
channel and validate the IOC records before starting. Legacy models retain
their default integration path; the bridges use their status logic only.
"""
import math
import re
import ds402
import el7041
from .model import Model
from .sensor import encode, unwrap


def validate_target(axis, module, settings):
    """Reject unsupported hardware, inconsistent native scaling and mode."""
    target = axis["target"]
    hw = target["hardware"]
    if "OPT" in hw.upper().split("_") and "7062" in hw:
        raise ValueError("EL7062_OPT is deferred")
    encoder = axis["encoder"]
    conversion = axis["conversion"]["output_units_per_motor_rev"]
    if encoder["signed"]:
        raise ValueError("native positionActual feedback requires unsigned counter")
    expected = settings.encoder_counts_per_rev / conversion
    if not math.isclose(encoder["counts_per_output_unit"], expected, rel_tol=1e-9):
        raise ValueError("encoder scale disagrees with native settings")
    if module is ds402:
        if not re.fullmatch(r"(?:E[A-Z]+72\d{2}|[A-Z]+7062)(?:[-_].*)?", hw):
            raise ValueError("not a supported DS402 descriptor")
        if re.search(r"(?:^|[-_])(?:CST(?:CA)?|DMC)(?:[-_]|$)", hw):
            raise ValueError("unsupported DS402 command mode")
        if axis["drive"]["mode"] != settings.mode or encoder["counter_bits"] != 32:
            raise ValueError("DS402 mode or counter width mismatch")
    elif module is el7041:
        if hw not in ("EL7041", "EL7041-0052", "EL7031", "EL7047") and not hw.startswith("EL7031-"):
            raise ValueError("not a supported stepper descriptor")
        if axis["drive"]["mode"] != "csv" or encoder["counter_bits"] != settings.counter_bits:
            raise ValueError("stepper mode or counter width mismatch")
        if settings.lower_limit_revs is not None or settings.upper_limit_revs is not None:
            raise ValueError("legacy hard limits not supported by mechanical adapter")
    else:
        raise ValueError("unsupported mechanical adapter")


class Adapter:
    """One native channel with exclusive mechanical position ownership.

    Step is called with native control/setpoint and the configured fixed dt.
    No initial motion, enable command or automatic model reset is issued.
    """
    def __init__(self, config, axis_id, module, settings, initial_counts):
        self.axis = config.axes[axis_id]
        validate_target(self.axis, module, settings)
        self.module = module
        self.settings = settings
        self.model = Model(config, axis_id)
        self.dt = config.clock["step_s"]
        self.units_per_rev = self.axis["conversion"]["output_units_per_motor_rev"]
        encoder = self.axis["encoder"]
        initial = self.model.state
        position = initial.load_position if encoder["location"] == "load" else initial.drive_position
        self.raw = encode(position, encoder)
        if type(initial_counts) is not int or self.raw != initial_counts % (1 << encoder["counter_bits"]):
            raise ValueError("declared mechanical initial position does not match IOC counter")
        self.native = module.Model(settings, initial_counts)
        self.velocity = 0
        self.target_counts = round(initial.drive_position*encoder["counts_per_output_unit"])
        self.faulted = False

    def feedback(self):
        native = self.native.feedback()
        if self.module is ds402:
            return ds402.Feedback(native.drive_status, self.raw, self.velocity)
        return el7041.Feedback(native.drive_status, native.encoder_status, self.raw)

    def trip(self):
        self.faulted = True
        self.native.trip()
        self.velocity = 0

    def step(self, control, setpoint, seconds, external_effort=0.):
        if self.faulted:
            raise RuntimeError("mechanical adapter faulted; explicit reset required")
        if seconds != self.dt:
            raise ValueError("mechanical adapter requires configured fixed step")
        try:
            # Native logic owns drive handshake/status, never position integration.
            self.native.step(control, setpoint, seconds, integrate=False)
            s = self.settings
            if self.module is ds402:
                enabled = self.native.state == "enabled"
                quick = self.native.state == "quickstop"
                value = ds402.signed32(setpoint)
                if s.mode == "csv":
                    command = value / s.velocity_units_per_rev_per_second * self.units_per_rev
                else:
                    if enabled:
                        self.target_counts = unwrap(value, self.target_counts, 32)
                    command = self.target_counts / self.axis["encoder"]["counts_per_output_unit"]
            else:
                enabled = self.native.enabled
                quick = False
                value = el7041.word16(setpoint)
                if value & 0x8000:
                    value -= 65536
                command = value / 32768. * s.full_steps_per_second / s.motor_steps_per_rev * self.units_per_rev
            snapshot = self.model.step(command, external_effort, seconds,
                                       enabled=enabled, quick_stop=quick)
            self.raw = snapshot.encoder
            if self.module is ds402:
                raw_velocity = snapshot.drive_velocity/self.units_per_rev*s.velocity_units_per_rev_per_second
                self.velocity = max(-(1<<31), min((1<<31)-1, round(raw_velocity)))
            return self.feedback()
        except (ValueError, ArithmeticError, RuntimeError):
            self.trip()
            raise
