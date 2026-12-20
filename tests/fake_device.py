"""A tiny fake NovaStar controller that speaks the TCP register protocol."""

from __future__ import annotations

import asyncio
import struct

from custom_components.novastar_vx.protocol import (
    ADDR_CARD_BRIGHTNESS,
    ADDR_MODEL_ID,
    ADDR_SCANNER_ALL_MONITOR,
    ADDR_SCANNER_BIT_ERRORS,
    ADDR_SCANNER_BIT_ERRORS_CLEAR,
    ADDR_SCANNER_SIZE,
    ADDR_SENDER_BACKUP_TABLE,
    ADDR_SENDER_CARD_POSITION,
    ADDR_SENDER_LUX,
    ADDR_SENDER_PORT_AREA,
    ADDR_SENDER_REDUNDANT_STATE,
    ADDR_VIDEO_DISPLAY_MODE,
    ADDR_VIDEO_FTB_TIME,
    ADDR_VIDEO_INPUT_TABLE,
    ADDR_VIDEO_MONITOR,
    ADDR_VIDEO_OUTPUT,
    ADDR_VIDEO_WINDOWS,
    CARD_ALL,
    checksum,
)

# Healthy card: 29 °C, 4.0 V, module status ending in 0xFF.
MONITOR_OK = bytes.fromhex(
    "80 3a 00 a8 0d 00 00 00 00 00 00 10 06 01 08 02 00 10 32 54 76 98 ba dc fe e4 ff"
) + bytes(82 - 27)
BACKUP_TABLE = bytes.fromhex("9a 01 00 04 00 02 00 00 00 02 00 01 00 03") + bytes(50)
REDUNDANT_STATE = bytes.fromhex("80 80 00 00 00 ff 00 af")


MAX_CARDS = 1 << 16


