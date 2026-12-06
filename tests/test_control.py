"""Control entity tests, against the fake controller on localhost."""

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.novastar_vx.const import CONF_ALLOW_CONTROL
from custom_components.novastar_vx.coordinator import HOLD_FAILED_READS
from custom_components.novastar_vx.protocol import (
    ADDR_VIDEO_DISPLAY_MODE,
    ADDR_VIDEO_FTB_TIME,
    ADDR_VIDEO_WINDOWS,
)

from .fake_device import FakeController
from .test_init import _setup

CONTROL_ENTITIES = [
    "select.novastar_vx1000_display_mode",
    "switch.novastar_vx1000_freeze_image",
    "switch.novastar_vx1000_black_out",
    "number.novastar_vx1000_brightness",
    "number.novastar_vx1000_fade_to_black_time",
    "select.novastar_vx1000_layer_1_input",
    "select.novastar_vx1000_layer_2_input",
    "select.novastar_vx1000_layer_3_input",
]


async def test_no_control_entities_by_default(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    await _setup(hass, fake_controller)
    for entity_id in CONTROL_ENTITIES:
        assert hass.states.get(entity_id) is None
    assert fake_controller.writes == []


async def test_control_entities_show_state(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    await _setup(hass, fake_controller, **{CONF_ALLOW_CONTROL: True})
    assert hass.states.get("select.novastar_vx1000_display_mode").state == "normal"
    assert hass.states.get("switch.novastar_vx1000_freeze_image").state == "off"
    assert hass.states.get("switch.novastar_vx1000_black_out").state == "off"
    assert hass.states.get("number.novastar_vx1000_fade_to_black_time").state == "1.0"
    assert hass.states.get("number.novastar_vx1000_brightness").state == "100"
    assert hass.states.get("select.novastar_vx1000_layer_1_input").state == "hdmi_1"
    assert hass.states.get("select.novastar_vx1000_layer_2_input").state == "hdmi_2"
    layer_3 = hass.states.get("select.novastar_vx1000_layer_3_input")
    assert layer_3.state == "dvi_1"
    assert layer_3.attributes["enabled"] is False
    assert layer_3.attributes["options"] == ["hdmi_1", "hdmi_2", "dvi_1", "dvi_2"]
    assert fake_controller.writes == []  # showing state never writes


async def test_control_commands(hass: HomeAssistant, fake_controller: FakeController) -> None:
    await _setup(hass, fake_controller, **{CONF_ALLOW_CONTROL: True})

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.novastar_vx1000_freeze_image"}, blocking=True
    )
    assert fake_controller.control[ADDR_VIDEO_DISPLAY_MODE] == b"\x04"
    assert hass.states.get("switch.novastar_vx1000_freeze_image").state == "on"
    assert hass.states.get("select.novastar_vx1000_display_mode").state == "freeze"

    # Black replaces freeze, and "freeze off" then leaves the blackout alone.
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.novastar_vx1000_black_out"}, blocking=True
    )
    writes = len(fake_controller.writes)
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.novastar_vx1000_freeze_image"}, blocking=True
    )
    assert len(fake_controller.writes) == writes
    assert fake_controller.control[ADDR_VIDEO_DISPLAY_MODE] == b"\x05"
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.novastar_vx1000_black_out"}, blocking=True
    )
    assert fake_controller.control[ADDR_VIDEO_DISPLAY_MODE] == b"\x03"

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.novastar_vx1000_brightness", "value": 50},
        blocking=True,
    )
    assert fake_controller.brightness == bytes([round(50 * 255 / 100)])
    assert hass.states.get("number.novastar_vx1000_brightness").state == "50"

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.novastar_vx1000_fade_to_black_time", "value": 1.5},
        blocking=True,
    )
    assert fake_controller.control[ADDR_VIDEO_FTB_TIME] == bytes([75, 0])
    assert hass.states.get("number.novastar_vx1000_fade_to_black_time").state == "1.5"

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.novastar_vx1000_layer_2_input", "option": "dvi_2"},
        blocking=True,
    )
    assert fake_controller.windows[16 + 48 + 2 : 16 + 48 + 5] == bytes([3, 1, 0x6A])
    assert hass.states.get("select.novastar_vx1000_layer_2_input").state == "dvi_2"
    assert hass.states.get("select.novastar_vx1000_layer_1_input").state == "hdmi_1"

    # The next poll reads the real values back.
    entry = hass.config_entries.async_entries("novastar_vx")[0]
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("select.novastar_vx1000_display_mode").state == "normal"
    assert hass.states.get("number.novastar_vx1000_brightness").state == "50"
    assert hass.states.get("number.novastar_vx1000_fade_to_black_time").state == "1.5"


async def test_failed_command_raises_and_keeps_state(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    await _setup(hass, fake_controller, **{CONF_ALLOW_CONTROL: True})
    fake_controller.reject_writes = True
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": "select.novastar_vx1000_display_mode", "option": "black"},
            blocking=True,
        )
    assert hass.states.get("select.novastar_vx1000_display_mode").state == "normal"


