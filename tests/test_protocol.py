"""Protocol tests against the fake controller."""

import pytest

from custom_components.novastar_vx.protocol import (
    ADDR_CARD_BRIGHTNESS,
    ADDR_VIDEO_DISPLAY_MODE,
    ADDR_VIDEO_FTB_TIME,
    DST_BROADCAST,
    NovaClient,
    NovaError,
    build_read,
    build_write,
    checksum,
    decode_monitor,
    decode_redundancy,
    model_name,
)

from .fake_device import BACKUP_TABLE, MONITOR_OK, FakeController


def test_build_read_matches_known_frame() -> None:
    frame = build_read(1, 0, 0, 0, 0x2, 2)
    assert frame.hex(" ") == "55 aa 00 01 fe 00 00 00 00 00 00 00 02 00 00 00 02 00 58 56"
    assert int.from_bytes(frame[-2:], "little") == checksum(frame[2:-2])


def test_decode_monitor() -> None:
    card = decode_monitor(0, 0, MONITOR_OK)
    assert card.temperature == 29.0
    assert card.voltage == 4.0
    assert card.humidity is None
    assert card.module_flag == 0xFF
    assert not card.monitor_card_connected


def test_decode_monitor_invalid_and_negative() -> None:
    card = decode_monitor(0, 0, bytes([0x81, 10, 0, 0x00]) + bytes(78))
    assert card.temperature == -5.0
    assert card.voltage is None
    assert decode_monitor(0, 0, bytes(82)).temperature is None


def test_decode_redundancy() -> None:
    assert decode_redundancy(BACKUP_TABLE) == [(0, 2), (1, 3)]
    assert decode_redundancy(b"") == []
    assert decode_redundancy(bytes(64)) == []


def test_model_name() -> None:
    assert model_name(0x620C) == "VX1000"
    assert model_name(0x1234) == "Controller 0x1234"


async def test_discover_and_poll(fake_controller: FakeController) -> None:
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        assert await client.read_model_id() == 0x620C
        layout = await client.discover()
        assert layout == {0: 3, 1: 3}

        status = await client.poll(layout)
        assert status.redundancy == [(0, 2), (1, 3)]
        assert status.redundant_state == {0: 0x80, 1: 0x80}
        assert status.backup_port_responding == {0: False, 1: False}
        assert len(status.cards) == 6
        assert all(c.online and c.temperature == 29.0 for c in status.cards.values())

        # A card disappears.
        fake_controller.cards[1] = 2
        status = await client.poll(layout)
        assert not status.cards[(1, 2)].online
    finally:
        await client.close()


async def test_read_geometry(fake_controller: FakeController) -> None:
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        geo = await client.read_geometry({0: 3, 1: 3})
    finally:
        await client.close()
    assert geo is not None
    assert (geo.width, geo.height) == (200, 300)
    assert geo.cards[(1, 2)].x == 100
    assert geo.cards[(1, 2)].y == 200
    assert geo.cards[(1, 2)].width == 100


# Frames of the kind a real VX1000 accepted when the control registers were tested.
def test_build_write_frames() -> None:
    frame = build_write(0, 0, 0, 0, ADDR_VIDEO_DISPLAY_MODE, b"\x04")
    assert frame.hex(" ") == "55 aa 00 00 fe 00 00 00 00 00 01 00 04 00 00 13 01 00 04 70 56"
    frame = build_write(0, 0, 0, 0, ADDR_VIDEO_FTB_TIME, bytes([75, 0]))
    assert frame.hex(" ") == "55 aa 00 00 fe 00 00 00 00 00 01 00 33 00 00 13 02 00 4b 00 e7 56"
    # Brightness goes to every receiving card: broadcast destination, port ff, card ffff.
    frame = build_write(0, 1, 0xFF, 0xFFFF, ADDR_CARD_BRIGHTNESS, b"\x80", DST_BROADCAST)
    assert frame[:-2].hex(" ") == "55 aa 00 00 fe ff 01 ff ff ff 01 00 01 00 00 02 01 00 80"
    assert int.from_bytes(frame[-2:], "little") == checksum(frame[2:-2])


async def test_control_writes_and_readback(fake_controller: FakeController) -> None:
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        state = await client.read_control({0: 3, 1: 3})
        assert (state.display_mode, state.ftb_time, state.brightness) == (3, 50, 0xFF)
        assert fake_controller.writes == []  # reading never writes

        assert state.inputs == [0x61, 0x62, 0x69, 0x6A]
        assert [(layer.enabled, layer.source, layer.index) for layer in state.layers] == [
            (True, 0x61, 0),
            (True, 0x62, 1),
            (False, 0x69, 2),
        ]

        await client.set_display_mode("freeze")
        await client.set_ftb_time(1.5)
        await client.set_brightness(128)
        await client.set_layer_source(1, 0x6A, 3)

        state = await client.read_control({0: 3, 1: 3})
        assert (state.display_mode, state.ftb_time, state.brightness) == (4, 75, 128)
        assert fake_controller.writes == [
            (0, 0, 0, ADDR_VIDEO_DISPLAY_MODE, b"\x04", 0),
            (0, 0, 0, ADDR_VIDEO_FTB_TIME, bytes([75, 0]), 0),
            (1, 0xFF, 0xFFFF, ADDR_CARD_BRIGHTNESS, b"\x80", 0xFF),
            # Layer 2: bytes 2-4 of its record, with its priority (1) kept.
            (0, 0, 0, 0x1302_0000 + 16 + 48 + 2, b"\x03\x01\x6a", 0),
        ]
        assert [layer.source for layer in state.layers] == [0x61, 0x6A, 0x69]
        assert state.layers[1].index == 3
        with pytest.raises(ValueError):
            await client.set_ftb_time(5)
    finally:
        await client.close()


