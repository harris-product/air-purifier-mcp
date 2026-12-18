"""ESPHome backend LED decoding, tested without a device or aioesphomeapi."""

import asyncio

import pytest

from purifier_mcp.audit import AuditLog
from purifier_mcp.backends import ESPHomePurifier, LedReadError
from purifier_mcp.controller import PurifierController
from purifier_mcp.model import Speed


def run(coro):
    return asyncio.run(coro)


def device(**leds) -> ESPHomePurifier:
    dev = ESPHomePurifier("purifier.test")
    dev._client = object()  # pretend we're connected; _connect() returns early
    dev._leds = dict(leds)
    dev.settle_s = 0
    return dev


def test_reads_single_lit_speed_led():
    state = run(device(led_power=True, led_speed_2=True).read_state())
    assert state.power is True
    assert state.speed is Speed.MEDIUM


def test_off_with_no_speed_led_is_fine():
    state = run(device(led_power=False).read_state())
    assert state.power is False


@pytest.mark.parametrize(
    "leds",
    [
        {"led_power": True},  # running, but no speed LED lit
        {"led_power": True, "led_speed_1": True, "led_speed_3": True},  # two lit
    ],
)
def test_ambiguous_speed_leds_raise_instead_of_guessing(leds):
    with pytest.raises(LedReadError, match="expected one speed LED"):
        run(device(**leds).read_state())


def test_rereads_once_when_leds_settle(monkeypatch):
    """Caught mid-change: two LEDs lit on the first look, one on the second."""
    dev = device(led_power=True, led_speed_1=True, led_speed_2=True)

    async def settle(_):
        dev._leds["led_speed_1"] = False

    monkeypatch.setattr("purifier_mcp.backends.asyncio.sleep", settle)
    assert run(dev.read_state()).speed is Speed.MEDIUM


def test_bad_led_read_is_logged_and_nothing_pressed():
    dev = device(led_power=True)
    audit = AuditLog(path=None)
    c = PurifierController(dev, audit=audit)
    with pytest.raises(LedReadError):
        run(c.set_speed(Speed.LOW))
    (entry,) = audit.recent(1)
    assert entry["ok"] is False
    assert "speed LED" in entry["error"]
    assert entry["presses"] == []
