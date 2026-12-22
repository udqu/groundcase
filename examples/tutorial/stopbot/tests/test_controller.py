import pytest

from stopbot.controller import (ASSUMED_DECEL, CRUISE_SPEED, REACTION_TIME, SENSOR_TIMEOUT,
                                STOP_MARGIN, BrakeController)
from stopbot.sim import Scenario, run


@pytest.mark.verifies("SR-1")
def test_stops_before_an_obstacle_on_a_dry_floor():
    r = run(Scenario(speed=1.5, floor="dry"), seed=0)
    assert not r.collided
    assert r.margin > 0.2


@pytest.mark.verifies("SS-2")
def test_braking_starts_at_the_computed_stopping_distance():
    ctl = BrakeController()
    v = 1.0
    d_stop = v * v / (2 * ASSUMED_DECEL) + v * REACTION_TIME + STOP_MARGIN
    assert not ctl.step(d_stop + 0.05, v, 0.01).braking
    assert ctl.step(d_stop - 0.05, v, 0.01).braking


@pytest.mark.verifies("SR-2", "SS-1")
def test_a_silent_sensor_is_detected_as_a_fault():
    ctl = BrakeController()
    t = 0.0
    while not ctl.step(None, 1.0, 0.01).fault:
        t += 0.01
        assert t < 1.0
    assert t <= SENSOR_TIMEOUT + 0.02


def test_cruise_speed_is_held_when_the_way_is_clear():
    ctl = BrakeController()
    assert ctl.step(4.0, CRUISE_SPEED, 0.01).decel == 0.0
