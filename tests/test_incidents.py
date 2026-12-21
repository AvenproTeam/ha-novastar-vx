"""Incident history tests: what the map's history view shows."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant, State

from custom_components.novastar_vx.const import CONF_BIT_ERRORS, DOMAIN
from custom_components.novastar_vx.incidents import MAX_INCIDENTS, Incident, IncidentLog
from custom_components.novastar_vx.protocol import NovaError

from .fake_device import FakeController
from .test_init import _setup


async def _incidents(client, msg_id: int, **extra) -> dict:
    await client.send_json({"id": msg_id, "type": f"{DOMAIN}/incidents", **extra})
    msg = await client.receive_json()
    assert msg["success"], msg
    result = msg["result"]
    result["incidents"] = [dict(zip(result["fields"], row, strict=True)) for row in result["rows"]]
    return result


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
    stored = hass_storage[key]["data"]
    assert dict(zip(stored["fields"], stored["rows"][0], strict=True))["card"] == "P1-003"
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


async def test_the_file_is_written_only_when_something_changes(
    hass: HomeAssistant, fake_controller: FakeController
) -> None:
    entry = await _setup(hass, fake_controller)
    coord = entry.runtime_data
    with patch.object(coord.incidents._store, "async_delay_save") as save:
        await coord.async_refresh()  # nothing new
        assert save.call_count == 0
        fake_controller.cards[0] = 2
        await coord.async_refresh()
        assert save.call_count == 1
        await coord.async_refresh()  # still offline: only "last seen" moves
        assert save.call_count == 1


async def test_the_1_8_0_file_format_is_read(
    hass: HomeAssistant, fake_controller: FakeController, hass_storage
) -> None:
    from homeassistant.const import CONF_HOST, CONF_PORT
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.novastar_vx.const import CONF_LAYOUT

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="NovaStar VX1000",
        data={CONF_HOST: "127.0.0.1", CONF_PORT: fake_controller.port, CONF_LAYOUT: {"0": 3}},
    )
    entry.add_to_hass(hass)
    old = {"id": 4, "card": "P1-002", "kind": "offline", "start": 10.4, "last": 70.6, "end": None}
    hass_storage[f"{DOMAIN}.incidents.{entry.entry_id}"] = {
        "version": 1,
        "key": f"{DOMAIN}.incidents.{entry.entry_id}",
        "data": {"recording_since": 5.0, "incidents": [{**old, "errors": 0}]},
    }
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    log = entry.runtime_data.incidents
    assert log.incidents == [Incident(4, "P1-002", "offline", 10, 71, 71, 0)]


def test_an_incident_going_on_when_the_log_began_is_joined(hass: HomeAssistant) -> None:
    log = IncidentLog(hass, "x")
    log.recording_since = 1000
    log.incidents = [Incident(1, "P1-035", "backup", 1010, 2000, None)]
    log._next_id = 2
    log._merge_imported(
        [
            Incident(0, "P1-035", "backup", 400, 1000, 1000),
            Incident(0, "P1-001", "offline", 5, 9, 9),
        ]
    )
    assert [(i.id, i.card, i.start, i.end) for i in log.incidents] == [
        (2, "P1-001", 5, 9),
        (1, "P1-035", 400, None),
    ]


def _state(entity_id: str, state: str, at: int, **attributes) -> State:
    from homeassistant.util import dt as dt_util

    when = dt_util.utc_from_timestamp(at)
    return State(entity_id, state, attributes, last_changed=when, last_updated=when)


def test_recorded_problems_become_incidents_by_kind() -> None:
    from custom_components.novastar_vx.incidents import _problem_cards, _set_incidents

    rows = [
        _state("b.screen", "off", 0, cards={}),
        _state("b.screen", "on", 100, cards={"P1-001": ["offline"], "P1-002": ["offline"]}),
        _state("b.screen", "on", 130, cards={"P1-001": ["offline"]}),
        _state("b.screen", "unavailable", 160),  # restart: unknown from here
        _state("b.screen", "on", 400, cards={"P1-001": ["over_temperature"]}),
        _state("b.screen", "off", 450, cards={"P1-001": ["offline"]}),  # off lists nothing
    ]
    found = sorted(
        (i.card, i.kind, i.start, i.end) for i in _set_incidents(rows, 1000, _problem_cards)
    )
    assert found == [
        ("P1-001", "offline", 100, 160),
        ("P1-001", "over_temperature", 400, 450),
        ("P1-002", "offline", 100, 130),
    ]


def test_recorded_backup_runs_become_incidents_per_card() -> None:
    from custom_components.novastar_vx.incidents import _backup_cards, _set_incidents

    rows = [
        _state("b.o1", "on", 0, cards_on_backup=["P1-035", "P1-036"]),
        _state("b.o1", "on", 50, cards_on_backup=["P1-036"]),
        _state("b.o1", "off", 90, cards_on_backup=[]),
        _state("b.o1", "on", 200, cards_on_backup=["P1-030"]),
    ]
    found = sorted((i.card, i.start, i.end) for i in _set_incidents(rows, 500, _backup_cards))
    assert found == [("P1-030", 200, 500), ("P1-035", 0, 50), ("P1-036", 0, 90)]


def test_recorded_bit_error_readings_are_joined_per_card() -> None:
    from homeassistant.util import dt as dt_util

    from custom_components.novastar_vx.incidents import _bit_error_incidents

    def reading(at: int, cards: dict) -> State:
        iso = lambda t: dt_util.utc_from_timestamp(t).isoformat()  # noqa: E731
        state = str(sum(cards.values()))
        return _state("s.bits", state, at, since=iso(at - 300), read_at=iso(at), cards=cards)

    rows = [
        reading(300, {"P2-016": 30}),
        reading(300, {"P2-016": 30}),  # the same reading written again
        reading(600, {"P2-016": 7, "P1-001": 1}),
        reading(900, {}),
        reading(1200, {"P2-016": 2}),
    ]
    found = sorted((i.card, i.start, i.end, i.errors) for i in _bit_error_incidents(rows, 5000))
    assert found == [("P1-001", 300, 600, 1), ("P2-016", 0, 600, 37), ("P2-016", 900, 1200, 2)]
