#!/usr/bin/env python3
"""Make a NovaStar controller on another network show up in V-Can or NovaLCT, and log its traffic.

V-Can and NovaLCT only find controllers on their own LAN: they broadcast the UDP text
``rqProMI:`` from port 3800 and each controller answers ``rpProMI:App,<ver>``. Then they open TCP
port 5200 on the address the answer came from.

Run this script on a computer that can reach the controller (by VPN or routing) and that the
computer running V-Can or NovaLCT can reach. It:

1. asks the real controller for its discovery answer,
2. answers the broadcasts with it, so the tool believes a controller is on this computer,
3. forwards every TCP connection on port 5200 to the real controller, one upstream connection
   per client connection, and logs each request and reply,
4. measures, per connection, how many requests are sent and how long the controller takes to
   answer them, which shows how heavy a tool is on the controller.

Everything the tool does reaches the real controller, so use it as you would use the tool
directly, or add ``--block-writes`` to only observe (see below).

    python3 tools/vcan_proxy.py 10.19.5.10

Files written next to ``--log`` (default ``vcan_proxy.log``):

- ``vcan_proxy.log``: readable lines, one per request and reply;
- ``vcan_proxy.jsonl``: one JSON object per frame (time, connection, kind, address, length, answer
  time in ms) for analysis scripts.

Only the standard library is needed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import socket
import struct
import sys
import time
from dataclasses import dataclass, field

DISCOVERY_REQUEST = b"rqProMI:"
DEFAULT_REPLY = b"rpProMI:App,0161"
HANDSHAKE_ADDR = 0x0100_0000  # the one-byte broadcast write V-Can's server sends on connecting
HEADER = 18  # a frame is 55 AA, 16 header bytes, data, then a 2-byte checksum


def stamp() -> str:
    now = time.time()
    return time.strftime("%H:%M:%S", time.localtime(now)) + f".{int(now * 1000) % 1000:03d}"


def checksum(body: bytes) -> int:
    return (sum(body) + 0x5555) & 0xFFFF


def refusal(request: bytes) -> bytes:
    """Build the reply of a controller that refuses a request (ack 1, no data)."""
    serial, devtype, port = request[3], request[6], request[7]
    card = request[8:10]
    addr = struct.unpack("<I", request[12:16])[0]
    body = (
        bytes([1, serial, 0x00, 0xFE, devtype, port])
        + card
        + bytes([0, 0])
        + struct.pack("<IH", addr, 0)
    )
    return b"\xaa\x55" + body + struct.pack("<H", checksum(body))


@dataclass
class Stats:
    """Counters of one connection (or of all of them)."""

    requests: int = 0
    writes: int = 0
    blocked: int = 0
    refused: int = 0  # replies with an error code
    unanswered: int = 0
    bytes_up: int = 0
    bytes_down: int = 0
    latency_sum: float = 0.0
    latency_max: float = 0.0
    answered: int = 0
    window_start: float = field(default_factory=time.monotonic)
    window_requests: int = 0

    def answer(self, seconds: float, ack: int) -> None:
        self.answered += 1
        self.latency_sum += seconds
        self.latency_max = max(self.latency_max, seconds)
        if ack:
            self.refused += 1

    def summary(self) -> str:
        average = f"{self.latency_sum / self.answered * 1000:.0f}" if self.answered else "-"
        return (
            f"requests={self.requests} writes={self.writes} blocked={self.blocked} "
            f"refused={self.refused} unanswered={self.unanswered} "
            f"answer avg={average} ms max={self.latency_max * 1000:.0f} ms"
        )


class Log:
    """Writes every line to the log file and every frame to the JSON lines file."""

    def __init__(self, path: str, *, show_reads: bool, quiet: bool = False) -> None:
        self.file = open(path, "a", buffering=1)  # noqa: SIM115
        base = path[: -len(".log")] if path.endswith(".log") else path
        self.events = open(base + ".jsonl", "a", buffering=1)  # noqa: SIM115
        self.show_reads = show_reads
        self.quiet = quiet

    def line(self, text: str, *, screen: bool = True) -> None:
        self.file.write(f"{stamp()} {text}\n")
        if screen and not self.quiet:
            print(f"{stamp()} {text}", flush=True)

    def event(self, **fields) -> None:
        self.events.write(json.dumps({"t": round(time.time(), 3), **fields}) + "\n")

    def close(self) -> None:
        self.file.close()
        self.events.close()


class Connection:
    """One client connection and what has been asked on it."""

    def __init__(self, name: str, peer: str) -> None:
        self.name = name
        self.peer = peer
        self.stats = Stats()
        self.pending: dict[int, tuple[float, str, int]] = {}  # serial -> (sent, kind, address)


class FrameStream:
    """Splits one direction of the TCP stream into protocol frames and reports each."""

    def __init__(self, conn: Connection, log: Log, total: Stats, *, upstream: bool) -> None:
        self.conn = conn
        self.log = log
        self.total = total
        self.upstream = upstream  # True: client to controller (requests)
        self.buf = b""

    def feed(self, data: bytes) -> list[bytes]:
        """Report the frames in the data and return the whole frames found, in order."""
        self.buf += data
        frames: list[bytes] = []
        while True:
            start = min(
                (i for i in (self.buf.find(b"\x55\xaa"), self.buf.find(b"\xaa\x55")) if i >= 0),
                default=-1,
            )
            if start < 0:
                self.buf = self.buf[-1:]
                return frames
            if start:
                self.log.line(
                    f"[{self.conn.name}] {'up' if self.upstream else 'down'} unparsed "
                    f"{self.buf[:start][:32].hex(' ')} ({start} bytes)"
                )
                self.buf = self.buf[start:]
            if len(self.buf) < HEADER:
                return frames
            request = self.buf[:2] == b"\x55\xaa"
            code = self.buf[10]
            length = struct.unpack("<H", self.buf[16:18])[0]
            total = HEADER + (length if (code == 1 or not request) else 0) + 2
            if len(self.buf) < total:
                return frames
            frames.append(self.buf[:total])
            self.describe(self.buf[:total], request)
            self.buf = self.buf[total:]

    def describe(self, frame: bytes, request: bool) -> None:
        serial, dst, devtype, port = frame[3], frame[5], frame[6], frame[7]
        card = struct.unpack("<H", frame[8:10])[0]
        code = frame[10]
        addr, length = struct.unpack("<IH", frame[12:18])
        data = frame[HEADER : HEADER + (length if (code == 1 or not request) else 0)]
        # Writes are what matters for a new command, so keep them (up to 256 bytes).
        limit = 256 if code == 1 and request else 48
        shown = data[:limit].hex(" ") + (" ..." if len(data) > limit else "")
        where = f"dev={devtype:02x} port={port:02x} card={card:04x}"
        conn, now = self.conn, time.monotonic()
        if request:
            kind = "WRITE" if code == 1 else "read"
            conn.pending[serial] = (now, kind, addr)
            for stats in (conn.stats, self.total):
                stats.requests += 1
                stats.window_requests += 1
                stats.writes += code == 1
                stats.bytes_up += len(frame)
            text = (
                f"[{conn.name}] -> {kind:5s} #{serial:02x} dst={dst:02x} {where} "
                f"addr={addr:08x} len={length} {shown}"
            )
            important = code == 1
            self.log.event(
                c=conn.name,
                k=kind,
                s=serial,
                dev=devtype,
                port=port,
                card=card,
                addr=f"{addr:08x}",
                len=length,
                **({"data": data[:64].hex()} if code == 1 else {}),
            )
        else:
            sent, kind, req_addr = conn.pending.pop(serial, (now, "?", addr))
            seconds = now - sent
            ack = frame[2]
            for stats in (conn.stats, self.total):
                stats.answer(seconds, ack)
                stats.bytes_down += len(frame)
            text = (
                f"[{conn.name}] <- {kind:5s} #{serial:02x} ack={ack:02x} addr={addr:08x} "
                f"len={length} {seconds * 1000:.0f} ms {shown}"
            )
            important = kind == "WRITE" or ack != 0
            self.log.event(
                c=conn.name,
                k=f"{kind}-reply",
                s=serial,
                ack=ack,
                addr=f"{addr:08x}",
                len=length,
                ms=round(seconds * 1000, 1),
            )
        self.log.line(text, screen=important or self.log.show_reads)


class Proxy:
    """The proxy: a TCP forwarder with logging, and the discovery answer."""

    def __init__(
        self,
        host: str,
        *,
        port: int = 5200,
        listen_port: int = 5200,
        discovery_port: int | None = 3800,
        bind: str = "0.0.0.0",
        log_path: str = "vcan_proxy.log",
        show_reads: bool = False,
        quiet: bool = False,
        block_writes: bool = False,
        allow_writes: frozenset[int] = frozenset({HANDSHAKE_ADDR}),
        stats_interval: float = 30.0,
        reply: bytes | None = None,
        ignore_local: bool = False,
    ) -> None:
        self.upstream = (host, port)
        self.listen_port = listen_port
        self.discovery_port = discovery_port
        self.bind = bind
        self.log = Log(log_path, show_reads=show_reads, quiet=quiet)
        self.block_writes = block_writes
        self.allow_writes = allow_writes
        self.stats_interval = stats_interval
        self.reply = reply
        self.ignore_local = ignore_local
        self._ignored = 0
        self.total = Stats()
        self.connections: dict[str, Connection] = {}
        self._count = 0
        self._server: asyncio.Server | None = None
        self._transport: asyncio.DatagramTransport | None = None
        self._reporter: asyncio.Task | None = None

    @property
    def port(self) -> int:
        assert self._server is not None
        return self._server.sockets[0].getsockname()[1]

    @property
    def discovery_address(self) -> int | None:
        """The UDP port the discovery answer is served on (useful when it was left to the OS)."""
        return self._transport.get_extra_info("sockname")[1] if self._transport else None

    async def start(self) -> None:
        if self.reply is None:
            self.reply = ask_controller(self.upstream[0])
            self.log.line(f"controller answers discovery with {self.reply!r}")
        self._server = await asyncio.start_server(self._handle, self.bind, self.listen_port)
        if self.discovery_port is not None:
            loop = asyncio.get_running_loop()
            self._transport, _ = await loop.create_datagram_endpoint(
                lambda: Discovery(self.reply or DEFAULT_REPLY, self.log),
                local_addr=(self.bind, self.discovery_port),
                reuse_port=True,
                allow_broadcast=True,
            )
        if self.stats_interval:
            self._reporter = asyncio.create_task(self._report())
        self.log.line(
            f"ready: listening on TCP {self.port}, "
            f"forwarding to {self.upstream[0]}:{self.upstream[1]}"
            + (", blocking writes" if self.block_writes else "")
        )

    async def close(self) -> None:
        if self._reporter:
            self._reporter.cancel()
        if self._transport:
            self._transport.close()
        if self._server:
            self._server.close()
            await self._server.wait_closed()
        self.log.line("totals: " + self.total.summary(), screen=False)
        self.log.close()

    async def _report(self) -> None:
        last = time.monotonic()
        while True:
            await asyncio.sleep(self.stats_interval)
            now = time.monotonic()
            seconds = now - last
            last = now
            live = [c for c in self.connections.values() if c.stats.window_requests]
            for conn in live:
                rate = conn.stats.window_requests / seconds
                self.log.line(
                    f"[{conn.name}] {conn.peer}: {rate:.1f} requests/s over {seconds:.0f} s | "
                    + conn.stats.summary()
                )
                conn.stats.window_requests = 0
            self.total.window_requests = 0

    async def _handle(self, client_r, client_w) -> None:
        peer = client_w.get_extra_info("peername")
        if self.ignore_local and peer[0] == client_w.get_extra_info("sockname")[0]:
            # A tool on this same computer (V-Can's own server polls any controller it finds):
            # refuse it, so it adds nothing to the traffic that is being measured.
            self._ignored += 1
            if self._ignored in (1, 10, 100, 1000):
                self.log.line(f"ignoring connections from this computer ({self._ignored} so far)")
            client_w.close()
            return
        self._count += 1
        conn = Connection(f"c{self._count}", f"{peer[0]}:{peer[1]}")
        self.connections[conn.name] = conn
        self.log.line(f"[{conn.name}] connection from {conn.peer}")
        try:
            up_r, up_w = await asyncio.wait_for(asyncio.open_connection(*self.upstream), 5)
        except (OSError, TimeoutError) as err:
            self.log.line(
                f"[{conn.name}] cannot reach {self.upstream[0]}:{self.upstream[1]}: {err}"
            )
            client_w.close()
            return
        requests = FrameStream(conn, self.log, self.total, upstream=True)
        replies = FrameStream(conn, self.log, self.total, upstream=False)
        await asyncio.gather(
            self._pump_requests(client_r, client_w, up_w, requests),
            self._pump(up_r, client_w, replies),
        )
        conn.stats.unanswered = len(conn.pending)
        self.total.unanswered += conn.stats.unanswered
        self.log.line(f"[{conn.name}] closed. " + conn.stats.summary())

    async def _pump(self, reader, writer, stream: FrameStream) -> None:
        try:
            while data := await reader.read(65536):
                stream.feed(data)
                writer.write(data)
                await writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            writer.close()

    async def _pump_requests(self, reader, client_w, up_w, stream: FrameStream) -> None:
        """Client to controller, optionally refusing writes instead of forwarding them."""
        try:
            while data := await reader.read(65536):
                frames = stream.feed(data)
                if not self.block_writes:
                    up_w.write(data)
                    await up_w.drain()
                    continue
                for frame in frames:  # only whole frames are passed on when observing
                    addr = struct.unpack("<I", frame[12:16])[0]
                    if frame[10] == 1 and addr not in self.allow_writes:
                        for stats in (stream.conn.stats, self.total):
                            stats.blocked += 1
                        self.log.line(f"[{stream.conn.name}] BLOCKED write to {addr:08x}")
                        stream.conn.pending.pop(
                            frame[3], None
                        )  # answered here, not by the controller
                        client_w.write(refusal(frame))
                    else:
                        up_w.write(frame)
                await up_w.drain()
                await client_w.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            up_w.close()


class Discovery(asyncio.DatagramProtocol):
    """Answers the "rqProMI:" broadcasts of V-Can and NovaLCT."""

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
    parser.add_argument("--listen-port", type=int, default=5200, help="TCP port to listen on")
    parser.add_argument("--no-discovery", action="store_true", help="don't answer broadcasts")
    parser.add_argument("--log", default="vcan_proxy.log", help="log file")
    parser.add_argument("--all", action="store_true", help="also show read requests on screen")
    parser.add_argument(
        "--ignore-local",
        action="store_true",
        help="refuse connections from this same computer (V-Can's server polls what it finds)",
    )
    parser.add_argument("--stats", type=float, default=30.0, help="seconds between rate reports")
    parser.add_argument(
        "--block-writes",
        action="store_true",
        help="observe only: answer every write request with a refusal instead of sending it on",
    )
    parser.add_argument(
        "--allow-write",
        action="append",
        default=[],
        metavar="ADDR",
        help="with --block-writes, still let writes to this address through (hex, repeatable); "
        "the connection handshake 01000000 is always allowed",
    )
    args = parser.parse_args()

    allowed = frozenset({HANDSHAKE_ADDR, *(int(a, 16) for a in args.allow_write)})
    proxy = Proxy(
        args.host,
        port=args.port,
        listen_port=args.listen_port,
        discovery_port=None if args.no_discovery else 3800,
        log_path=args.log,
        show_reads=args.all,
        block_writes=args.block_writes,
        allow_writes=allowed,
        stats_interval=args.stats,
        ignore_local=args.ignore_local,
    )
    try:
        await proxy.start()
    except OSError as err:
        sys.exit(f"Cannot listen ({err}). Is another proxy or controller tool running?")
    print(
        "Writes, refusals and rates are shown here; everything is in", args.log, "(Ctrl+C to stop)"
    )
    try:
        await asyncio.Event().wait()
    finally:
        await proxy.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
