"""Closed-loop control: press, read the LEDs back, verify.

The purifier's buttons only step through modes, so "set speed to 3" means
"press until the speed-3 LED is lit". Reading the LEDs after every change
means the agent always reports the real state, even if someone pressed a
button by hand in the meantime.

Every request is checked against the operating policy before any button
is pressed, and every request (including refusals) goes into the audit log.

Requests run one at a time. MCP clients can issue tool calls in parallel, and
two button sequences interleaved on a step-through device would each miscount
presses and log the other's.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from .audit import AuditEntry, AuditLog, now_iso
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
        audit: AuditLog | None = None,
        max_attempts: int = 2,
    ) -> None:
        self.backend = backend
        self.policy = policy or Policy(quiet_hours=None)
        self.audit = audit or AuditLog(path=None)
        self.max_attempts = max_attempts
        self._presses: list[str] = []
        # One action at a time, and no status reads mid-action (which would
        # report a transient state such as speed 3 on the way from 2 to auto).
        self._lock = asyncio.Lock()

    async def status(self) -> PurifierState:
        async with self._lock:
            return await self.backend.read_state()

    async def _set_power(self, on: bool) -> PurifierState:
        for _ in range(self.max_attempts):
            state = await self.backend.read_state()
            if state.power == on:
                return state
            await self._press(Button.POWER)
        return await self._verify(lambda s: s.power == on, f"power={'on' if on else 'off'}")

    async def _set_speed(self, target: Speed, override_reason: str | None = None) -> PurifierState:
        self.policy.check_speed(target, override_reason)
        await self._require_on()
        for _ in range(self.max_attempts):
            state = await self.backend.read_state()
            for _ in range(presses_needed(SPEED_CYCLE, state.speed, target)):
                await self._press(Button.SPEED)
        return await self._verify(lambda s: s.speed == target, f"speed={target.value}")

    async def _set_jet_clean(self, on: bool, override_reason: str | None = None) -> PurifierState:
        self.policy.check_jet_clean(on, override_reason)
        await self._require_on()
        for _ in range(self.max_attempts):
            state = await self.backend.read_state()
            if state.jet_clean == on:
                return state
            await self._press(Button.JET_CLEAN)
        return await self._verify(lambda s: s.jet_clean == on, f"jet_clean={on}")

    async def _set_timer(self, hours: int) -> PurifierState:
        if hours not in TIMER_CYCLE:
            raise ValueError(f"Timer must be one of {TIMER_CYCLE} hours")
        await self._require_on()
        for _ in range(self.max_attempts):
            state = await self.backend.read_state()
            for _ in range(presses_needed(TIMER_CYCLE, state.timer_hours, hours)):
                await self._press(Button.TIMER)
        return await self._verify(lambda s: s.timer_hours == hours, f"timer={hours}h")

    # --- audited public API -------------------------------------------------

    async def set_power(self, on: bool) -> PurifierState:
        return await self._act("set_power", {"on": on}, None, lambda: self._set_power(on))

    async def set_speed(self, target: Speed, override_reason: str | None = None) -> PurifierState:
        return await self._act(
            "set_speed", {"speed": target.value}, override_reason,
            lambda: self._set_speed(target, override_reason),
        )

    async def set_jet_clean(self, on: bool, override_reason: str | None = None) -> PurifierState:
        return await self._act(
            "set_jet_clean", {"on": on}, override_reason,
            lambda: self._set_jet_clean(on, override_reason),
        )

    async def set_timer(self, hours: int) -> PurifierState:
        return await self._act("set_timer", {"hours": hours}, None, lambda: self._set_timer(hours))

    def history(self, limit: int = 20) -> list[dict]:
        return self.audit.recent(limit)

    # --- internals -----------------------------------------------------------

    async def _act(
        self,
        action: str,
        args: dict,
        override_reason: str | None,
        run: Callable[[], Awaitable[PurifierState]],
    ) -> PurifierState:
        async with self._lock:
            return await self._act_locked(action, args, override_reason, run)

    async def _act_locked(
        self,
        action: str,
        args: dict,
        override_reason: str | None,
        run: Callable[[], Awaitable[PurifierState]],
    ) -> PurifierState:
        self._presses = []
        entry = AuditEntry(at=now_iso(), action=action, args=args, ok=False)
        if override_reason and override_reason.strip():
            entry.override_reason = override_reason.strip()
        try:
            entry.before = (await self.backend.read_state()).to_dict()
        except Exception as e:  # device unreachable: log the attempt, then re-raise
            entry.error = f"Could not read state: {e}"
            self.audit.record(entry)
            raise
        try:
            state = await run()
        except Exception as e:
            entry.error = str(e)
            raise
        else:
            entry.ok = True
            entry.after = state.to_dict()
            return state
        finally:
            entry.presses = list(self._presses)
            self.audit.record(entry)

    async def _press(self, button: Button) -> None:
        self._presses.append(button.value)
        await self.backend.press(button)

    async def _require_on(self) -> None:
        if not (await self.backend.read_state()).power:
            raise ControlError("Purifier is off. Turn it on first.")

    async def _verify(self, ok, label: str) -> PurifierState:
        state = await self.backend.read_state()
        if not ok(state):
            raise ControlError(f"Could not confirm {label}; LEDs show {state.to_dict()}")
        return state
