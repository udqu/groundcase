from stopbot.sim import Scenario, run


def test_simulation_is_deterministic_for_a_seed():
    a = run(Scenario(floor="wet"), seed=3)
    b = run(Scenario(floor="wet"), seed=3)
    assert a.trace == b.trace


def test_the_floor_limits_real_braking():
    dry = run(Scenario(floor="dry"), seed=0)
    wet = run(Scenario(floor="wet"), seed=0)
    assert wet.margin < dry.margin
