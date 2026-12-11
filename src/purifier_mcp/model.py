"""Purifier state model.

The Muji Jet Cleaning purifier has no API. Every control is a physical
button that steps through modes, and each mode has a status LED. This
module describes that behaviour so the simulator and the real hardware
backend share one definition of "what state is the purifier in".
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum


class Speed(str, Enum):
    LOW = "1"
    MEDIUM = "2"
    HIGH = "3"
    AUTO = "auto"


# Order the fan-speed button steps through on each press.
SPEED_CYCLE: list[Speed] = [Speed.LOW, Speed.MEDIUM, Speed.HIGH, Speed.AUTO]

# Order the timer button steps through. Hours; 0 = off.
# TODO(teardown): confirm against the real unit's timer LEDs.
TIMER_CYCLE: list[int] = [0, 1, 2, 4]


class Button(str, Enum):
    POWER = "power"
    SPEED = "speed"
    JET_CLEAN = "jet_clean"
    TIMER = "timer"
    # Child lock is deliberately not exposed to the agent. See docs/decisions.md.


@dataclass
class PurifierState:
    power: bool = False
    speed: Speed = Speed.AUTO
    jet_clean: bool = False
    timer_hours: int = 0

    def to_dict(self) -> dict:
        d = asdict(self)
        d["speed"] = self.speed.value
        return d


def next_in_cycle(cycle: list, current) -> object:
    return cycle[(cycle.index(current) + 1) % len(cycle)]


def presses_needed(cycle: list, current, target) -> int:
    """How many button presses move `current` to `target` in a stepping cycle."""
    return (cycle.index(target) - cycle.index(current)) % len(cycle)