async def test_turning_control_off_removes_entities(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    entry = await _setup(hass, fake_controller, **{CONF_ALLOW_CONTROL: True})
    assert hass.states.get("select.novastar_vx1000_display_mode") is not None

    hass.config_entries.async_update_entry(entry, options={CONF_ALLOW_CONTROL: False})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.LOADED
    for entity_id in CONTROL_ENTITIES:
        assert hass.states.get(entity_id) is None
        assert er.async_get(hass).async_get(entity_id) is None
    assert fake_controller.writes == []


async def test_retired_entities_are_removed(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """Entities of 1.1.0-1.1.2 that a VX1000 can't honour are dropped on upgrade."""
    entry = await _setup(hass, fake_controller, **{CONF_ALLOW_CONTROL: True})
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "select", "novastar_vx", f"{entry.entry_id}_input_source", config_entry=entry
    )
    assert registry.async_get(old.entity_id) is not None

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert registry.async_get(old.entity_id) is None
    assert hass.states.get("select.novastar_vx1000_display_mode") is not None


async def test_quick_refresh_shows_outside_changes(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """Changes made elsewhere show up without waiting for the full poll."""
    entry = await _setup(hass, fake_controller, **{CONF_ALLOW_CONTROL: True})
    coord = entry.runtime_data
    assert hass.states.get("select.novastar_vx1000_display_mode").state == "normal"
    assert hass.states.get("select.novastar_vx1000_layer_1_input").state == "hdmi_1"

    # Someone freezes the picture, sets brightness and switches layer 1 in V-Can.
    fake_controller.control[ADDR_VIDEO_DISPLAY_MODE] = b"\x04"
    fake_controller.brightness = b"\x80"
    fake_controller.windows[16 + 2 : 16 + 5] = bytes([2, 0, 0x69])
    # The monitor output changes too, and HDMI 2 gets a signal.
    fake_controller.monitor_resolution = (
        b"\x00"
        + (1024).to_bytes(2, "little")
        + (768).to_bytes(2, "little")
        + (5000).to_bytes(2, "little")
    )
    record = bytearray(fake_controller.input_table[32:64])
    record[2] = 1
    fake_controller.input_table = (
        fake_controller.input_table[:32] + bytes(record) + fake_controller.input_table[64:]
    )

    next_poll = coord._unsub_refresh  # the full poll stays scheduled
    await coord.async_fast_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get("select.novastar_vx1000_display_mode").state == "freeze"
    assert hass.states.get("switch.novastar_vx1000_freeze_image").state == "on"
    assert hass.states.get("number.novastar_vx1000_brightness").state == "50"
    assert hass.states.get("select.novastar_vx1000_layer_1_input").state == "dvi_1"
    assert hass.states.get("sensor.novastar_vx1000_monitor_output_resolution").state == "1024x768"
    assert hass.states.get("sensor.novastar_vx1000_input_hdmi_2_resolution").state == "1920x1080"
    assert coord._unsub_refresh is next_poll  # the quick refresh did not reset the poll timer
    assert fake_controller.writes == []  # refreshing never writes


async def test_quick_refresh_without_control(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """Without control, only the read-only resolutions are refreshed."""
    entry = await _setup(hass, fake_controller)
    fake_controller.output_resolution = (
        bytes(3)
        + (3840).to_bytes(2, "little")
        + (1080).to_bytes(2, "little")
        + (6000).to_bytes(2, "little")
    )
    await entry.runtime_data.async_fast_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("sensor.novastar_vx1000_output_resolution").state == "3840x1080"
    assert hass.states.get("select.novastar_vx1000_display_mode") is None
    assert fake_controller.writes == []


async def test_quick_refresh_stays_quiet_when_nothing_changed(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """Entities are only told to update when a value changed, not every few seconds."""
    entry = await _setup(hass, fake_controller, **{CONF_ALLOW_CONTROL: True})
    coord = entry.runtime_data
    updates: list[int] = []
    coord.async_add_listener(lambda: updates.append(1))

    await coord.async_fast_refresh()
    assert updates == []

    fake_controller.brightness = b"\x80"
    await coord.async_fast_refresh()
    assert updates == [1]
    assert hass.states.get("number.novastar_vx1000_brightness").state == "50"


async def test_a_read_without_answer_is_asked_again(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """One lost reply must not empty the list of layers."""
    entry = await _setup(hass, fake_controller, **{CONF_ALLOW_CONTROL: True})
    fake_controller.refuse_reads[ADDR_VIDEO_WINDOWS] = 1
    layers = await entry.runtime_data.client.read_layers()
    assert len(layers) == 3
    assert fake_controller.refuse_reads[ADDR_VIDEO_WINDOWS] == 0


async def test_input_selection_survives_a_few_failed_reads(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """The last known input stays for some updates, then shows as unknown if reads keep failing."""
    entry = await _setup(hass, fake_controller, **{CONF_ALLOW_CONTROL: True})
    coord = entry.runtime_data
    layer_1 = "select.novastar_vx1000_layer_1_input"
    assert hass.states.get(layer_1).state == "hdmi_1"

    fake_controller.refuse_reads[ADDR_VIDEO_WINDOWS] = 1000  # the controller stops answering
    for _ in range(HOLD_FAILED_READS):
        await coord.async_fast_refresh()
        assert hass.states.get(layer_1).state == "hdmi_1"
    await coord.async_fast_refresh()
    assert hass.states.get(layer_1).state == "unknown"

    # When it answers again, the value is back at once.
    fake_controller.refuse_reads.clear()
    await coord.async_fast_refresh()
    assert hass.states.get(layer_1).state == "hdmi_1"
