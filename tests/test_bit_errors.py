"""Bit error detection tests, against the fake controller on localhost."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.novastar_vx.const import CONF_BIT_ERRORS
from custom_components.novastar_vx.protocol import (
    ADDR_SCANNER_BIT_ERRORS_CLEAR,
    CARD_ALL,
    decode_bit_errors,
)
from custom_components.novastar_vx.websocket import build_map

from .fake_device import FakeController
from .test_init import _setup

TOTAL = "sensor.novastar_vx1000_bit_errors"
OUTPUT_1 = "sensor.novastar_vx1000_output_1_bit_errors"
CARD_2 = "sensor.novastar_vx1000_output_1_card_2_bit_errors"
CARD_3_OUT_2 = "sensor.novastar_vx1000_output_2_card_3_bit_errors"
BUTTON = "button.novastar_vx1000_clear_bit_errors"


def _clears(device: FakeController) -> list[tuple[int, int]]:
    """(output, card) of every bit error clear the fake controller received."""
    return [
        (port, card)
        for _dev, port, card, addr, data, _dst in device.writes
        if addr == ADDR_SCANNER_BIT_ERRORS_CLEAR and data == b"\x05"
    ]


def test_decode_bit_errors() -> None:
    # Replies captured from a VX1000 with A8S cards, and what NovaLCT showed for them.
    assert decode_bit_errors(bytes.fromhex("05ffff")) == 65535
    assert decode_bit_errors(bytes.fromhex("050200")) == 2
    assert decode_bit_errors(bytes.fromhex("052703")) == 807
    assert decode_bit_errors(bytes.fromhex("ff0000")) == 0
    assert decode_bit_errors(b"") is None
    assert decode_bit_errors(None) is None


async def test_off_by_default(hass: HomeAssistant, fake_controller: FakeController) -> None:
    entry = await _setup(hass, fake_controller)
    await entry.runtime_data.async_read_bit_errors()
    assert hass.states.get(TOTAL) is None
    assert hass.states.get(BUTTON) is None
    assert fake_controller.writes == []


async def test_reads_and_clears_every_card(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    fake_controller.bit_errors = {(0, 0): 0xFFFF, (1, 2): 0xFFFF}  # full for years
    entry = await _setup(hass, fake_controller, **{CONF_BIT_ERRORS: True})
    coord = entry.runtime_data

    # At start every counter is cleared at once, and nothing is shown yet.
    assert _clears(fake_controller) == [(0xFF, CARD_ALL)]
    assert fake_controller.bit_errors == {}
    assert hass.states.get(TOTAL).state == "unknown"
    assert hass.states.get(CARD_2).state == "unknown"

    fake_controller.bit_errors = {(0, 1): 7, (1, 2): 0xFFFF}
    await coord.async_read_bit_errors()
    await hass.async_block_till_done()
    assert hass.states.get(CARD_2).state == "7"
    assert hass.states.get(CARD_3_OUT_2).state == "65535"
    assert hass.states.get(CARD_3_OUT_2).attributes["full"] is True
    assert hass.states.get(OUTPUT_1).state == "7"
    total = hass.states.get(TOTAL)
    assert total.state == str(7 + 0xFFFF)
    assert total.attributes["cards"] == {"P1-002": 7, "P2-003": 65535}
    assert total.attributes["since"] is not None and total.attributes["read_at"] is not None
    # Each card is cleared right after it is read, on the output it answered on.
    assert sorted(_clears(fake_controller)[1:]) == [(p, c) for p in (0, 1) for c in range(3)]
    assert fake_controller.bit_errors == {}

    cards = {c["id"]: c for c in build_map(coord)["cards"]}
    assert cards["P1-002"]["warnings"] == ["bit_errors"]
    assert cards["P1-002"]["level"] == "warning"
    assert cards["P1-002"]["bit_errors"] == 7
    assert cards["P1-001"]["level"] == "ok"

    # The next reading only has what came in since.
    await coord.async_read_bit_errors()
    await hass.async_block_till_done()
    assert hass.states.get(TOTAL).state == "0"
    assert hass.states.get(TOTAL).attributes["cards"] == {}


async def test_card_behind_a_break_is_read_on_the_backup(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    fake_controller.reach = {0: 2}  # P1-003 answers only on backup output 3 (index 2)
    entry = await _setup(hass, fake_controller, **{CONF_BIT_ERRORS: True})
    coord = entry.runtime_data
    fake_controller.bit_errors = {(0, 2): 3}
    fake_controller.writes.clear()
    await coord.async_read_bit_errors()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.novastar_vx1000_output_1_card_3_bit_errors").state == "3"
    assert (2, 2) in _clears(fake_controller)


async def test_offline_cards_are_skipped(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    fake_controller.cards[1] = 2  # P2-003 doesn't answer
    entry = await _setup(hass, fake_controller, **{CONF_BIT_ERRORS: True})
    fake_controller.writes.clear()
    await entry.runtime_data.async_read_bit_errors()
    await hass.async_block_till_done()
    assert hass.states.get(CARD_3_OUT_2).state == "unknown"
    assert (1, 2) not in _clears(fake_controller)


async def test_clear_button(hass: HomeAssistant, fake_controller: FakeController) -> None:
    entry = await _setup(hass, fake_controller, **{CONF_BIT_ERRORS: True})
    coord = entry.runtime_data
    fake_controller.bit_errors = {(0, 1): 4}
    await coord.async_read_bit_errors()
    fake_controller.bit_errors = {(0, 0): 9}
    fake_controller.writes.clear()

    await hass.services.async_call("button", "press", {"entity_id": BUTTON}, blocking=True)
    assert _clears(fake_controller) == [(0xFF, CARD_ALL)]
    assert fake_controller.bit_errors == {}
    assert hass.states.get(CARD_2).state == "0"

    coord.paused = True
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("button", "press", {"entity_id": BUTTON}, blocking=True)


async def test_nothing_is_sent_while_paused(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    entry = await _setup(hass, fake_controller, **{CONF_BIT_ERRORS: True})
    coord = entry.runtime_data
    coord.paused = True
    sent = coord.client.stats.per_minute
    await coord.async_read_bit_errors()
    assert coord.client.stats.per_minute == sent


async def test_turning_it_off_removes_the_entities(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    entry = await _setup(hass, fake_controller, **{CONF_BIT_ERRORS: True})
    registry = er.async_get(hass)
    assert registry.async_get(BUTTON) is not None
    hass.config_entries.async_update_entry(entry, options={CONF_BIT_ERRORS: False})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert registry.async_get(BUTTON) is None
    assert registry.async_get(TOTAL) is None
    assert registry.async_get(CARD_2) is None
    assert hass.states.get("sensor.novastar_vx1000_cards_online").state == "6"
