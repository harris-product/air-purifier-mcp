import asyncio

import pytest

from purifier_mcp.backends import SimulatedPurifier
from purifier_mcp.controller import ControlError, PurifierController
from purifier_mcp.model import Button, PurifierState, Speed


def run(coro):
    return asyncio.run(coro)


def make(**state):
    sim = SimulatedPurifier(PurifierState(**state))
    return sim, PurifierController(sim)


def test_power_on_from_off():
    sim, c = make(power=False)
    assert run(c.set_power(True)).power is True
    assert sim.press_log == [Button.POWER]


def test_power_on_is_idempotent():
    sim, c = make(power=True)
    run(c.set_power(True))
    assert sim.press_log == []


@pytest.mark.parametrize(
    "start,target,presses",
    [(Speed.LOW, Speed.HIGH, 2), (Speed.AUTO, Speed.LOW, 1), (Speed.MEDIUM, Speed.MEDIUM, 0)],
)
def test_set_speed_takes_shortest_presses(start, target, presses):
    sim, c = make(power=True, speed=start)
    assert run(c.set_speed(target)).speed is target
    assert sim.press_log.count(Button.SPEED) == presses


def test_mode_change_refused_when_off():
    _, c = make(power=False)
    with pytest.raises(ControlError):
        run(c.set_speed(Speed.HIGH))


def test_state_read_from_device_not_memory():
    """Someone presses the speed button by hand; the next call still lands correctly."""
    sim, c = make(power=True, speed=Speed.LOW)
    run(c.set_speed(Speed.MEDIUM))
    run(sim.press(Button.SPEED))  # manual press: now on 3
    assert run(c.set_speed(Speed.MEDIUM)).speed is Speed.MEDIUM


def test_timer_cycles_and_rejects_invalid():
    _, c = make(power=True)
    assert run(c.set_timer(2)).timer_hours == 2
    with pytest.raises(ValueError):
        run(c.set_timer(3))


def test_power_off_clears_jet_clean():
    _, c = make(power=True)
    run(c.set_jet_clean(True))
    assert run(c.set_power(False)).jet_clean is False
