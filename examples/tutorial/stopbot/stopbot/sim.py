"""A one-dimensional simulation: the robot drives toward an obstacle.

The floor limits how hard the robot can actually brake (friction), the range sensor
is noisy and can drop out, and an obstacle can appear suddenly (a person stepping out).
Deterministic for a given seed.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .controller import BrakeController

G = 9.81
FLOORS = {"dry": 0.5, "wet": 0.15}         # friction coefficient
MAX_RANGE = 4.0                            # m: the sensor reports this when nothing is closer


@dataclass
class Scenario:
    speed: float = 1.5                    # initial (cruise) speed, m/s
    floor: str = "dry"
    obstacle_at: float = 5.0              # m ahead at the start
    noise: float = 0.02                   # range sensor noise, 1 sigma, m
    dropout_at: float | None = None       # sensor dies when the obstacle is this close, m
    popup_at: float | None = None         # obstacle invisible until this close, m
    dt: float = 0.01
    duration: float = 10.0


@dataclass
class Result:
    margin: float                         # final gap to the obstacle, m (< 0: collision)
    collided: bool
    impact_speed: float                   # m/s at contact, 0 if none
    max_decel_cmd: float                  # largest commanded deceleration, m/s^2
    trace: list = field(default_factory=list)


def run(sc: Scenario, seed: int = 0) -> Result:
    rng = random.Random(seed)
    ctl = BrakeController()
    x, v = 0.0, sc.speed
    floor_decel = FLOORS[sc.floor] * G
    max_cmd, t = 0.0, 0.0
    trace = []
    sensor_dead = False
    while t < sc.duration:
        gap = sc.obstacle_at - x
        if gap <= 0:
            return Result(gap, True, v, max_cmd, trace)
        if sc.dropout_at is not None and gap <= sc.dropout_at:
            sensor_dead = True
        visible = (sc.popup_at is None or gap <= sc.popup_at) and gap < MAX_RANGE
        if sensor_dead:
            reading = None                                   # no reading at all: a fault
        elif not visible:
            reading = MAX_RANGE                              # nothing in view
        else:
            reading = gap + rng.gauss(0.0, sc.noise)
        cmd = ctl.step(reading, v, sc.dt)
        max_cmd = max(max_cmd, cmd.decel)
        a = min(cmd.decel, floor_decel)                  # the floor caps real braking
        v = max(v - a * sc.dt, 0.0)
        x += v * sc.dt
        t += sc.dt
        trace.append((t, x, v, cmd.decel))
        if v == 0.0 and cmd.braking:
            break
    gap = sc.obstacle_at - x
    return Result(gap, gap <= 0, 0.0, max_cmd, trace)
