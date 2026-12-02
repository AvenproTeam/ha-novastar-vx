"""Setup and entity tests."""

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.novastar_vx.const import CONF_CARD_ENTITIES, CONF_LAYOUT, DOMAIN
from custom_components.novastar_vx.diagnostics import async_get_config_entry_diagnostics

from .fake_device import MONITOR_OK, FakeController


async def _setup(hass: HomeAssistant, device: FakeController, **options) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="NovaStar VX1000",
        unique_id=f"127.0.0.1:{device.port}",
        data={CONF_HOST: "127.0.0.1", CONF_PORT: device.port, CONF_LAYOUT: {"0": 3, "1": 3}},
        options=options,
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def test_setup_and_states(hass: HomeAssistant, fake_controller: FakeController) -> None:
    entry = await _setup(hass, fake_controller)
    assert entry.state is ConfigEntryState.LOADED

    assert hass.states.get("binary_sensor.novastar_vx1000_connection").state == "on"
    assert hass.states.get("binary_sensor.novastar_vx1000_screen_problem").state == "off"
    assert hass.states.get("sensor.novastar_vx1000_cards_online").state == "6"
    assert hass.states.get("sensor.novastar_vx1000_highest_card_temperature").state == "29.0"
    assert hass.states.get("sensor.novastar_vx1000_lowest_card_voltage").state == "4.0"
    assert hass.states.get("sensor.novastar_vx1000_output_1_card_3_temperature").state == "29.0"
    assert (
        hass.states.get("binary_sensor.novastar_vx1000_output_2_running_on_backup").state == "off"
    )
    assert hass.states.get("binary_sensor.novastar_vx1000_output_1_card_2_problem").state == "off"

    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    controller = next(d for d in devices if (DOMAIN, entry.entry_id) in d.identifiers)
    assert controller.model == "VX1000"
    outputs = [d for d in devices if d.via_device_id == controller.id]
    assert sorted(d.name for d in outputs) == [
        "NovaStar VX1000 output 1",
        "NovaStar VX1000 output 2",
    ]

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_problems_detected(hass: HomeAssistant, fake_controller: FakeController) -> None:
    entry = await _setup(hass, fake_controller)
    coord = entry.runtime_data

    fake_controller.cards[1] = 2  # card P2-003 stops answering
    fake_controller.monitor[(0, 1)] = bytes([0x80, 160]) + MONITOR_OK[2:]  # 80 °C
    fake_controller.monitor[(0, 0)] = MONITOR_OK[:26] + b"\x00" + MONITOR_OK[27:]
    fake_controller.reach[0] = 1  # a cable breaks on output 1: cards 2 and 3 answer on output 3
    await coord.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)

    problem = hass.states.get("binary_sensor.novastar_vx1000_screen_problem")
    assert problem.state == "on"
    assert problem.attributes["cards"] == {
        "P1-002": ["over_temperature"],
        "P2-003": ["offline"],
    }
    assert problem.attributes["outputs_on_backup"] == [1]
    on_backup = hass.states.get("binary_sensor.novastar_vx1000_output_1_running_on_backup")
    assert on_backup.state == "on"
    assert on_backup.attributes["cards_on_backup"] == ["P1-002", "P1-003"]
    assert (
        hass.states.get("binary_sensor.novastar_vx1000_output_2_running_on_backup").state == "off"
    )
    assert hass.states.get("sensor.novastar_vx1000_output_2_cards_online").state == "2"
    assert hass.states.get("sensor.novastar_vx1000_output_2_card_3_temperature").state == "unknown"
    assert hass.states.get("sensor.novastar_vx1000_cards_with_module_flag").state == "1"

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"][CONF_HOST] == "**REDACTED**"
    assert diag["offline_cards"] == ["P2-003"]


async def test_redundant_state_error(hass: HomeAssistant, fake_controller: FakeController) -> None:
    fake_controller.redundant_state = bytes.fromhex("81 80 00 00 00 ff 00 af")
    await _setup(hass, fake_controller)
    assert hass.states.get("binary_sensor.novastar_vx1000_output_1_running_on_backup").state == "on"
    assert (
        hass.states.get("binary_sensor.novastar_vx1000_output_2_running_on_backup").state == "off"
    )


