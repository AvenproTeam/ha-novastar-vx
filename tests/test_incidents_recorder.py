"""Filling the incident history in from the recorder (its own module: it needs a database)."""

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.novastar_vx.const import CONF_BIT_ERRORS
from custom_components.novastar_vx.incidents import IncidentLog

from .fake_device import FakeController
from .test_init import _setup


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_db_url, enable_custom_integrations):
    """The database must be prepared before Home Assistant starts."""
    yield


async def test_history_from_before_the_log_is_read_from_the_recorder(
    recorder_mock, hass: HomeAssistant, fake_controller: FakeController
) -> None:
    entry = await _setup(hass, fake_controller, **{CONF_BIT_ERRORS: True})
    coord = entry.runtime_data
    fake_controller.cards[1] = 1  # cards 2 and 3 of output 2 stop answering
    await coord.async_refresh()
    await hass.async_block_till_done()
    fake_controller.cards[1] = 3
    await coord.async_refresh()
    fake_controller.bit_errors = {(0, 1): 7}
    await coord.async_read_bit_errors()
    await hass.async_block_till_done()
    await async_wait_recording_done(hass)

    # A log that starts now, as after installing this version: it reads what came before.
    log = IncidentLog(hass, entry.entry_id)
    log.recording_since += 5
    await log.async_import_history(coord)
    found = sorted((i.card, i.kind, i.errors, i.end is not None) for i in log.incidents)
    assert found == [
        ("P1-002", "bit_errors", 7, True),
        ("P2-002", "offline", 0, True),
        ("P2-003", "offline", 0, True),
    ]
    assert log.imported
    assert log.recording_since < log.incidents[0].start + 60

    # Only once.
    log.incidents.clear()
    await log.async_import_history(coord)
    assert log.incidents == []
