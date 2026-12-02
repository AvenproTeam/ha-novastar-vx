"""Tests for the request load: spacing, pause, statistics, light sensor, defaults."""

from __future__ import annotations

import time
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.novastar_vx.const import (
    CONF_ALLOW_CONTROL,
    CONF_CONTROL_INTERVAL,
    CONF_LAYOUT,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)
from custom_components.novastar_vx.discovery import async_scan
from custom_components.novastar_vx.protocol import (
    Illuminance,
    NovaClient,
    decode_illuminance,
)

from .fake_device import FakeController
from .test_init import _setup


def test_decode_illuminance() -> None:
    # What the real VX1000 returned: valid, 16 lux.
    assert decode_illuminance(bytes.fromhex("08 80")) == Illuminance(valid=True, lux=16)
    # (0x12 << 8 + 0x34) * 2 with the top bit set on the second byte.
    assert decode_illuminance(bytes([0x34, 0x92])) == Illuminance(valid=True, lux=0x1234 * 2)
    assert decode_illuminance(bytes.fromhex("08 00")) == Illuminance(valid=False)
    assert decode_illuminance(b"\x08") is None


async def test_requests_are_spaced(fake_controller: FakeController) -> None:
    client = NovaClient("127.0.0.1", fake_controller.port, min_gap=0.05)
    try:
        started = time.monotonic()
        for _ in range(5):
            await client.read_model_id()
        elapsed = time.monotonic() - started
        # Five requests, four gaps of 50 ms between them.
        assert elapsed >= 0.2
    finally:
        await client.close()


async def test_request_statistics(fake_controller: FakeController) -> None:
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        assert client.stats.per_minute == 0
        await client.read_model_id()
        await client.read(1, 0, 99, 0x0, 2)  # a card that doesn't exist: refused
        stats = client.stats
        assert stats.per_minute == 2
        assert stats.refused_last_hour == 1
        assert stats.average_ms is not None and stats.average_ms >= 0
    finally:
        await client.close()


async def test_light_sensor_entity(hass: HomeAssistant, fake_controller: FakeController) -> None:
    entry = await _setup(hass, fake_controller)
    sensor = hass.states.get("sensor.novastar_vx1000_ambient_light")
    assert sensor.state == "16"
    assert sensor.attributes["unit_of_measurement"] == "lx"
    assert sensor.attributes["device_class"] == "illuminance"
    assert sensor.attributes["valid"] is True

    # The quick refresh follows the light, and a sensor with no reading shows as unknown.
    fake_controller.lux = bytes([0x34, 0x92])
    await entry.runtime_data.async_fast_refresh()
    assert hass.states.get("sensor.novastar_vx1000_ambient_light").state == str(0x1234 * 2)
    fake_controller.lux = b"\x00\x00"
    await entry.runtime_data.async_fast_refresh()
    sensor = hass.states.get("sensor.novastar_vx1000_ambient_light")
    assert sensor.state == "unknown"
    assert sensor.attributes["valid"] is False
    assert fake_controller.writes == []  # reading the sensor never writes


async def test_request_statistics_entities(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    await _setup(hass, fake_controller)
    registry = er.async_get(hass)
    for key in ("requests_per_minute", "response_time", "refused_requests"):
        entity = next(e for e in registry.entities.values() if e.unique_id.endswith(f"_{key}"))
        assert entity.entity_category is er.EntityCategory.DIAGNOSTIC
    assert float(hass.states.get("sensor.novastar_vx1000_requests_per_minute").state) > 0


async def test_pause_stops_every_request(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    entry = await _setup(hass, fake_controller)
    coord = entry.runtime_data
    switch = "switch.novastar_vx1000_pause_monitoring"
    assert hass.states.get(switch).state == "off"  # there even without control

    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert coord.paused
    sent = coord.client.stats.per_minute
    await coord.async_refresh()
    await coord.async_fast_refresh()
    await coord._async_read_geometry()  # a background layout check does not run either
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(switch).state == "on"
    assert coord.client.stats.per_minute == sent  # nothing was sent while paused

    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not coord.paused
    assert coord.client.stats.per_minute > sent  # and it reads again at once


async def test_pause_switch_survives_control_being_off(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    entry = await _setup(hass, fake_controller, **{CONF_ALLOW_CONTROL: True})
    hass.config_entries.async_update_entry(entry, options={CONF_ALLOW_CONTROL: False})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("switch.novastar_vx1000_pause_monitoring") is not None
    assert hass.states.get("switch.novastar_vx1000_freeze_image") is None


async def test_old_default_intervals_are_moved_to_the_new_ones(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    def make(options: dict) -> MockConfigEntry:
        return MockConfigEntry(
            domain=DOMAIN,
            title="NovaStar VX1000",
            unique_id=f"127.0.0.1:{fake_controller.port}",
            data={CONF_HOST: "127.0.0.1", CONF_PORT: fake_controller.port, CONF_LAYOUT: {"0": 3}},
            options=options,
            minor_version=1,
        )

    old = make({CONF_SCAN_INTERVAL: 30, CONF_CONTROL_INTERVAL: 5})
    old.add_to_hass(hass)
    await hass.config_entries.async_setup(old.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert old.minor_version == 2
    assert old.options[CONF_SCAN_INTERVAL] == 60
    assert old.options[CONF_CONTROL_INTERVAL] == 15
    assert old.runtime_data.update_interval.total_seconds() == 60
    await hass.config_entries.async_unload(old.entry_id)

    # A value someone chose is left alone.
    custom = make({CONF_SCAN_INTERVAL: 45, CONF_CONTROL_INTERVAL: 8})
    custom.add_to_hass(hass)
    await hass.config_entries.async_remove(old.entry_id)
    await hass.config_entries.async_setup(custom.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert custom.options[CONF_SCAN_INTERVAL] == 45
    assert custom.options[CONF_CONTROL_INTERVAL] == 8


async def test_scan_does_not_connect_to_controllers_already_added(hass: HomeAssistant) -> None:
    from custom_components.novastar_vx.protocol import FoundController

    found = [FoundController("10.0.0.5", "App", "0161"), FoundController("10.0.0.6", "App", "0161")]
    asked: list[str] = []

    async def read_model(item):
        asked.append(item.host)
        from custom_components.novastar_vx.discovery import DiscoveredController

        return DiscoveredController(item.host, 0x620C)

    with (
        patch(
            "custom_components.novastar_vx.discovery.discover_controllers",
            AsyncMock(return_value=found),
        ),
        patch(
            "custom_components.novastar_vx.discovery.network.async_get_ipv4_broadcast_addresses",
            AsyncMock(return_value=set()),
        ),
        patch("custom_components.novastar_vx.discovery._read_model", read_model),
    ):
        result = await async_scan(hass, skip={"10.0.0.5"})
    assert [item.host for item in result] == ["10.0.0.6"]
    assert asked == ["10.0.0.6"]  # nothing was asked of the controller already being monitored
