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


def test_damaged_lines_are_skipped_not_fatal(tmp_path):
    log = tmp_path / "actions.jsonl"
    asyncio.run(make(log, power=False).set_power(True))
    with log.open("a", encoding="utf-8") as f:
        f.write('{"at": "2026-12-13T07:00:00+00:00", "action": "set_ti\n')  # cut off mid-write
        f.write("null\n")
        f.write("\n")
    asyncio.run(make(log, power=True).set_timer(2))

    rows, skipped = AuditLog(log).read()
    assert [r["action"] for r in rows] == ["set_timer", "set_power"]
    assert skipped == 2
    assert len(make(log).history()) == 2


def test_clean_log_reports_nothing_skipped(tmp_path):
    log = tmp_path / "actions.jsonl"
    asyncio.run(make(log, power=False).set_power(True))
    assert AuditLog(log).read()[1] == 0
    assert AuditLog(None).read() == ([], 0)


def test_get_history_tool_flags_unreadable_lines(tmp_path, monkeypatch):
    from purifier_mcp import server

    log = tmp_path / "actions.jsonl"
    log.write_text("not json\n")
    monkeypatch.setattr(server, "_controller", make(log, power=False))
    asyncio.run(server._controller.set_power(True))

    result = asyncio.run(server.get_history())
    assert result["ok"] is True
    assert [r["action"] for r in result["actions"]] == ["set_power"]
    assert result["unreadable_lines"] == 1


def test_get_history_tool_omits_flag_when_clean(monkeypatch):
    from purifier_mcp import server

    monkeypatch.setattr(server, "_controller", make(power=False))
    asyncio.run(server._controller.set_power(True))
    result = asyncio.run(server.get_history())
    assert "unreadable_lines" not in result
