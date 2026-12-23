"""Backends that turn button presses into a real (or simulated) purifier.

Both backends expose the same two primitives the hardware actually has:
press a button, and read the LEDs. All higher-level behaviour (set speed
to 3, turn on jet clean) lives in controller.py and works on either.
"""

from __future__ import annotations

import asyncio
from typing import ClassVar, Protocol

from .model import (
    SPEED_CYCLE,
    TIMER_CYCLE,
    Button,
    PurifierState,
    Speed,
    next_in_cycle,
)


class LedReadError(RuntimeError):
    """The status LEDs don't describe a valid state, so we refuse to guess one."""


class DeviceUnavailable(RuntimeError):
    """The ESP32 can't be reached, so there is no fresh LED reading to report."""


class PurifierBackend(Protocol):
    async def press(self, button: Button) -> None: ...
    async def read_state(self) -> PurifierState: ...


class SimulatedPurifier:
    """Behaves like the real unit, so the MCP server runs without hardware.

    `drift` lets tests mimic someone pressing a button by hand between
    agent calls, which is the failure a blind button-pusher can't detect.
    """

    def __init__(self, state: PurifierState | None = None) -> None:
        self.state = state or PurifierState()
        self.press_log: list[Button] = []

    async def press(self, button: Button) -> None:
        self.press_log.append(button)
        s = self.state
        if button is Button.POWER:
            s.power = not s.power
            if not s.power:
                s.jet_clean = False
                s.timer_hours = 0
            return
        if not s.power:
            return  # the real unit ignores mode buttons while off
        if button is Button.SPEED:
            s.speed = next_in_cycle(SPEED_CYCLE, s.speed)
        elif button is Button.JET_CLEAN:
            s.jet_clean = not s.jet_clean
        elif button is Button.TIMER:
            s.timer_hours = next_in_cycle(TIMER_CYCLE, s.timer_hours)

    async def read_state(self) -> PurifierState:
        return PurifierState(**vars(self.state))


class ESPHomePurifier:
    """Talks to the ESP32 inside the purifier over the ESPHome native API.

    Expects the entity names defined in firmware/purifier.yaml:
    buttons `press_<button>` and binary sensors `led_<name>`.
    """

    LED_SPEED: ClassVar[dict[str, Speed]] = {
        "led_speed_1": Speed.LOW,
        "led_speed_2": Speed.MEDIUM,
        "led_speed_3": Speed.HIGH,
        "led_speed_auto": Speed.AUTO,
    }
    LED_TIMER: ClassVar[dict[str, int]] = {"led_timer_1h": 1, "led_timer_2h": 2, "led_timer_4h": 4}
    # How long to wait before re-reading LEDs that looked inconsistent.
    settle_s: ClassVar[float] = 0.3
    # How long to wait after connecting for the first LED states to arrive.
    initial_states_s: ClassVar[float] = 0.5

    def __init__(self, host: str, encryption_key: str | None = None, port: int = 6053) -> None:
        self.host, self.port, self.key = host, port, encryption_key
        self._client = None
        self._buttons: dict[str, int] = {}
        self._sensor_keys: dict[int, str] = {}
        self._leds: dict[str, bool] = {}
        self._lock = asyncio.Lock()

    async def _connect(self) -> None:
        if self._client is not None:
            return
        from aioesphomeapi import APIClient  # optional dependency

        client = APIClient(self.host, self.port, None, noise_psk=self.key)
        try:
            await client.connect(on_stop=self._on_stop, login=True)
            entities, _ = await client.list_entities_services()
        except Exception as e:  # refused, timed out, bad key, dropped mid-handshake
            self._forget_connection()
            raise DeviceUnavailable(
                f"Can't reach the purifier at {self.host}:{self.port} ({e}). "
                "Check it's plugged in and on the network; its state is unknown."
            ) from e
        for e in entities:
            kind = type(e).__name__
            if kind == "ButtonInfo":
                self._buttons[e.object_id] = e.key
            elif kind == "BinarySensorInfo":
                self._sensor_keys[e.key] = e.object_id

        def on_state(state) -> None:
            name = self._sensor_keys.get(state.key)
            if name is not None:
                self._leds[name] = bool(state.state)

        client.subscribe_states(on_state)
        self._client = client
        await asyncio.sleep(self.initial_states_s)  # let initial states arrive

    async def _on_stop(self, expected_disconnect: bool) -> None:
        """Called by aioesphomeapi when the connection ends (ESP32 reboot, Wi-Fi drop)."""
        self._forget_connection()

    def _forget_connection(self) -> None:
        # Cached LED values stop being true the moment the connection goes.
        # Clearing them means the next call reconnects and reads fresh state
        # instead of reporting what the LEDs showed before the drop.
        self._client = None
        self._leds.clear()
        self._buttons.clear()
        self._sensor_keys.clear()

    async def press(self, button: Button) -> None:
        async with self._lock:
            await self._connect()
            key = self._buttons.get(f"press_{button.value}")
            if key is None:
                raise RuntimeError(f"Firmware has no button 'press_{button.value}'")
            try:
                self._client.button_command(key)
            except Exception as e:  # connection went away between calls
                self._forget_connection()
                raise DeviceUnavailable(
                    f"Lost connection to the purifier while pressing {button.value} ({e}). "
                    "The press may not have happened; read the status again before retrying."
                ) from e
            # Give the purifier's MCU time to react and update its LEDs.
            await asyncio.sleep(0.4)

    async def read_state(self) -> PurifierState:
        await self._connect()
        try:
            return self._decode(self._leds)
        except LedReadError:
            # LEDs can be mid-change straight after a press, or a sample can
            # catch a multiplexed row switching. Look once more before failing.
            await asyncio.sleep(self.settle_s)
            return self._decode(self._leds)

    @classmethod
    def _decode(cls, leds: dict[str, bool]) -> PurifierState:
        if "led_power" not in leds:
            # No reading yet (just connected, or the sensor isn't reporting).
            # Defaulting to "off" would be a guess.
            raise LedReadError(
                "No reading from the power LED yet. Check the purifier or the LED wiring."
            )
        power = leds["led_power"]
        lit = [s for name, s in cls.LED_SPEED.items() if leds.get(name)]
        if power and len(lit) != 1:
            # While running, exactly one speed LED should be lit. Guessing here
            # would report a state the device isn't in (decision 003).
            # TODO(teardown): confirm the speed LEDs stay lit during jet clean.
            shown = ", ".join(s.value for s in lit) or "none"
            raise LedReadError(
                f"Can't read fan speed: expected one speed LED lit, saw {shown}. "
                "Check the purifier or the LED wiring before retrying."
            )
        timer = next((h for name, h in cls.LED_TIMER.items() if leds.get(name)), 0)
        return PurifierState(
            power=power,
            speed=lit[0] if lit else Speed.AUTO,
            jet_clean=leds.get("led_jet_clean", False),
            timer_hours=timer,
        )
