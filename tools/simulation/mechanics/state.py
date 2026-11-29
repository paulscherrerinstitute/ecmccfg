"""Mutable model state, initialized explicitly from validated configuration."""
from dataclasses import dataclass


@dataclass
class State:
    drive_position: float
    drive_velocity: float
    load_position: float
    step_index: int = 0

    @property
    def gap(self):
        return self.drive_position - self.load_position


def initial_state(config, axis_id):
    """Create a fresh state; never modify configuration or touch an IOC."""
    i = config.axes[axis_id]["initial"]
    return State(float(i["drive_position"]), float(i["drive_velocity"]),
                 float(i["load_position"]))
