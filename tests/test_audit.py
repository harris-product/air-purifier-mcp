import asyncio
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from purifier_mcp.audit import AuditLog
from purifier_mcp.backends import SimulatedPurifier
from purifier_mcp.controller import ControlError, PurifierController
from purifier_mcp.model import PurifierState, Speed
from purifier_mcp.policy import Policy, PolicyViolation, QuietHours


def night():
    return datetime(2026, 12, 11, 23, 30, tzinfo=ZoneInfo("Europe/London"))


def make(path=None, **state):
    sim = SimulatedPurifier(PurifierState(**state))
    policy = Policy(QuietHours.parse("22:00-07:00"), clock=night)
    return PurifierController(sim, policy, AuditLog(path))


def test_records_before_after_and_presses():
    c = make(power=True, speed=Speed.LOW)
    asyncio.run(c.set_speed(Speed.AUTO))
    [entry] = c.history()
    assert entry["ok"] is True
    assert entry["before"]["speed"] == "1"
    assert entry["after"]["speed"] == "auto"
    assert entry["presses"] == ["speed", "speed", "speed"]


def test_policy_refusal_is_logged_with_no_presses():
    c = make(power=True)
    with pytest.raises(PolicyViolation):
        asyncio.run(c.set_jet_clean(True))
    [entry] = c.history()
    assert entry["ok"] is False
    assert "quiet hours" in entry["error"]
    assert entry["presses"] == []


def test_override_reason_is_logged():
    c = make(power=True, speed=Speed.LOW)
    asyncio.run(c.set_speed(Speed.HIGH, override_reason="  User: 'blast it, I burnt dinner' "))
    [entry] = c.history()
    assert entry["override_reason"] == "User: 'blast it, I burnt dinner'"


def test_control_error_logged():
    c = make(power=False)
    with pytest.raises(ControlError):
        asyncio.run(c.set_timer(1))
    assert c.history()[0]["error"].startswith("Purifier is off")


def test_history_newest_first_and_limited():
    c = make(power=False)
    asyncio.run(c.set_power(True))
    asyncio.run(c.set_timer(1))
    asyncio.run(c.set_timer(2))
    rows = c.history(limit=2)
    assert [r["args"] for r in rows] == [{"hours": 2}, {"hours": 1}]


def test_status_reads_are_not_logged():
    c = make(power=True)
    asyncio.run(c.status())
    assert c.history() == []


def test_jsonl_file_persists_across_restarts(tmp_path):
    log = tmp_path / "logs" / "actions.jsonl"
    asyncio.run(make(log, power=False).set_power(True))
    asyncio.run(make(log, power=True).set_timer(4))
    lines = log.read_text().splitlines()
    assert [json.loads(line)["action"] for line in lines] == ["set_power", "set_timer"]
    assert len(make(log).history()) == 2
