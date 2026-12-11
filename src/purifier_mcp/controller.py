"""Closed-loop control: press, read the LEDs back, verify.

The purifier's buttons only step through modes, so "set speed to 3" means
"press until the speed-3 LED is lit". Reading the LEDs after every change
means the agent always reports the real state, even if someone pressed a
button by hand in the meantime.

Every request is checked against the operating policy before any button
is pressed.
"""

from __future__ import annotations

from .backends import PurifierBackend
from .model import SPEED_CYCLE, TIMER_CYCLE, Button, PurifierState, Speed, presses_needed
from .policy import Policy


class ControlError(RuntimeError):
    pass


class PurifierController:
    def __init__(
        self,
        backend: PurifierBackend,
        policy: Policy | None = None,
        max_attempts: int = 2,
    ) -> None:
        self.backend = backend
        self.policy = policy or Policy(quiet_hours=None)
        self.max_attempts = max_attempts

    async def status(self) -> PurifierState:
        return await self.backend.read_state()

    async def set_power(self, on: bool) -> PurifierState:
        for _ in range(self.max_attempts):
            state = await self.backend.read_state()
            if state.power == on:
                return state
            await self.backend.press(Button.POWER)
        return await self._verify(lambda s: s.power == on, f"power={'on' if on else 'off'}")

    async def set_speed(self, target: Speed, override_reason: str | None = None) -> PurifierState:
        self.policy.check_speed(target, override_reason)
        await self._require_on()
        for _ in range(self.max_attempts):
            state = await self.backend.read_state()
            for _ in range(presses_needed(SPEED_CYCLE, state.speed, target)):
                await self.backend.press(Button.SPEED)
        return await self._verify(lambda s: s.speed == target, f"speed={target.value}")

    async def set_jet_clean(self, on: bool, override_reason: str | None = None) -> PurifierState:
        self.policy.check_jet_clean(on, override_reason)
        await self._require_on()
        for _ in range(self.max_attempts):
            state = await self.backend.read_state()
            if state.jet_clean == on:
                return state
            await self.backend.press(Button.JET_CLEAN)
        return await self._verify(lambda s: s.jet_clean == on, f"jet_clean={on}")

    async def set_timer(self, hours: int) -> PurifierState:
        if hours not in TIMER_CYCLE:
            raise ValueError(f"Timer must be one of {TIMER_CYCLE} hours")
        await self._require_on()
        for _ in range(self.max_attempts):
            state = await self.backend.read_state()
            for _ in range(presses_needed(TIMER_CYCLE, state.timer_hours, hours)):
                await self.backend.press(Button.TIMER)
        return await self._verify(lambda s: s.timer_hours == hours, f"timer={hours}h")

    async def _require_on(self) -> None:
        if not (await self.backend.read_state()).power:
            raise ControlError("Purifier is off. Turn it on first.")

    async def _verify(self, ok, label: str) -> PurifierState:
        state = await self.backend.read_state()
        if not ok(state):
            raise ControlError(f"Could not confirm {label}; LEDs show {state.to_dict()}")
        return state
