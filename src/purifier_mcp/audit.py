"""Append-only record of every action the agent takes.

One JSON object per line: when, what was asked, the state before and
after (as read from the LEDs), how many buttons were pressed, and whether
it worked. Refusals and overrides are recorded too.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

DEFAULT_LOG = Path.home() / ".air-purifier-mcp" / "actions.jsonl"


@dataclass
class AuditEntry:
    at: str
    action: str
    args: dict
    ok: bool
    before: dict | None = None
    after: dict | None = None
    presses: list[str] = field(default_factory=list)
    error: str | None = None
    override_reason: str | None = None


class AuditLog:
    def __init__(self, path: Path | None) -> None:
        """`path=None` keeps entries in memory only (tests, simulator demos)."""
        self.path = path
        self._memory: list[AuditEntry] = []
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> AuditLog:
        raw = os.environ.get("PURIFIER_LOG")
        return cls(Path(raw).expanduser() if raw else DEFAULT_LOG)

    def record(self, entry: AuditEntry) -> None:
        if self.path is None:
            self._memory.append(entry)
            return
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(entry)) + "\n")

    def recent(self, limit: int = 20) -> list[dict]:
        if self.path is None:
            rows = [asdict(e) for e in self._memory]
        elif self.path.exists():
            with self.path.open(encoding="utf-8") as f:
                rows = [json.loads(line) for line in f if line.strip()]
        else:
            rows = []
        return rows[-limit:][::-1]  # newest first


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
