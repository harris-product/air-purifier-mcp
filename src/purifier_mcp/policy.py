"""Operating rules the agent must follow, enforced in code rather than in the prompt.

Quiet hours: overnight, the loud modes (speed 3 and jet clean) are blocked
unless a person has explicitly asked for them. Same idea as an interlock on
industrial equipment: the agent can't talk its way past it, and every
override is recorded.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time
from zoneinfo import ZoneInfo

from .model import Speed

DEFAULT_QUIET_HOURS = "22:00-07:00"
DEFAULT_TZ = "Europe/London"


class PolicyViolation(RuntimeError):
    pass


@dataclass(frozen=True)
class QuietHours:
    start: time
    end: time
    tz: ZoneInfo

    @classmethod
    def parse(cls, spec: str, tz: str = DEFAULT_TZ) -> QuietHours | None:
        """Parse "22:00-07:00". An empty string disables quiet hours."""
        spec = spec.strip()
        if not spec:
            return None
        try:
            a, b = spec.split("-")
            return cls(time.fromisoformat(a.strip()), time.fromisoformat(b.strip()), ZoneInfo(tz))
        except ValueError as e:
            raise ValueError(f"Quiet hours must look like 22:00-07:00, got {spec!r}") from e

    def active(self, now: datetime) -> bool:
        t = now.astimezone(self.tz).time()
        if self.start <= self.end:
            return self.start <= t < self.end
        return t >= self.start or t < self.end  # window wraps past midnight

    def describe(self) -> str:
        return f"{self.start:%H:%M}-{self.end:%H:%M} {self.tz.key}"


class Policy:
    def __init__(
        self,
        quiet_hours: QuietHours | None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.quiet_hours = quiet_hours
        self.clock = clock or (lambda: datetime.now().astimezone())

    @classmethod
    def from_env(cls) -> Policy:
        spec = os.environ.get("PURIFIER_QUIET_HOURS", DEFAULT_QUIET_HOURS)
        tz = os.environ.get("PURIFIER_TZ", DEFAULT_TZ)
        return cls(QuietHours.parse(spec, tz))

    def check_loud(self, what: str, override_reason: str | None) -> None:
        """Raise if a loud mode is requested during quiet hours without an override."""
        qh = self.quiet_hours
        if qh is None or not qh.active(self.clock()):
            return
        if override_reason and override_reason.strip():
            return
        raise PolicyViolation(
            f"{what} is blocked during quiet hours ({qh.describe()}). "
            "Only retry with override_reason if the person explicitly asked for it."
        )

    def check_speed(self, target: Speed, override_reason: str | None) -> None:
        if target is Speed.HIGH:
            self.check_loud("Speed 3", override_reason)

    def check_jet_clean(self, on: bool, override_reason: str | None) -> None:
        if on:
            self.check_loud("Jet clean", override_reason)