async def test_without_card_entities(hass: HomeAssistant, fake_controller: FakeController) -> None:
    await _setup(hass, fake_controller, **{CONF_CARD_ENTITIES: False})
    assert hass.states.get("sensor.novastar_vx1000_output_1_cards_online").state == "3"
    assert hass.states.get("sensor.novastar_vx1000_output_1_card_1_temperature") is None


async def test_not_ready(hass: HomeAssistant, socket_enabled) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "127.0.0.1", CONF_PORT: 1, CONF_LAYOUT: {"0": 1}},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_module_flag_is_judged_against_the_other_cards(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """When every card reports the same flag (whatever it is), none is highlighted."""
    for port in (0, 1):
        for card in range(3):
            fake_controller.monitor[(port, card)] = MONITOR_OK[:26] + b"\x00" + MONITOR_OK[27:]
    entry = await _setup(hass, fake_controller)
    flagged = hass.states.get("sensor.novastar_vx1000_cards_with_module_flag")
    assert flagged.state == "0"
    assert flagged.attributes["usual_flag"] == "0x00"

    # One cabinet that differs from the rest is the one worth a look.
    fake_controller.monitor[(1, 2)] = MONITOR_OK
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)
    flagged = hass.states.get("sensor.novastar_vx1000_cards_with_module_flag")
    assert flagged.state == "1"
    assert flagged.attributes["cards"] == {"P2-003": "0xFF"}


async def test_cards_beyond_the_saved_layout_are_reported(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """A layout saved during a cable break misses the cards behind it: say so."""
    from homeassistant.helpers import issue_registry as ir

    fake_controller.cards = {0: 5, 1: 3}  # the saved layout (3 and 3) misses output 1's last two
    fake_controller.reach[0] = 3  # ...which answer only on the backup output
    entry = await _setup(hass, fake_controller)

    issue_id = f"layout_short_{entry.entry_id}"
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_placeholders == {"name": "NovaStar VX1000", "outputs": "1 (+2)"}
    problem = hass.states.get("binary_sensor.novastar_vx1000_screen_problem")
    assert problem.attributes["outputs_with_more_cards"] == {"1": 2}

    # Scanning again picks them up and the issue goes away.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "scan_interval": 30,
            "control_interval": 5,
            "request_gap": 0,
            "temperature_limit": 70,
            "card_entities": True,
            "allow_control": False,
            "rescan": True,
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.data["layout"] == {"0": 5, "1": 3}
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    problem = hass.states.get("binary_sensor.novastar_vx1000_screen_problem")
    assert problem.attributes["outputs_with_more_cards"] == {}
    assert problem.attributes["outputs_on_backup"] == [1]  # and it now sees the backup


async def test_no_issue_when_the_layout_is_complete(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    from homeassistant.helpers import issue_registry as ir

    entry = await _setup(hass, fake_controller)
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"layout_short_{entry.entry_id}") is None


async def test_layout_extends_itself_after_two_checks(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """Cards that answer at two checks in a row join the expected layout, without a rescan."""
    from homeassistant.helpers import issue_registry as ir

    fake_controller.cards = {0: 5, 1: 3}
    fake_controller.reach[0] = 3  # output 1's last two cards answer only on the backup output
    entry = await _setup(hass, fake_controller)
    issue_id = f"layout_short_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None
    assert entry.data["layout"] == {"0": 3, "1": 3}  # the first check only reports

    await entry.runtime_data._async_read_geometry()  # the second check, ten minutes later
    await hass.async_block_till_done(wait_background_tasks=True)

    assert entry.data["layout"] == {"0": 5, "1": 3}
    assert entry.state is ConfigEntryState.LOADED
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    problem = hass.states.get("binary_sensor.novastar_vx1000_screen_problem")
    assert problem.attributes["outputs_on_backup"] == [1]
    assert hass.states.get("sensor.novastar_vx1000_cards_online").state == "8"


async def test_layout_is_not_extended_for_cards_seen_once(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    """Cards that answer at one check but not the next (cabling in progress) are not added."""
    fake_controller.cards = {0: 5, 1: 3}
    fake_controller.reach[0] = 3
    entry = await _setup(hass, fake_controller)
    fake_controller.cards = {0: 3, 1: 3}  # they stop answering again

    await entry.runtime_data._async_read_geometry()
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.data["layout"] == {"0": 3, "1": 3}
    assert entry.runtime_data.cards_beyond_layout == {}
