"""Bounded, transport-free fixed-step runner for the external mechanical plant.

The caller owns monotonic time and asynchronous CA I/O. No sleeps, threads,
network calls, IOC commands or unbounded trace queues are used here.
"""
from dataclasses import dataclass
import math
from types import MappingProxyType
from .model import Model, LimitEvent


@dataclass(frozen=True)
class Command:
    value: float
    external_effort: float = 0.
    enabled: bool = False
    quick_stop: bool = False


@dataclass(frozen=True)
class Feedback:
    step: int
    time: float
    axes: object


class Runner:
    """Explicit lifecycle and latest-only command/feedback exchange.

    All methods are called serially by one owner. An adapter must hand off
    I/O results through its own bounded mailbox; this class is not thread-safe.
    """
    def __init__(self, config):
        self.config = config
        self.dt = config.clock["step_s"]
        self.age = config.clock["max_input_age_s"]
        self.catch_up = config.clock["max_catch_up_steps"]
        self.publish_every = round(config.clock["publish_s"]/self.dt)
        self.reset()

    def reset(self):
        if getattr(self, "status", None) == "RUNNING":
            raise RuntimeError("stop before reset")
        self.models = {key: Model(self.config, key) for key in self.config.axes}
        self.status = "LOADED"
        self.reason = ""
        self.step = 0
        self.feedback = None
        self.commands = None
        self.command_time = None
        self.epoch = self.last_wake = self.last_publish = None
        self.pending_since = None
        self.max_backlog = 0
        self.max_command_age = 0.
        self.missed_deadlines = 0

    @staticmethod
    def _time(value):
        if type(value) not in (float, int) or not math.isfinite(value):
            raise ValueError("expected finite monotonic timestamp")
        return float(value)

    def prepare(self):
        if self.status != "LOADED":
            raise RuntimeError("prepare requires LOADED")
        self.status = "READY"

    def submit(self, commands, now):
        """Replace the complete command snapshot; never retain older commands."""
        if self.status not in ("READY", "RUNNING"):
            raise RuntimeError("commands require READY or RUNNING")
        now = self._time(now)
        if self.command_time is not None and now < self.command_time:
            raise ValueError("out-of-order command snapshot")
        if set(commands) != set(self.models):
            raise ValueError("command snapshot must cover exactly the configured axes")
        for cmd in commands.values():
            if not isinstance(cmd, Command) or any(
                type(x) not in (int, float) or not math.isfinite(x)
                for x in (cmd.value, cmd.external_effort)
            ) or type(cmd.enabled) is not bool or type(cmd.quick_stop) is not bool:
                raise ValueError("invalid command snapshot")
        self.commands = MappingProxyType(dict(commands))
        self.command_time = now

    def start(self, now):
        if self.status != "READY":
            raise RuntimeError("start requires READY")
        now = self._time(now)
        if self.commands is None or not 0 <= now-self.command_time <= self.age:
            raise RuntimeError("fresh command snapshot required")
        self.epoch = self.last_wake = self.last_publish = now
        self.status = "RUNNING"

    def stop(self):
        if self.status not in ("RUNNING", "READY"):
            raise RuntimeError("stop requires RUNNING or READY")
        self.status = "STOPPED"
        self.feedback = None

    def _trip(self, status, reason):
        self.status = status
        self.reason = reason
        self.feedback = None

    def disconnect(self):
        if self.status == "RUNNING":
            self._trip("STALE", "transport disconnected")

    def acknowledge(self, step, now):
        """Acknowledge actual publication of the latest feedback snapshot."""
        if self.status != "RUNNING":
            return False
        now = self._time(now)
        if now < self.last_publish:
            raise ValueError("out-of-order publication timestamp")
        if self.pending_since is not None and now-self.pending_since > self.age:
            self._trip("STALE", "feedback publication overdue")
            return False
        if self.feedback is None or self.feedback.step != step:
            return False
        self.last_publish = now
        self.pending_since = None
        self.feedback = None
        return True

    def wake(self, now):
        """Advance at most the configured catch-up limit; return latest feedback."""
        if self.status != "RUNNING":
            return None
        now = self._time(now)
        if now < self.last_wake:
            self._trip("STALE", "monotonic clock regressed")
            return None
        self.last_wake = now
        age = now-self.command_time
        self.max_command_age = max(self.max_command_age, age)
        if not 0 <= age <= self.age:
            self._trip("STALE", "command snapshot stale or future-dated")
            return None
        if self.pending_since is not None and now-self.pending_since > self.age:
            self._trip("STALE", "feedback publication overdue")
            return None
        elapsed = (now-self.epoch)/self.dt
        if not math.isfinite(elapsed):
            self._trip("STALE", "clock interval overflow")
            return None
        due = math.floor(elapsed + 1e-9)-self.step
        self.max_backlog = max(self.max_backlog, due)
        if due > self.catch_up:
            self.missed_deadlines += 1
            self._trip("STALE", "catch-up limit exceeded")
            return None
        # Use one immutable latest command for this wake; no speculative I/O.
        for _ in range(due):
            snapshots = {}
            try:
                for key, model in self.models.items():
                    cmd = self.commands[key]
                    snapshots[key] = model.step(cmd.value, cmd.external_effort,
                        self.dt, enabled=cmd.enabled, quick_stop=cmd.quick_stop)
            except (LimitEvent, ArithmeticError, ValueError) as exc:
                # A fault may leave a partial internal multi-axis step;
                # never publish it, and require explicit reset before reuse.
                self._trip("FAULTED", f"{key}: {exc}")
                return None
            self.step += 1
            if self.step % self.publish_every == 0:
                self.feedback = Feedback(self.step, self.step*self.dt,
                                         MappingProxyType(snapshots))
                if self.pending_since is None:
                    self.pending_since = now
        return self.feedback
