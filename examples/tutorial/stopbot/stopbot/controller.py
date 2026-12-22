"""The braking controller.

Every control step it receives the measured distance to the nearest obstacle ahead
(or None when the range sensor gives no reading) and the robot's own speed, and it
returns a deceleration command.
"""
from __future__ import annotations

from dataclasses import dataclass

CRUISE_SPEED = 1.5        # m/s, the fastest the robot is allowed to drive
BRAKE_DECEL = 3.0         # m/s^2, the braking command (payload limit, see SR-3)
ASSUMED_DECEL = 3.0       # m/s^2, the deceleration the floor is assumed to deliver
REACTION_TIME = 0.1       # s, sensing + actuation delay allowed for
STOP_MARGIN = 0.3         # m, the gap aimed for in front of the obstacle
SENSOR_TIMEOUT = 0.2      # s, no reading for this long counts as a sensor fault


@dataclass
class Command:
    decel: float          # m/s^2, >= 0
    braking: bool
    fault: bool


class BrakeController:
    def __init__(self):
        self.since_reading = 0.0
        self.fault = False
        self.braking = False

    def stopping_distance(self, speed: float) -> float:
        """Distance needed to stop from ``speed``, plus reaction travel and margin."""
        return speed * speed / (2 * ASSUMED_DECEL) + speed * REACTION_TIME + STOP_MARGIN

    def step(self, distance: float | None, speed: float, dt: float) -> Command:
        if distance is None:
            self.since_reading += dt
        else:
            self.since_reading = 0.0
        if self.since_reading > SENSOR_TIMEOUT:
            self.fault = True
        if self.fault:                                 # blind: stop and stay stopped
            return Command(BRAKE_DECEL if speed > 0 else 0.0, True, True)
        if distance is not None and distance <= self.stopping_distance(speed):
            self.braking = True
        if self.braking:
            return Command(BRAKE_DECEL if speed > 0 else 0.0, True, False)
        return Command(0.0, False, False)
