"""ESPHome backend LED decoding, tested without a device or aioesphomeapi."""

import asyncio
import sys
from types import SimpleNamespace

import pytest

from purifier_mcp.audit import AuditLog
from purifier_mcp.backends import DeviceUnavailable, ESPHomePurifier, LedReadError
from purifier_mcp.controller import PurifierController
from purifier_mcp.model import Button, Speed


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


# --- connection loss ------------------------------------------------------------
# A fake aioesphomeapi module, so reconnect behaviour is tested without the
# library or a device. Entity classes are matched by name, as in the backend.


class ButtonInfo:
    def __init__(self, object_id, key):
        self.object_id, self.key = object_id, key


class BinarySensorInfo(ButtonInfo):
    pass


class FakeAPIClient:
    """Serves whatever `leds` holds at connect time; records connects and presses."""

    leds: dict[str, bool] = {}
    refuse = False
    instances: list["FakeAPIClient"] = []

    def __init__(self, host, port, password, noise_psk=None):
        self.on_stop = None
        self.pressed: list[int] = []
        self.dropped = False
        FakeAPIClient.instances.append(self)

    async def connect(self, on_stop=None, login=False):
        if FakeAPIClient.refuse:
            raise ConnectionRefusedError("connection refused")
        self.on_stop = on_stop

    async def list_entities_services(self):
        names = list(FakeAPIClient.leds)
        sensors = [BinarySensorInfo(n, i) for i, n in enumerate(names)]
        buttons = [ButtonInfo("press_speed", 100), ButtonInfo("press_power", 101)]
        return sensors + buttons, []

    def subscribe_states(self, cb):
        for i, lit in enumerate(FakeAPIClient.leds.values()):
            cb(SimpleNamespace(key=i, state=lit))

    def button_command(self, key):
        if self.dropped:
            raise ConnectionResetError("socket closed")
        self.pressed.append(key)


@pytest.fixture
def esphome(monkeypatch):
    FakeAPIClient.leds = {"led_power": True, "led_speed_2": True}
    FakeAPIClient.refuse = False
    FakeAPIClient.instances = []
    monkeypatch.setitem(sys.modules, "aioesphomeapi", SimpleNamespace(APIClient=FakeAPIClient))

    async def no_wait(_):
        return None

    monkeypatch.setattr("purifier_mcp.backends.asyncio.sleep", no_wait)
    return ESPHomePurifier("purifier.test")


def test_disconnect_drops_cached_leds_and_next_read_reconnects(esphome):
    async def scenario():
        assert (await esphome.read_state()).speed is Speed.MEDIUM
        # Someone presses the button by hand while the ESP32 is rebooting.
        FakeAPIClient.leds = {"led_power": True, "led_speed_3": True}
        await FakeAPIClient.instances[0].on_stop(False)
        assert esphome._leds == {}
        return await esphome.read_state()

    assert run(scenario()).speed is Speed.HIGH
    assert len(FakeAPIClient.instances) == 2


def test_unreachable_device_raises_device_unavailable(esphome):
    FakeAPIClient.refuse = True
    with pytest.raises(DeviceUnavailable, match="purifier.test:6053"):
        run(esphome.read_state())
    assert esphome._client is None
    FakeAPIClient.refuse = False
    assert run(esphome.read_state()).power is True  # recovers once it's back


def test_press_on_dropped_connection_raises_and_reconnects_next_time(esphome):
    async def scenario():
        await esphome.read_state()
        FakeAPIClient.instances[0].dropped = True
        with pytest.raises(DeviceUnavailable, match="may not have happened"):
            await esphome.press(Button.SPEED)
        await esphome.press(Button.SPEED)

    run(scenario())
    assert len(FakeAPIClient.instances) == 2
    assert FakeAPIClient.instances[1].pressed == [100]


def test_missing_power_led_reading_is_not_reported_as_off():
    with pytest.raises(LedReadError, match="power LED"):
        run(device(led_speed_1=True).read_state())


def test_unreachable_device_is_logged_and_flagged_to_the_agent(esphome):
    from purifier_mcp import server

    FakeAPIClient.refuse = True
    audit = AuditLog(path=None)
    c = PurifierController(esphome, audit=audit)
    result = run(server._run(c.set_speed(Speed.LOW)))
    assert result["ok"] is False
    assert result["device_unreachable"] is True
    (entry,) = audit.recent(1)
    assert entry["ok"] is False and "Can't reach" in entry["error"]
