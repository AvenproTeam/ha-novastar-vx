"""Screen map websocket tests."""

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.novastar_vx.const import CONF_LAYOUT, DOMAIN

from .fake_device import MONITOR_OK, FakeController


async def test_screen_map(
    hass: HomeAssistant, fake_controller: FakeController, hass_ws_client
) -> None:
    fake_controller.monitor[(0, 0)] = MONITOR_OK[:26] + b"\x00" + MONITOR_OK[27:]
    fake_controller.cards[1] = 2
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="NovaStar VX1000",
        data={
            CONF_HOST: "127.0.0.1",
            CONF_PORT: fake_controller.port,
            CONF_LAYOUT: {"0": 3, "1": 3},
        },
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/screens"})
    msg = await client.receive_json()
    assert msg["result"] == [{"entry_id": entry.entry_id, "title": "NovaStar VX1000"}]

    await client.send_json({"id": 2, "type": f"{DOMAIN}/subscribe_map"})
    assert (await client.receive_json())["success"]
    event = (await client.receive_json())["event"]
    assert event["geometry"] is True
    assert (event["width"], event["height"]) == (200, 300)
    cards = {c["id"]: c for c in event["cards"]}
    assert cards["P1-001"]["level"] == "warning"
    assert cards["P1-001"]["warnings"] == ["module_flag"]
    assert cards["P1-002"]["level"] == "ok"
    assert cards["P2-003"]["level"] == "error"
    assert cards["P2-003"]["problems"] == ["offline"]
    assert cards["P2-002"]["rect"] == [100, 100, 100, 100]
    assert event["outputs"][0]["backup_output"] == 3

    # Updates are pushed after each poll.
    fake_controller.cards[1] = 3
    await entry.runtime_data.async_refresh()
    event = (await client.receive_json())["event"]
    assert {c["id"]: c for c in event["cards"]}["P2-003"]["level"] == "ok"

    await client.send_json({"id": 3, "type": f"{DOMAIN}/subscribe_map", "entry_id": "nope"})
    assert (await client.receive_json())["error"]["code"] == "not_found"


async def test_screen_map_is_read_on_a_host_that_just_started(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """time.monotonic() is small right after a boot; the layout must still be read."""
    from unittest.mock import patch

    from .test_init import _setup

    with patch("custom_components.novastar_vx.coordinator.time.monotonic", return_value=30.0):
        entry = await _setup(hass, fake_controller)
    assert entry.runtime_data.geometry is not None


async def test_map_shows_which_cards_run_on_the_backup_output(
    hass: HomeAssistant, fake_controller: FakeController, hass_ws_client
) -> None:
    from homeassistant.helpers import issue_registry as ir  # noqa: F401

    from .test_init import _setup

    fake_controller.cards = {0: 5, 1: 3}
    fake_controller.reach[0] = 2  # cards 3-5 of output 1 answer only on the backup output
    entry = await _setup(hass, fake_controller)
    # The saved layout must include them for the map to show them.
    hass.config_entries.async_update_entry(entry, data={**entry.data, "layout": {"0": 5, "1": 3}})
    await hass.async_block_till_done(wait_background_tasks=True)

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/subscribe_map"})
    assert (await client.receive_json())["success"]
    event = (await client.receive_json())["event"]

    assert event["outputs"][0]["backup_runs"] == [[3, 5]]
    assert event["outputs"][1]["backup_runs"] == []
    via = {c["id"] for c in event["cards"] if c["via_backup"]}
    assert via == {"P1-003", "P1-004", "P1-005"}
    assert all(c["level"] == "ok" for c in event["cards"])  # on backup is not a fault

    sensor = hass.states.get("binary_sensor.novastar_vx1000_output_1_running_on_backup")
    assert sensor.state == "on"
    assert sensor.attributes["break_after_card"] == "P1-002"
    assert sensor.attributes["break_before_card"] == "P1-003"
    assert sensor.attributes["backup_entry_card"] == "P1-005"
    assert sensor.attributes["backup_runs"] == [{"first": "P1-003", "last": "P1-005"}]
    other = hass.states.get("binary_sensor.novastar_vx1000_output_2_running_on_backup")
    assert other.attributes["break_after_card"] is None
    assert other.attributes["backup_runs"] == []


def test_backup_runs_group_consecutive_cards() -> None:
    from custom_components.novastar_vx.entity import backup_runs
    from custom_components.novastar_vx.protocol import CardStatus, ControllerStatus

    def card(i: int, via: bool) -> CardStatus:
        return CardStatus(port=0, index=i, online=True, via_backup=via)

    data = ControllerStatus(
        model_id=0x620C,
        cards={(0, i): card(i, i in (1, 2, 5)) for i in range(7)},
    )
    assert backup_runs(data, 0) == [(1, 2), (5, 5)]
    assert backup_runs(data, 1) == []
    assert backup_runs(None, 0) == []
