"""Tests for tools/vcan_proxy.py, the proxy that makes a remote controller visible to NovaLCT."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import socket
import struct
import sys
from pathlib import Path

import pytest

from custom_components.novastar_vx.protocol import (
    ADDR_CARD_BRIGHTNESS,
    NovaClient,
    NovaError,
    build_read,
    build_write,
)

from .fake_device import FakeController

_spec = importlib.util.spec_from_file_location(
    "vcan_proxy", Path(__file__).parent.parent / "tools" / "vcan_proxy.py"
)
vcan_proxy = importlib.util.module_from_spec(_spec)
sys.modules["vcan_proxy"] = vcan_proxy  # dataclasses looks the module up by name
_spec.loader.exec_module(vcan_proxy)


async def _start(fake: FakeController, tmp_path: Path, **options):
    proxy = vcan_proxy.Proxy(
        "127.0.0.1",
        port=fake.port,
        listen_port=0,
        discovery_port=options.pop("discovery_port", None),
        log_path=str(tmp_path / "proxy.log"),
        quiet=True,
        stats_interval=0,
        reply=b"rpProMI:App,0161",
        **options,
    )
    await proxy.start()
    return proxy


def _events(tmp_path: Path) -> list[dict]:
    return [json.loads(line) for line in (tmp_path / "proxy.jsonl").read_text().splitlines()]


def test_frame_stream_splits_frames_and_measures_answers(tmp_path: Path) -> None:
    log = vcan_proxy.Log(str(tmp_path / "s.log"), show_reads=True, quiet=True)
    total = vcan_proxy.Stats()
    conn = vcan_proxy.Connection("c1", "10.0.0.2:50000")
    requests = vcan_proxy.FrameStream(conn, log, total, upstream=True)
    replies = vcan_proxy.FrameStream(conn, log, total, upstream=False)

    request = build_read(7, 1, 0, 3, 0x0A00_0000, 82)
    # A request arriving in two pieces, then glued to the next one.
    assert requests.feed(request[:10]) == []
    assert requests.feed(request[10:] + build_read(8, 0, 0, 0, 2, 2)) == [
        request,
        build_read(8, 0, 0, 0, 2, 2),
    ]
    assert total.requests == 2 and set(conn.pending) == {7, 8}

    body = bytes([0, 7, 0, 0xFE, 1, 0]) + struct.pack("<H", 3) + bytes([0, 0])
    body += struct.pack("<IH", 0x0A00_0000, 2) + b"\x80\x3a"
    reply = b"\xaa\x55" + body + struct.pack("<H", vcan_proxy.checksum(body))
    assert replies.feed(reply) == [reply]
    assert total.answered == 1 and total.refused == 0 and set(conn.pending) == {8}
    log.close()


async def test_proxy_forwards_and_counts(fake_controller: FakeController, tmp_path: Path) -> None:
    proxy = await _start(fake_controller, tmp_path)
    client = NovaClient("127.0.0.1", proxy.port)
    try:
        assert await client.read_model_id() == 0x620C
        await client.set_brightness(100)  # a write goes through when not observing only
        assert fake_controller.brightness == bytes([100])
        assert await client.read(1, 0, 99, 0x0, 2) is None  # refused by the controller
    finally:
        await client.close()
        await asyncio.sleep(0.05)
        await proxy.close()

    stats = proxy.total
    assert (stats.requests, stats.writes, stats.answered, stats.refused) == (3, 1, 3, 1)
    events = _events(tmp_path)
    assert [e["k"] for e in events if "reply" not in e["k"]] == ["read", "WRITE", "read"]
    assert all("ms" in e for e in events if e["k"].endswith("reply"))
    assert next(e for e in events if e["k"] == "WRITE")["data"] == "64"
    assert "[c1]" in (tmp_path / "proxy.log").read_text()


async def test_block_writes_only_observes(fake_controller: FakeController, tmp_path: Path) -> None:
    proxy = await _start(fake_controller, tmp_path, block_writes=True)
    client = NovaClient("127.0.0.1", proxy.port)
    try:
        assert await client.read_model_id() == 0x620C  # reads are not touched
        with pytest.raises(NovaError):
            await client.set_brightness(10)
        with pytest.raises(NovaError):
            await client.write(0, 0, 0, 0x1300_0004, b"\x05")
        assert fake_controller.writes == []  # nothing reached the controller
        # The connection handshake is let through (here the fake refuses it, but it arrived).
        with pytest.raises(NovaError):
            await client.write(0, 0, 0, 0x0100_0000, b"\x00", dst=0xFF)
        assert [w[3] for w in fake_controller.writes] == [0x0100_0000]
    finally:
        await client.close()
        await asyncio.sleep(0.05)
        await proxy.close()
    assert proxy.total.blocked == 2
    assert fake_controller.brightness == b"\xff"
    assert "BLOCKED write to 13000004" in (tmp_path / "proxy.log").read_text()


async def test_each_client_connection_gets_its_own_name(
    fake_controller: FakeController, tmp_path: Path
) -> None:
    proxy = await _start(fake_controller, tmp_path)
    first = NovaClient("127.0.0.1", proxy.port)
    second = NovaClient("127.0.0.1", proxy.port)
    try:
        await asyncio.gather(first.read_model_id(), second.read_model_id())
        assert sorted(proxy.connections) == ["c1", "c2"]
    finally:
        await first.close()
        await second.close()
        await asyncio.sleep(0.05)
        await proxy.close()
    assert {e["c"] for e in _events(tmp_path)} == {"c1", "c2"}


async def test_discovery_answer(fake_controller: FakeController, tmp_path: Path) -> None:
    proxy = await _start(fake_controller, tmp_path, discovery_port=0)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    try:
        loop = asyncio.get_running_loop()
        sock.sendto(b"rqProMI:", ("127.0.0.1", proxy.discovery_address))
        reply = await asyncio.wait_for(loop.sock_recv(sock, 100), 2)
        assert reply == b"rpProMI:App,0161"
        sock.sendto(b"something else", ("127.0.0.1", proxy.discovery_address))
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(loop.sock_recv(sock, 100), 0.3)
    finally:
        sock.close()
        await proxy.close()


def test_refusal_frame_is_a_valid_reply() -> None:
    reply = vcan_proxy.refusal(build_write(5, 1, 0xFF, 0xFFFF, ADDR_CARD_BRIGHTNESS, b"\x10"))
    assert reply[:2] == b"\xaa\x55" and reply[2] == 1 and reply[3] == 5
    assert struct.unpack("<H", reply[-2:])[0] == vcan_proxy.checksum(reply[2:-2])


async def test_ignore_local_refuses_clients_on_the_same_computer(
    fake_controller: FakeController, tmp_path: Path
) -> None:
    proxy = await _start(fake_controller, tmp_path, ignore_local=True)
    client = NovaClient("127.0.0.1", proxy.port, timeout=0.5)
    try:
        with pytest.raises(NovaError):
            await client.read_model_id()  # the connection is closed on it
    finally:
        await client.close()
        await proxy.close()
    assert proxy.total.requests == 0 and proxy.connections == {}
    assert "ignoring connections from this computer" in (tmp_path / "proxy.log").read_text()
