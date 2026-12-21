"""Incident history tests: what the map's history view shows."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant

from custom_components.novastar_vx.const import CONF_BIT_ERRORS, DOMAIN
from custom_components.novastar_vx.incidents import MAX_INCIDENTS, Incident, IncidentLog
from custom_components.novastar_vx.protocol import NovaError

from .fake_device import FakeController
from .test_init import _setup


async def _incidents(client, msg_id: int, **extra) -> dict:
    await client.send_json({"id": msg_id, "type": f"{DOMAIN}/incidents", **extra})
    msg = await client.receive_json()
    assert msg["success"], msg
    return msg["result"]


async def test_a_cabinet_that_comes_back_stays_in_the_history(
    hass: HomeAssistant, fake_controller: FakeController, hass_ws_client, freezer
) -> None:
    entry = await _setup(hass, fake_controller)
    coord = entry.runtime_data
    assert coord.incidents.incidents == []

    fake_controller.cards[1] = 1  # cards 2 and 3 of output 2 lose power
    freezer.tick(timedelta(seconds=60))
    await coord.async_refresh()
    fake_controller.cards[1] = 3  # back a poll later
    freezer.tick(timedelta(seconds=90))
    await coord.async_refresh()

    # A client opened after the clock jumps (a jump drops an open websocket in tests).
    client = await hass_ws_client(hass)
    result = await _incidents(client, 1)
    offline = [i for i in result["incidents"] if i["kind"] == "offline"]
    assert sorted(i["card"] for i in offline) == ["P2-002", "P2-003"]
    assert all(i["end"] - i["start"] == 90 for i in offline)
    assert result["since"] == result["now"] - 24 * 3600

    # A window that ends before them doesn't list them.
    log, end = coord.incidents, offline[0]["end"]
    assert log.between(end + 3600, end + 7200) == []
    assert len(log.between(end - 10, end + 7200)) == 2


async def test_an_unreachable_controller_is_not_every_cabinet_offline(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    entry = await _setup(hass, fake_controller)
    coord = entry.runtime_data
    with patch.object(coord.client, "poll", AsyncMock(side_effect=NovaError("timeout"))):
        await coord.async_refresh()
    assert not coord.last_update_success
    assert coord.incidents.incidents == []


async def test_bit_errors_are_kept_after_the_next_clean_reading(
    hass: HomeAssistant, fake_controller: FakeController, freezer
) -> None:
    entry = await _setup(hass, fake_controller, **{CONF_BIT_ERRORS: True})
    coord = entry.runtime_data
    log = coord.incidents

    async def reading(errors: dict) -> None:
        fake_controller.bit_errors = dict(errors)
        freezer.tick(timedelta(minutes=5))
        await coord.async_read_bit_errors()

    await reading({(0, 1): 7})
    await reading({(0, 1): 3})  # still erring: the same incident goes on
    await reading({})  # clean: it ends at the last bad reading
    await reading({(0, 1): 1})  # a new one

    bit = [i for i in log.incidents if i.kind == "bit_errors"]
    assert [(i.card, i.errors) for i in bit] == [("P1-002", 10), ("P1-002", 1)]
    first, second = bit
    assert first.end == first.last and first.end - first.start == 600
    assert second.end is None


async def test_history_survives_a_restart(
    hass: HomeAssistant, fake_controller: FakeController, hass_ws_client
) -> None:
    entry = await _setup(hass, fake_controller)
    fake_controller.cards[0] = 2
    await entry.runtime_data.async_refresh()
    assert [i.end for i in entry.runtime_data.incidents.incidents] == [None]

    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    incidents = entry.runtime_data.incidents.incidents
    # The one open at the restart ends where last seen; still offline, so a new one starts.
    assert [(i.card, i.end is None) for i in incidents] == [("P1-003", False), ("P1-003", True)]

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/clear_incidents"})
    assert (await client.receive_json())["success"]
    assert entry.runtime_data.incidents.incidents == []


async def test_removing_the_controller_deletes_its_history(
    hass: HomeAssistant, fake_controller: FakeController, hass_storage
) -> None:
    entry = await _setup(hass, fake_controller)
    fake_controller.cards[0] = 2
    await entry.runtime_data.async_refresh()
    await hass.config_entries.async_unload(entry.entry_id)
    key = f"{DOMAIN}.incidents.{entry.entry_id}"
    assert hass_storage[key]["data"]["incidents"][0]["card"] == "P1-003"
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage


def test_the_oldest_ended_incidents_go_first(hass: HomeAssistant) -> None:
    log = IncidentLog(hass, "x")
    log.incidents = [Incident(1, "P1-001", "offline", 0, 0, None)] + [
        Incident(n, "P1-002", "offline", n, n, n) for n in range(2, MAX_INCIDENTS + 12)
    ]
    log._prune(MAX_INCIDENTS + 20)
    assert len(log.incidents) == MAX_INCIDENTS
    assert log.incidents[0].id == 1  # open: kept
    assert log.incidents[1].id == 13