class FakeController:
    """Two main outputs (0, 1) with backups (2, 3), and `cards` cards per output."""

    def __init__(self, cards: int = 3) -> None:
        self.cards = {0: cards, 1: cards}  # cards that answer
        self.configured = {0: cards, 1: cards}  # layout stored in the controller
        self.monitor: dict[tuple[int, int], bytes] = {}
        self.redundant_state = REDUNDANT_STATE
        # A broken cable: {main output: cards that still answer on the main output}. The
        # cards after the break answer on the backup output (main + 2) under the same index.
        self.reach: dict[int, int] = {}
        # Cards (output, index) that ignore their next monitoring request, as a busy
        # controller sometimes does.
        self.ignore_once: set[tuple[int, int]] = set()
        # Register address -> how many of its next reads the controller refuses.
        self.refuse_reads: dict[int, int] = {}
        # Control registers (live picture, 1.0 s fade to black), as a real VX1000 shows them.
        self.control = {
            ADDR_VIDEO_DISPLAY_MODE: b"\x03",
            ADDR_VIDEO_FTB_TIME: struct.pack("<H", 50),
        }
        self.brightness = b"\xff"
        # Input table (32-byte records, first byte = signal id) and window list
        # (16-byte header, then 48-byte records) as a real VX1000 shows them.
        # Only the first input has a signal: 1920x1080 at 60 Hz (16666 us per frame).
        self.input_table = b"".join(
            bytes([sig, 0, int(sig == 0x61)]) + struct.pack("<HHH", 1920, 1080, 16666) + bytes(23)
            for sig in (0x61, 0x62, 0x69, 0x6A)
        )
        self.output_resolution = bytes(3) + struct.pack("<HHH", 2048, 1152, 6000)
        self.lux = b"\x08\x80"  # a valid reading of 16 lux, as the real VX1000 gave
        self.monitor_resolution = bytes(1) + struct.pack("<HHH", 1920, 1080, 6000)
        self.windows = bytearray(16 + 3 * 48)
        self.windows[0] = 3
        for n, (on, prio, idx, sig) in enumerate(
            [(1, 0, 0, 0x61), (1, 1, 1, 0x62), (0, 2, 2, 0x69)]
        ):
            base = 16 + 48 * n
            self.windows[base : base + 5] = bytes([on, 0, idx, prio, sig])
        # Bit errors each card counted since its counter was last cleared, by (main, card).
        self.bit_errors: dict[tuple[int, int], int] = {}
        self.reject_writes = False
        # Every write received: (devtype, port, card, address, data, destination).
        self.writes: list[tuple[int, int, int, int, bytes, int]] = []
        self.server: asyncio.Server | None = None
        self.port = 0
        self._writers: set[asyncio.StreamWriter] = set()

    def register(self, devtype: int, port: int, card: int, addr: int) -> bytes | None:
        if self.refuse_reads.get(addr, 0) > 0:
            self.refuse_reads[addr] -= 1
            return None
        if devtype == 0 and addr == ADDR_SENDER_PORT_AREA:
            # Each output is a column of cards 100 px wide, side by side.
            return b"".join(
                struct.pack("<HHHHB", 100, 100 * self.configured[p], 100 * p, 0, 0) for p in (0, 1)
            )
        if devtype == 0 and addr & ~0xFFFF == ADDR_SENDER_CARD_POSITION:
            out = (addr - ADDR_SENDER_CARD_POSITION) // 0x1000
            return b"".join(
                struct.pack("<HH", 0, 100 * i) for i in range(self.configured.get(out, 0))
            )
        if devtype == 0 and addr == ADDR_VIDEO_INPUT_TABLE:
            return self.input_table
        if devtype == 0 and addr == ADDR_VIDEO_MONITOR:
            return self.monitor_resolution
        if devtype == 0 and addr == ADDR_VIDEO_OUTPUT:
            return self.output_resolution
        if devtype == 0 and ADDR_VIDEO_WINDOWS <= addr < ADDR_VIDEO_WINDOWS + len(self.windows):
            return bytes(self.windows[addr - ADDR_VIDEO_WINDOWS :])
        if devtype == 0:
            return {
                ADDR_MODEL_ID: b"\x0c\x62",
                ADDR_SENDER_BACKUP_TABLE: BACKUP_TABLE,
                ADDR_SENDER_REDUNDANT_STATE: self.redundant_state,
                ADDR_SENDER_LUX: self.lux,
                **self.control,
            }.get(addr)
        if port in (2, 3):  # a backup output answers only for the cards behind a break
            main = port - 2
            if main not in self.reach or not self.reach[main] <= card < self.cards.get(main, 0):
                return None
        else:
            main = port
            if card >= min(self.reach.get(main, MAX_CARDS), self.cards.get(main, 0)):
                return None
        if addr == ADDR_SCANNER_ALL_MONITOR and (main, card) in self.ignore_once:
            self.ignore_once.discard((main, card))
            return None
        if addr == ADDR_MODEL_ID:
            return b"\x04\x07"
        if addr == ADDR_SCANNER_SIZE:
            return struct.pack("<HH", 100, 100)
        if addr == ADDR_SCANNER_ALL_MONITOR:
            return self.monitor.get((main, card), MONITOR_OK)
        if addr == ADDR_CARD_BRIGHTNESS:
            return self.brightness
        if addr == ADDR_SCANNER_BIT_ERRORS:
            return b"\x05" + struct.pack("<H", min(self.bit_errors.get((main, card), 0), 0xFFFF))
        return None

    def write(self, devtype: int, port: int, card: int, addr: int, data: bytes, dst: int) -> bool:
        """Apply a write. Returns whether it is acknowledged."""
        self.writes.append((devtype, port, card, addr, data, dst))
        if self.reject_writes:
            return False
        if devtype == 0 and ADDR_VIDEO_WINDOWS <= addr < ADDR_VIDEO_WINDOWS + len(self.windows):
            start = addr - ADDR_VIDEO_WINDOWS
            self.windows[start : start + len(data)] = data
        elif devtype == 0 and addr in self.control:
            self.control[addr] = data
        elif devtype == 1 and addr == ADDR_CARD_BRIGHTNESS:
            self.brightness = data
        elif devtype == 1 and addr == ADDR_SCANNER_BIT_ERRORS_CLEAR and data == b"\x05":
            if card == CARD_ALL:
                self.bit_errors.clear()
            else:
                self.bit_errors.pop((port - 2 if port in (2, 3) else port, card), None)
        else:
            return False
        return True

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._writers.add(writer)
        try:
            while True:
                req = await reader.readexactly(18)
                assert req[:2] == b"\x55\xaa"
                serial, dst, devtype, port = req[3], req[5], req[6], req[7]
                card = struct.unpack("<H", req[8:10])[0]
                code = req[10]
                addr, length = struct.unpack("<IH", req[12:18])
                if code == 1:  # a write carries its data after the header
                    req += await reader.readexactly(length + 2)
                    payload = req[18 : 18 + length]
                    assert struct.unpack("<H", req[-2:])[0] == checksum(req[2:-2])
                    ack = 0 if self.write(devtype, port, card, addr, payload, dst) else 1
                    data = b""
                    length = 0
                else:
                    req += await reader.readexactly(2)
                    assert struct.unpack("<H", req[18:20])[0] == checksum(req[2:18])
                    data = self.register(devtype, port, card, addr)
                    ack = 0 if data is not None else 1
                    data = (data or b"")[:length] if ack == 0 else b""
                body = (
                    bytes([ack, serial, 0x00, 0xFE, devtype, port])
                    + struct.pack("<H", card)
                    + bytes([0, 0])
                    + struct.pack("<IH", addr, len(data))
                    + data
                )
                writer.write(b"\xaa\x55" + body + struct.pack("<H", checksum(body)))
                await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionResetError):
            pass
        finally:
            self._writers.discard(writer)
            writer.close()

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        assert self.server is not None
        self.server.close()
        for writer in list(self._writers):
            writer.close()
        await self.server.wait_closed()
