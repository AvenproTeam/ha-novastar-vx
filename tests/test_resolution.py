"""Input and output resolution sensor tests, against the fake controller on localhost."""

from homeassistant.core import HomeAssistant

from custom_components.novastar_vx.protocol import (
    NovaClient,
    decode_input_signal,
    decode_monitor_resolution,
    decode_output_resolution,
    input_label,
)

from .fake_device import FakeController
from .test_init import _setup


def test_decode_input_signal() -> None:
    record = bytes([0x61, 0, 1]) + bytes.fromhex("80 07 38 04 1a 41") + bytes(23)
    item = decode_input_signal(record)
    assert (item.signal, item.locked, item.width, item.height) == (0x61, True, 1920, 1080)
    assert item.refresh == 60.0
    # 59.94 Hz is 16683 microseconds per frame.
    record = bytes([0x62, 0, 0]) + bytes.fromhex("80 07 38 04 2b 41") + bytes(23)
    assert decode_input_signal(record).refresh == 59.94
    assert decode_input_signal(record).locked is False


def test_decode_output_resolution() -> None:
    data = bytes.fromhex("00 00 00 00 08 80 04 70 17")
    res = decode_output_resolution(data)
    assert (res.width, res.height, res.refresh) == (2048, 1152, 60.0)
    assert decode_output_resolution(bytes(9)) is None
    assert decode_output_resolution(b"\x00") is None


def test_decode_monitor_resolution() -> None:
    # What V-Can wrote when the monitor output was set to 1024x768 at 50 Hz.
    res = decode_monitor_resolution(bytes.fromhex("00 00 04 00 03 88 13"))
    assert (res.width, res.height, res.refresh) == (1024, 768, 50.0)
    assert decode_monitor_resolution(bytes(7)) is None


def test_input_labels() -> None:
    assert [input_label(s) for s in (0x61, 0x62, 0x69, 0x30, 0xE9, 0xE0)] == [
        "HDMI 1",
        "HDMI 2",
        "DVI 1",
        "SDI",
        "OPT 1",
        "DVI mosaic",
    ]


async def test_poll_reads_resolutions(fake_controller: FakeController) -> None:
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        status = await client.poll({0: 3, 1: 3})
        assert status.output_resolution.width == 2048
        assert status.monitor_resolution.height == 1080
        assert [i.signal for i in status.input_signals] == [0x61, 0x62, 0x69, 0x6A]
        assert [i.locked for i in status.input_signals] == [True, False, False, False]
        assert fake_controller.writes == []
    finally:
        await client.close()


async def test_resolution_sensors(hass: HomeAssistant, fake_controller: FakeController) -> None:
    # Reading resolutions needs no control permission.
    await _setup(hass, fake_controller)

    out = hass.states.get("sensor.novastar_vx1000_output_resolution")
    assert out.state == "2048x1152"
    assert out.attributes["refresh_rate"] == 60.0

    monitor = hass.states.get("sensor.novastar_vx1000_monitor_output_resolution")
    assert monitor.state == "1920x1080"
    assert monitor.attributes["refresh_rate"] == 60.0

    hdmi1 = hass.states.get("sensor.novastar_vx1000_input_hdmi_1_resolution")
    assert hdmi1.state == "1920x1080"
    assert hdmi1.attributes["signal"] is True
    assert hdmi1.attributes["refresh_rate"] == 60.0

    hdmi2 = hass.states.get("sensor.novastar_vx1000_input_hdmi_2_resolution")
    assert hdmi2.state == "unknown"
    assert hdmi2.attributes["signal"] is False

    assert hass.states.get("sensor.novastar_vx1000_input_dvi_1_resolution") is not None
    assert fake_controller.writes == []
