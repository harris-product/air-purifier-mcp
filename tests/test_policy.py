import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from purifier_mcp.backends import SimulatedPurifier
from purifier_mcp.controller import PurifierController
from purifier_mcp.model import Button, PurifierState, Speed
from purifier_mcp.policy import Policy, PolicyViolation, QuietHours

LONDON = ZoneInfo("Europe/London")


def at(hour, minute=0):
    return lambda: datetime(2026, 12, 11, hour, minute, tzinfo=LONDON)


def make(hour, spec="22:00-07:00"):
    sim = SimulatedPurifier(PurifierState(power=True, speed=Speed.LOW))
    policy = Policy(QuietHours.parse(spec), clock=at(hour))
    return sim, PurifierController(sim, policy)


@pytest.mark.parametrize(
    "hour,active", [(21, False), (22, True), (3, True), (7, False), (12, False)]
)
def test_window_wraps_midnight(hour, active):
    assert QuietHours.parse("22:00-07:00").active(at(hour)()) is active


def test_speed_3_blocked_at_night_without_pressing_anything():
    sim, c = make(23)
    with pytest.raises(PolicyViolation, match="quiet hours"):
        asyncio.run(c.set_speed(Speed.HIGH))
    assert sim.press_log == []


def test_jet_clean_blocked_at_night():
    _, c = make(2)
    with pytest.raises(PolicyViolation):
        asyncio.run(c.set_jet_clean(True))


def test_quiet_modes_still_allowed_at_night():
    _, c = make(23)
    assert asyncio.run(c.set_speed(Speed.MEDIUM)).speed is Speed.MEDIUM
    assert asyncio.run(c.set_jet_clean(False)).jet_clean is False


def test_override_reason_allows_loud_mode():
    sim, c = make(23)
    state = asyncio.run(c.set_speed(Speed.HIGH, override_reason="User asked: burnt toast"))
    assert state.speed is Speed.HIGH
    assert sim.press_log.count(Button.SPEED) == 2


def test_blank_override_reason_does_not_count():
    _, c = make(23)
    with pytest.raises(PolicyViolation):
        asyncio.run(c.set_speed(Speed.HIGH, override_reason="   "))


def test_daytime_unrestricted():
    _, c = make(14)
    assert asyncio.run(c.set_speed(Speed.HIGH)).speed is Speed.HIGH


def test_empty_spec_disables_quiet_hours():
    assert QuietHours.parse("") is None


def test_bad_spec_rejected():
    with pytest.raises(ValueError):
        QuietHours.parse("late")
