#!/usr/bin/env python3
"""Make a NovaStar controller on another network show up in V-Can / NovaLCT.

V-Can only finds controllers on its own LAN: it broadcasts the UDP text
``rqProMI:`` from port 3800 and each controller answers ``rpProMI:App,<ver>``.
Then it opens TCP port 5200 on the address the answer came from.

This script, run on the same computer as V-Can:

1. asks the real controller (reachable by VPN or routing) for its answer,
2. answers V-Can's broadcasts with it, so V-Can believes a controller is
   on this computer,
3. forwards every TCP connection on port 5200 to the real controller and logs
   each request and reply in readable form.

Everything V-Can does reaches the real controller, so use it as you would use
V-Can directly. The log (``vcan_proxy.log`` by default) is what you attach to an
issue when you want a new command supported.

    python3 tools/vcan_proxy.py 10.19.5.10

Only the standard library is needed.
"""

from __future__ import annotations

import argparse
import asyncio
import socket
import struct
import sys
import time

DISCOVERY_REQUEST = b"rqProMI:"
DEFAULT_REPLY = b"rpProMI:App,0161"


def stamp() -> str:
    now = time.time()
    return time.strftime("%H:%M:%S", time.localtime(now)) + f".{int(now * 1000) % 1000:03d}"


class Log:
    """Writes every line to the log file; important ones also to the screen."""

    def __init__(self, path: str, quiet_reads: bool) -> None:
        self.file = open(path, "a", buffering=1)  # noqa: SIM115
        self.quiet_reads = quiet_reads

    def line(self, text: str, *, screen: bool = True) -> None:
        self.file.write(f"{stamp()} {text}\n")
        if screen:
            print(f"{stamp()} {text}", flush=True)


class FrameStream:
    """Splits one direction of the TCP stream into protocol frames."""

    def __init__(self, direction: str, log: Log, state: dict) -> None:
        self.direction = direction  # "V-Can -> device" or "device -> V-Can"
        self.log = log
        self.state = state
        self.buf = b""

    def feed(self, data: bytes) -> None:
        self.buf += data
        while True:
            start = min(
                (i for i in (self.buf.find(b"\x55\xaa"), self.buf.find(b"\xaa\x55")) if i >= 0),
                default=-1,
            )
            if start < 0:
                self.buf = self.buf[-1:]
                return
            if start:
                self.log.line(f"{self.direction} unparsed {self.buf[:start].hex(' ')}")
                self.buf = self.buf[start:]
            if len(self.buf) < 18:
                return
            request = self.buf[:2] == b"\x55\xaa"
            code = self.buf[10]
            length = struct.unpack("<H", self.buf[16:18])[0]
            total = 18 + (length if (code == 1 or not request) else 0) + 2
            if len(self.buf) < total:
                return
            self.describe(self.buf[:total], request)
            self.buf = self.buf[total:]

    def describe(self, frame: bytes, request: bool) -> None:
        serial, dst, devtype, port = frame[3], frame[5], frame[6], frame[7]
        card = struct.unpack("<H", frame[8:10])[0]
        code = frame[10]
        addr, length = struct.unpack("<IH", frame[12:18])
        data = frame[18 : 18 + (length if (code == 1 or not request) else 0)]
        # Writes are what matters for a new command, so keep them whole.
        limit = len(data) if code == 1 and request else 48
        shown = data[:limit].hex(" ") + (" ..." if len(data) > limit else "")
        where = f"dev={devtype:02x} port={port:02x} card={card:04x}"
        if request:
            kind = "WRITE" if code == 1 else "read "
            self.state[serial] = (kind, addr)
            head = f"-> {kind} #{serial:02x} dst={dst:02x} {where}"
            text = f"{head} addr={addr:08x} len={length} {shown}"
            important = code == 1
        else:
            kind, req_addr = self.state.get(serial, ("?", addr))
            text = (
                f"<- {kind} #{serial:02x} ack={frame[2]:02x} addr={addr:08x} len={length} {shown}"
            )
            important = kind == "WRITE" or frame[2] != 0
        self.log.line(text, screen=important or not self.log.quiet_reads)


async def pump(reader, writer, stream: FrameStream) -> None:
    try:
        while data := await reader.read(65536):
            stream.feed(data)
            writer.write(data)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        writer.close()


async def handle_client(client_r, client_w, upstream: tuple[str, int], log: Log) -> None:
    peer = client_w.get_extra_info("peername")
    log.line(f"connection from {peer}")
    try:
        up_r, up_w = await asyncio.wait_for(asyncio.open_connection(*upstream), 5)
    except (OSError, TimeoutError) as err:
        log.line(f"cannot reach {upstream[0]}:{upstream[1]}: {err}")
        client_w.close()
        return
    state: dict = {}
    await asyncio.gather(
        pump(client_r, up_w, FrameStream("V-Can -> device", log, state)),
        pump(up_r, client_w, FrameStream("device -> V-Can", log, state)),
    )
    log.line(f"connection from {peer} closed")


class Discovery(asyncio.DatagramProtocol):
    """Answers V-Can's "rqProMI:" broadcasts."""

    def __init__(self, reply: bytes, log: Log) -> None:
        self.reply = reply
        self.log = log
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr) -> None:
        if data == DISCOVERY_REQUEST and self.transport is not None:
            self.transport.sendto(self.reply, addr)
            self.log.line(f"answered discovery from {addr[0]}:{addr[1]}", screen=False)


def ask_controller(host: str) -> bytes:
    """Return the real controller's discovery answer."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(2)
    try:
        sock.sendto(DISCOVERY_REQUEST, (host, 3800))
        data, _ = sock.recvfrom(1024)
        return data
    except OSError:
        return DEFAULT_REPLY
    finally:
        sock.close()


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("host", help="IP address of the real controller")
    parser.add_argument("--port", type=int, default=5200, help="controller TCP port")
    parser.add_argument("--log", default="vcan_proxy.log", help="log file")
    parser.add_argument("--all", action="store_true", help="also show read requests on screen")
    args = parser.parse_args()

    log = Log(args.log, quiet_reads=not args.all)
    reply = ask_controller(args.host)
    log.line(f"controller answers discovery with {reply!r}")

    loop = asyncio.get_running_loop()
    try:
        server = await asyncio.start_server(
            lambda r, w: handle_client(r, w, (args.host, args.port), log), "0.0.0.0", 5200
        )
    except OSError as err:
        sys.exit(f"Cannot listen on TCP 5200 ({err}). Is another proxy or controller tool running?")
    await loop.create_datagram_endpoint(
        lambda: Discovery(reply, log),
        local_addr=("0.0.0.0", 3800),
        reuse_port=True,
        allow_broadcast=True,
    )
    log.line(f"ready: V-Can should find a controller on this computer; forwarding to {args.host}")
    print("Writes and errors are shown here; everything is in", args.log, "(Ctrl+C to stop)")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
