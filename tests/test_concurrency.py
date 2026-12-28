"""Parallel tool calls must not interleave button presses.

MCP clients (Claude included) can call several tools at once, e.g. set_speed
and set_timer in the same turn. On a step-through device each request works
out its presses from a reading, so interleaving them corrupts both the result
and the audit log.
"""

import asyncio

from purifier_mcp.backends import SimulatedPurifier
from purifier_mcp.controller import PurifierController
from purifier_mcp.model import Button, PurifierState, Speed


class SlowPurifier(SimulatedPurifier):
    """Yields to the event loop like the real backend does between presses."""

    async def press(self, button: Button) -> None:
        await asyncio.sleep(0.01)
        await super().press(button)

    async def read_state(self) -> PurifierState:
        await asyncio.sleep(0)
        return await super().read_state()


def make(**state):
    sim = SlowPurifier(PurifierState(**state))
    return sim, PurifierController(sim)


async def _gather(*coros):
    return await asyncio.gather(*coros)


def test_parallel_requests_run_one_after_another():
    sim, c = make(power=True, speed=Speed.LOW)
    speed_state, timer_state = asyncio.run(_gather(c.set_speed(Speed.MEDIUM), c.set_timer(2)))

    # Presses aren't interleaved: all of one request, then all of the other.
    assert sim.press_log == [Button.SPEED, Button.TIMER, Button.TIMER]
    # Each result is the settled state after that request, not a mid-flight read.
    assert speed_state.timer_hours == 0
    assert timer_state.speed is Speed.MEDIUM and timer_state.timer_hours == 2


def test_parallel_requests_log_only_their_own_presses():
    _, c = make(power=True, speed=Speed.LOW)
    asyncio.run(_gather(c.set_speed(Speed.MEDIUM), c.set_timer(2)))

    by_action = {e["action"]: e for e in c.audit.recent()}
    assert by_action["set_speed"]["presses"] == ["speed"]
    assert by_action["set_timer"]["presses"] == ["timer", "timer"]
    assert by_action["set_timer"]["before"]["speed"] == "2"  # saw the finished speed change


def test_same_button_requests_both_land_in_order():
    sim, c = make(power=True, speed=Speed.LOW)
    first, second = asyncio.run(_gather(c.set_speed(Speed.MEDIUM), c.set_speed(Speed.AUTO)))
    assert first.speed is Speed.MEDIUM
    assert second.speed is Speed.AUTO
    assert sim.press_log.count(Button.SPEED) == 3  # 1 -> 2, then 2 -> 3 -> auto


def test_status_waits_for_an_action_in_progress():
    _, c = make(power=True, speed=Speed.MEDIUM)

    async def scenario():
        action = asyncio.create_task(c.set_speed(Speed.AUTO))  # passes through speed 3
        await asyncio.sleep(0.005)  # action is mid-sequence
        return await c.status(), await action

    seen, _ = asyncio.run(scenario())
    assert seen.speed is Speed.AUTO