async def test_poll_reads_control_only_when_asked(fake_controller: FakeController) -> None:
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        assert (await client.poll({0: 3, 1: 3})).control is None
        assert (await client.poll({0: 3, 1: 3}, control=True)).control is not None
        assert fake_controller.writes == []
    finally:
        await client.close()


async def test_rejected_write_raises(fake_controller: FakeController) -> None:
    fake_controller.reject_writes = True
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        with pytest.raises(NovaError):
            await client.set_display_mode("black")
        with pytest.raises(ValueError):
            await client.set_brightness(256)
    finally:
        await client.close()


async def test_cards_behind_a_break_are_read_on_the_backup_output(
    fake_controller: FakeController,
) -> None:
    """Cards after a broken cable answer on the backup output and are still counted."""
    fake_controller.cards = {0: 5, 1: 5}
    fake_controller.reach[0] = 2  # output 1: cards 3-5 answer on output 3
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        status = await client.poll({0: 5, 1: 5})
        assert all(card.online for card in status.cards.values())
        assert [i for (p, i), c in status.cards.items() if p == 0 and c.via_backup] == [2, 3, 4]
        assert not any(c.via_backup for (p, _), c in status.cards.items() if p == 1)
        assert status.cards_on_backup == {0: 3}
        assert status.backup_port_responding == {0: True, 1: False}
        # A scan during the fault still finds every card, and lists only the main outputs.
        assert await client.discover() == {0: 5, 1: 5}
    finally:
        await client.close()


async def test_a_card_that_ignores_one_request_is_not_reported_offline(
    fake_controller: FakeController,
) -> None:
    fake_controller.ignore_once = {(0, 1), (1, 2)}
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        status = await client.poll({0: 3, 1: 3})
        assert all(card.online for card in status.cards.values())
        assert not any(card.via_backup for card in status.cards.values())
        assert fake_controller.ignore_once == set()  # both were asked twice
    finally:
        await client.close()


async def test_a_dead_card_is_still_reported_offline(fake_controller: FakeController) -> None:
    fake_controller.cards[0] = 2  # output 1, card 3 is gone for good
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        status = await client.poll({0: 3, 1: 3})
        assert [c.online for (p, _), c in status.cards.items() if p == 0] == [True, True, False]
        assert status.cards_on_backup == {}
    finally:
        await client.close()


async def test_backup_follows_the_cable_being_repaired(fake_controller: FakeController) -> None:
    """Cards seen on the backup are asked there first, and come back to the main output."""
    fake_controller.cards = {0: 5, 1: 5}
    fake_controller.reach[0] = 2
    client = NovaClient("127.0.0.1", fake_controller.port)
    try:
        for _ in range(2):  # the second poll starts with the backup output for those cards
            status = await client.poll({0: 5, 1: 5})
            assert status.cards_on_backup == {0: 3}
            assert all(card.online for card in status.cards.values())

        del fake_controller.reach[0]  # the cable is repaired
        status = await client.poll({0: 5, 1: 5})
        assert status.cards_on_backup == {}
        assert status.backup_port_responding == {0: False, 1: False}
        assert all(card.online and not card.via_backup for card in status.cards.values())
    finally:
        await client.close()


def _cards(*flags: int | None, online: bool = True):
    from custom_components.novastar_vx.protocol import CardStatus

    return [
        CardStatus(
            port=0, index=i, online=online, module_status=b"" if f is None else bytes([0, f])
        )
        for i, f in enumerate(flags)
    ]


def test_module_flag_baseline_is_what_most_cards_report() -> None:
    from custom_components.novastar_vx.protocol import module_flag_baseline

    assert module_flag_baseline(_cards(0xFF, 0xFF, 0xFF, 0x00)) == 0xFF
    # A VX1000 whose cards all report 0x00 has nothing unusual: 0x00 is the baseline.
    assert module_flag_baseline(_cards(0x00, 0x00, 0x00, 0x00)) == 0x00
    # No clear majority, too few cards, offline cards and missing flags give no baseline.
    assert module_flag_baseline(_cards(0x00, 0xFF, 0x01, 0x02)) is None
    assert module_flag_baseline(_cards(0xFF, 0xFF)) is None
    assert module_flag_baseline(_cards(0xFF, 0xFF, 0xFF, online=False)) is None
    assert module_flag_baseline(_cards(None, None, None)) is None
