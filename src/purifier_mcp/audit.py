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
        return self.read(limit)[0]

    def read(self, limit: int = 20) -> tuple[list[dict], int]:
        """Newest-first entries, plus how many lines in the file couldn't be parsed.

        A line can be damaged if the process dies mid-write or someone edits the
        file by hand. One bad line shouldn't hide the rest of the history, so
        it's skipped and counted rather than raised.
        """
        skipped = 0
        if self.path is None:
            rows = [asdict(e) for e in self._memory]
        elif self.path.exists():
            rows = []
            with self.path.open(encoding="utf-8", errors="replace") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                    except json.JSONDecodeError:
                        skipped += 1
                        continue
                    if not isinstance(row, dict):
                        skipped += 1
                        continue
                    rows.append(row)
        else:
            rows = []
        return rows[-limit:][::-1], skipped  # newest first


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
