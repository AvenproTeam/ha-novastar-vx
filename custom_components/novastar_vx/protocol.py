"""Async client for the NovaStar binary register protocol (TCP port 5200).

Request frame (multi-byte fields little endian):

    55 AA | ack | serial | src=FE | dst | device type | output port |
    card index (2) | code (0 read, 1 write) | reserved | address (4) |
    length (2) | data | checksum (2)

checksum = (sum of every byte after the 55 AA header + 0x5555) & 0xFFFF.
Replies start with AA 55 and have the same layout; ack == 0 means success.

This module only depends on the standard library, so it can be used and
tested on its own.

Monitoring only ever sends read requests. Write requests (``build_write`` and
the ``set_*`` methods of ``NovaClient``) are used only by the control entities,
which exist only when the user turns on "Allow control" in the options.
"""

from __future__ import annotations

import asyncio
import struct
import time
from collections import Counter, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace

DEV_SENDER = 0x00
DEV_RECEIVER = 0x01

# Destination byte of a frame: the sender itself, or every device ("broadcast").
DST_SENDER = 0x00
DST_BROADCAST = 0xFF
PORT_ALL = 0xFF
CARD_ALL = 0xFFFF

# Register addresses, from the NovaLCT address map.
ADDR_MODEL_ID = 0x0000_0002
ADDR_SCANNER_ALL_MONITOR = 0x0A00_0000
LEN_SCANNER_ALL_MONITOR = 82
ADDR_SENDER_REDUNDANT_STATE = 0x0200_0098  # one byte per output
ADDR_SENDER_BACKUP_TABLE = 0x0230_0000  # main -> backup output pairs
ADDR_SENDER_PORT_AREA = 0x0200_00B1  # per output: width, height, x, y (u16) + 1 spare byte
PORT_AREA_STRIDE = 9
ADDR_SENDER_CARD_POSITION = 0x0300_0000  # per output block of (x, y) u16 pairs
CARD_POSITION_STRIDE = 0x1000
ADDR_SCANNER_SIZE = 0x0200_0017  # width, height (u16) of the area a card drives

# Control registers of the VX1000. The addresses were taken from NovaStar's own
# V-Can software (its VX1000 device description and its protocol library) and
# each one was then checked by writing and reading back on a real VX1000.
ADDR_VIDEO_DISPLAY_MODE = 0x1300_0004  # one byte, see DISPLAY_MODES
ADDR_VIDEO_FTB_TIME = 0x1300_0033  # u16, duration of the fade to black, in FTB_UNIT steps
ADDR_CARD_BRIGHTNESS = 0x0200_0001  # global brightness of a receiving card, 0-255

# V-Can writes 3 for the live picture, 4 to freeze the PGM and 5 for a black PGM.
DISPLAY_MODES = {"normal": 3, "freeze": 4, "black": 5}

# The video inputs of the VX1000 and the layers (windows) that show them.
# The table lists every input as a 32-byte record whose first byte is the signal
# id. The window list is a 16-byte header (byte 0 = number of windows) followed by
# one 48-byte record per window: on/off, window number, input index, priority,
# signal id, then position and size. V-Can changes a layer's input by writing
# bytes 2-4 of its record: [input index, priority, signal id].
ADDR_VIDEO_INPUT_TABLE = 0x1301_0001
INPUT_RECORD = 32
ADDR_VIDEO_OUTPUT = 0x1304_0000  # output resolution: 9 bytes, see OutputResolution
ADDR_VIDEO_MONITOR = 0x1304_1400  # monitor (HDMI) output: type byte, then w, h, rate x 100
ADDR_VIDEO_WINDOWS = 0x1302_0000
WINDOW_HEADER = 16
WINDOW_RECORD = 48
MAX_WINDOWS = 5

FTB_UNIT = 0.02  # seconds per step of the FTB time register
FTB_MIN = 0.5  # seconds, the range V-Can offers
FTB_MAX = 2.0

# Controllers on the same network answer a UDP broadcast, the way V-Can finds them:
# the request is the text "rqProMI:" sent to port 3800, the answer "rpProMI:" followed
# by "<mode>,<version>" (for example "rpProMI:App,0161").
DISCOVERY_PORT = 3800
DISCOVERY_REQUEST = b"rqProMI:"
DISCOVERY_REPLY = b"rpProMI:"

# The ambient light sensor plugged into the VX1000 is read from the sender (device type 0) with a
# plain read. NovaLCT's ReadSenderBrightnessLux does exactly this: the top bit of the second byte
# says the reading is valid, and the lux value is that byte (without the top bit) and the first
# byte, times two.
ADDR_SENDER_LUX = 0x0200_000F

# Bit error counter of a receiving card: how many corrupt packets came in on its input
# cable. NovaLCT's bit error detection reads it (3 bytes: a flag byte, then the count as
# u16) and clears it right after with one byte 0x05; the count stops at 0xFFFF. Checked
# by capturing NovaLCT talking to a VX1000 with A8S cards.
ADDR_SCANNER_BIT_ERRORS = 0x0200_014A
LEN_SCANNER_BIT_ERRORS = 3
ADDR_SCANNER_BIT_ERRORS_CLEAR = 0x0100_0076
BIT_ERRORS_CLEAR = b"\x05"
BIT_ERRORS_FULL = 0xFFFF

CARD_RETRIES_PER_POLL = 4  # second tries for unanswered cards, per poll
MAX_PORTS = 16
MAX_CARDS_PER_PORT = 256

KNOWN_MODELS = {0x620C: "VX1000"}


class NovaError(Exception):
    """Raised when the controller can't be reached or the connection drops."""


def checksum(body: bytes) -> int:
    """Return the frame checksum for the bytes after the header."""
    return (sum(body) + 0x5555) & 0xFFFF


def _frame(
    code: int,
    serial: int,
    dst: int,
    devtype: int,
    port: int,
    card: int,
    addr: int,
    length: int,
    data: bytes = b"",
) -> bytes:
    body = (
        bytes([0x00, serial & 0xFF, 0xFE, dst, devtype, port])
        + struct.pack("<H", card)
        + bytes([code, 0x00])
        + struct.pack("<IH", addr, length)
        + data
    )
    return b"\x55\xaa" + body + struct.pack("<H", checksum(body))


def build_read(serial: int, devtype: int, port: int, card: int, addr: int, length: int) -> bytes:
    """Build a read request frame."""
    return _frame(0x00, serial, DST_SENDER, devtype, port, card, addr, length)


def build_write(
    serial: int,
    devtype: int,
    port: int,
    card: int,
    addr: int,
    data: bytes,
    dst: int = DST_SENDER,
) -> bytes:
    """Build a write request frame. Only the control entities use this."""
    return _frame(0x01, serial, dst, devtype, port, card, addr, len(data), data)


def model_name(model_id: int | None) -> str:
    """Return a readable controller model name."""
    if model_id is None:
        return "Controller"
    return KNOWN_MODELS.get(model_id, f"Controller 0x{model_id:04X}")


@dataclass
class CardStatus:
    """Monitoring data for one receiving card."""

    port: int
    index: int
    online: bool
    temperature: float | None = None
    voltage: float | None = None
    humidity: int | None = None
    monitor_card_connected: bool = False
    module_status: bytes = b""
    raw: bytes = b""
    via_backup: bool = False  # answered on the output's backup port, not on the main one

    @property
    def module_flag(self) -> int | None:
        """Last byte of the module-status block (0xFF on most healthy cards)."""
        return self.module_status[-1] if self.module_status else None


@dataclass
class Rect:
    """A rectangle on the screen, in pixels."""

    x: int
    y: int
    width: int
    height: int


@dataclass
class ScreenGeometry:
    """Where every output and card sits on the screen."""

    width: int
    height: int
    ports: dict[int, Rect] = field(default_factory=dict)
    cards: dict[tuple[int, int], Rect] = field(default_factory=dict)


def input_name(signal: int) -> str:
    """Return a stable name for a signal id, following the names V-Can shows."""
    kind, number = signal >> 4, signal & 0x07
    if kind == 0x6:
        return f"dvi_{number}" if signal & 0x08 else f"hdmi_{number}"
    if kind == 0xE:
        return f"opt_{number}" if signal & 0x08 else "dvi_mosaic"
    if kind == 0x3:
        return f"sdi_{number}" if number else "sdi"
    return f"input_{signal:02x}"


def input_label(signal: int) -> str:
    """Return a readable label for a signal id, such as "HDMI 1" or "DVI mosaic"."""
    name = input_name(signal)
    if name == "dvi_mosaic":
        return "DVI mosaic"
    head, *rest = name.split("_")
    return " ".join([head.upper(), *rest])


@dataclass
class InputSignal:
    """One input of the controller and the signal it currently receives.

    The table keeps the last resolution of an input that has lost its signal, so
    ``width``, ``height`` and ``refresh`` only mean something while ``locked``.
    """

    signal: int
    locked: bool
    width: int
    height: int
    refresh: float | None  # Hz


@dataclass
class OutputResolution:
    """A resolution the controller outputs (the LED screen, or its monitor output)."""

    width: int
    height: int
    refresh: float  # Hz


def decode_input_signal(record: bytes) -> InputSignal:
    """Decode one 32-byte record of the input table."""
    width, height, period = struct.unpack("<HHH", record[3:9])
    # Bytes 7-8 hold the frame period in microseconds.
    return InputSignal(
        signal=record[0],
        locked=record[2] == 1,
        width=width,
        height=height,
        refresh=round(1_000_000 / period, 2) if period else None,
    )


def decode_output_resolution(data: bytes) -> OutputResolution | None:
    """Decode the 9-byte output resolution (type, preset, rate preset, w, h, rate x 100)."""
    if len(data) < 9:
        return None
    width, height, rate = struct.unpack("<HHH", data[3:9])
    if not width or not height:
        return None
    return OutputResolution(width, height, rate / 100)


def decode_monitor_resolution(data: bytes) -> OutputResolution | None:
    """Decode the 7-byte monitor output resolution (type, w, h, rate x 100)."""
    if len(data) < 7:
        return None
    width, height, rate = struct.unpack("<HHH", data[1:7])
    if not width or not height:
        return None
    return OutputResolution(width, height, rate / 100)


@dataclass
class Layer:
    """One window of the current picture."""

    enabled: bool
    priority: int
    source: int  # signal id
    index: int  # position of the source in the input table


@dataclass
class ControlState:
    """Raw values of the control registers. None means "no answer"."""

    display_mode: int | None = None
    brightness: int | None = None  # 0-255, read from the first receiving card
    ftb_time: int | None = None  # in FTB_UNIT steps
    inputs: list[int] = field(default_factory=list)  # signal ids, in table order
    layers: list[Layer] = field(default_factory=list)


@dataclass
class ControllerStatus:
    """Result of one poll."""

    model_id: int
    redundancy: list[tuple[int, int]] = field(default_factory=list)
    redundant_state: dict[int, int] = field(default_factory=dict)
    backup_port_responding: dict[int, bool] = field(default_factory=dict)
    cards_on_backup: dict[int, int] = field(default_factory=dict)  # main output -> cards
    cards: dict[tuple[int, int], CardStatus] = field(default_factory=dict)
    illuminance: Illuminance | None = None  # None if the controller has no such register
    module_flag_baseline: int | None = None  # what most cards report; see decode_baseline
    input_signals: list[InputSignal] = field(default_factory=list)  # empty if unsupported
    output_resolution: OutputResolution | None = None  # the LED screen
    monitor_resolution: OutputResolution | None = None  # the monitor (HDMI) output
    control: ControlState | None = None  # only read when control is allowed


def decode_monitor(port: int, index: int, data: bytes) -> CardStatus:
    """Decode the 82-byte Scanner_AllMonitorData block of a receiving card."""
    temp = None
    if len(data) >= 2 and data[0] & 0x80:
        temp = (-0.5 if (data[0] & 0x7F) == 1 else 0.5) * data[1]
    humidity = data[2] & 0x7F if len(data) > 2 and data[2] & 0x80 else None
    voltage = round((data[3] & 0x7F) / 10, 1) if len(data) > 3 and data[3] & 0x80 else None
    return CardStatus(
        port=port,
        index=index,
        online=True,
        temperature=temp,
        voltage=voltage,
        humidity=humidity,
        monitor_card_connected=len(data) > 32 and data[32] == 1,
        module_status=bytes(data[11:27]),
        raw=bytes(data),
    )


@dataclass(frozen=True)
class Illuminance:
    """The reading of the light sensor of the controller."""

    valid: bool  # False while no sensor is connected or it gives no reading
    lux: int | None = None


def decode_illuminance(data: bytes) -> Illuminance | None:
    """Decode the 2-byte light sensor register, or None if it isn't 2 bytes."""
    if len(data) < 2:
        return None
    if data[1] >> 7 != 1:
        return Illuminance(valid=False)
    return Illuminance(valid=True, lux=(((data[1] & 0x7F) << 8) + data[0]) * 2)


def decode_bit_errors(data: bytes | None) -> int | None:
    """Decode the bit error register: the error count, or None without a full reply."""
    if not data or len(data) < LEN_SCANNER_BIT_ERRORS:
        return None
    return struct.unpack("<H", data[1:3])[0]


@dataclass(frozen=True)
class RequestStats:
    """How much the integration is asking the controller."""

    per_minute: int  # requests sent in the last 60 seconds
    average_ms: float | None  # average time to get an answer, same window
    refused_last_hour: int  # requests the controller refused or did not answer


def module_flag_baseline(cards: Iterable[CardStatus]) -> int | None:
    """Return the module flag most online cards report, or None if there is no clear one.

    The meaning of this byte isn't documented, and on a real VX1000 every card reports the
    same value (0xFF at one time, 0x00 at another). Comparing with a fixed value would flag
    every cabinet. So a card is only worth a look when it differs from most of the others.
    """
    flags = [c.module_flag for c in cards if c.online and c.module_flag is not None]
    if len(flags) < 3:
        return None  # too few cards to say what is usual
    value, count = Counter(flags).most_common(1)[0]
    return value if count * 2 > len(flags) else None


def decode_redundancy(data: bytes) -> list[tuple[int, int]]:
    """Decode the backup table into (main output, backup output) pairs, 0-based.

    Layout seen on a VX1000: 4 header bytes, the pair count as a big-endian
    u16, then one big-endian (main u16, backup u16) entry per pair.
    """
    if len(data) < 6:
        return []
    count = int.from_bytes(data[4:6], "big")
    pairs = []
    for i in range(min(count, MAX_PORTS)):
        off = 6 + i * 4
        if off + 4 > len(data):
            break
        main = int.from_bytes(data[off : off + 2], "big")
        backup = int.from_bytes(data[off + 2 : off + 4], "big")
        if main < MAX_PORTS and backup < MAX_PORTS:
            pairs.append((main, backup))
    return pairs


class NovaClient:
    """Minimal async client. Sends one request at a time."""

    def __init__(
        self, host: str, port: int = 5200, timeout: float = 1.5, min_gap: float = 0.0
    ) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        # Least time between the end of a request and the start of the next one. NovaLCT
        # pauses between the reads of a card; without a gap the integration would send a
        # full update as one burst, keeping the controller busy while others wait.
        self.min_gap = min_gap
        self._last_end = 0.0
        self._recent: deque[tuple[float, float]] = deque()  # (finished, seconds), last minute
        self._refused: deque[float] = deque()  # when requests were refused, last hour
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._serial = 0
        self._lock = asyncio.Lock()
        self._on_backup: set[tuple[int, int]] = set()  # cards that answered on their backup
        self._break_ports: set[int] = set()  # outputs where a card answered on the backup
        self._backup_of: dict[int, int] = {}  # main output -> its backup output

    async def connect(self) -> None:
        """Open the TCP connection if it isn't open."""
        if self._writer is not None:
            return
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), self.timeout * 3
            )
        except (OSError, TimeoutError) as err:
            raise NovaError(f"Cannot connect to {self.host}:{self.port}: {err}") from err

    async def close(self) -> None:
        """Close the connection."""
        writer, self._reader, self._writer = self._writer, None, None
        if writer is not None:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    async def _read_frame(self) -> bytes:
        assert self._reader is not None
        while True:
            if await self._reader.readexactly(1) != b"\xaa":
                continue
            if await self._reader.readexactly(1) != b"\x55":
                continue
            head = await self._reader.readexactly(16)
            length = struct.unpack("<H", head[14:16])[0]
            rest = await self._reader.readexactly(length + 2)
            return b"\xaa\x55" + head + rest

    async def _transact(self, build: Callable[[int], bytes]) -> bytes | None:
        """Send the frame built for the next serial number and return the matching reply.

        Returns None when nothing answers in time.
        """
        async with self._lock:
            await self.connect()
            assert self._writer is not None
            if self.min_gap and (wait := self._last_end + self.min_gap - time.monotonic()) > 0:
                await asyncio.sleep(wait)
            self._serial = (self._serial + 1) & 0xFF
            serial = self._serial
            started = time.monotonic()
            frame: bytes | None = None
            try:
                self._writer.write(build(serial))
                await self._writer.drain()
                while True:
                    reply = await asyncio.wait_for(self._read_frame(), self.timeout)
                    if reply[3] == serial:
                        frame = reply  # anything else is a late reply to an earlier request
                        return frame
            except TimeoutError:
                return None
            except (OSError, asyncio.IncompleteReadError) as err:
                await self.close()
                raise NovaError(f"Connection lost: {err}") from err
            finally:
                self._last_end = time.monotonic()
                self._record(started, ok=frame is not None and frame[2] == 0)

    def _record(self, started: float, *, ok: bool) -> None:
        now = time.monotonic()
        self._recent.append((now, now - started))
        if not ok:
            self._refused.append(now)

    @property
    def stats(self) -> RequestStats:
        """The request counters of the last minute and the last hour."""
        now = time.monotonic()
        while self._recent and now - self._recent[0][0] > 60:
            self._recent.popleft()
        while self._refused and now - self._refused[0] > 3600:
            self._refused.popleft()
        count = len(self._recent)
        average = sum(seconds for _, seconds in self._recent) / count * 1000 if count else None
        rounded = round(average, 1) if average is not None else None
        return RequestStats(count, rounded, len(self._refused))

    async def read(
        self, devtype: int, port: int, card: int, addr: int, length: int
    ) -> bytes | None:
        """Read a register block. Returns None when the device has no answer."""
        frame = await self._transact(
            lambda serial: build_read(serial, devtype, port, card, addr, length)
        )
        if frame is None or frame[2] != 0:
            return None
        size = struct.unpack("<H", frame[16:18])[0]
        return frame[18 : 18 + size]

    async def read_twice(
        self, devtype: int, port: int, card: int, addr: int, length: int
    ) -> bytes | None:
        """Read a register block, asking once more if the first try gets no answer.

        For registers that must be there (control state): a reply lost now and then would
        otherwise show the input selection as unknown until the next read.
        """
        data = await self.read(devtype, port, card, addr, length)
        if data is None:
            data = await self.read(devtype, port, card, addr, length)
        return data

    async def write(
        self,
        devtype: int,
        port: int,
        card: int,
        addr: int,
        data: bytes,
        dst: int = DST_SENDER,
    ) -> None:
        """Write a register block. Raises NovaError unless the device acknowledges it."""
        frame = await self._transact(
            lambda serial: build_write(serial, devtype, port, card, addr, data, dst)
        )
        if frame is None:
            raise NovaError(f"No acknowledgement writing 0x{addr:08X}")
        if frame[2] != 0:
            raise NovaError(f"The controller refused the write to 0x{addr:08X} (code {frame[2]})")

    async def set_display_mode(self, mode: str) -> None:
        """Show the live picture, freeze it or go black (a key of DISPLAY_MODES)."""
        await self.write(DEV_SENDER, 0, 0, ADDR_VIDEO_DISPLAY_MODE, bytes([DISPLAY_MODES[mode]]))

    async def set_ftb_time(self, seconds: float) -> None:
        """Set how long the fade to black lasts (FTB_MIN to FTB_MAX seconds)."""
        if not FTB_MIN <= seconds <= FTB_MAX:
            raise ValueError(f"FTB time must be {FTB_MIN}-{FTB_MAX} seconds")
        steps = round(seconds / FTB_UNIT)
        await self.write(DEV_SENDER, 0, 0, ADDR_VIDEO_FTB_TIME, struct.pack("<H", steps))

    async def set_layer_source(
        self, layer: int, source: int, index: int, priority: int | None = None
    ) -> None:
        """Show another input in one layer.

        ``source`` is a signal id and ``index`` its position in the input table. The
        layer's priority is written back unchanged (read from the controller unless given).
        """
        if not 0 <= layer < MAX_WINDOWS:
            raise ValueError("no such layer")
        addr = ADDR_VIDEO_WINDOWS + WINDOW_HEADER + WINDOW_RECORD * layer + 2
        if priority is None:
            current = await self.read(DEV_SENDER, 0, 0, addr + 1, 1)
            if not current:
                raise NovaError("Could not read the layer before changing it")
            priority = current[0]
        await self.write(DEV_SENDER, 0, 0, addr, bytes([index, priority, source]))

    async def set_brightness(self, value: int) -> None:
        """Set the brightness (0-255) of every receiving card at once."""
        if not 0 <= value <= 255:
            raise ValueError("brightness must be 0-255")
        await self.write(
            DEV_RECEIVER,
            PORT_ALL,
            CARD_ALL,
            ADDR_CARD_BRIGHTNESS,
            bytes([value]),
            dst=DST_BROADCAST,
        )

    async def read_control(
        self, layout: dict[int, int], inputs: list[InputSignal] | None = None
    ) -> ControlState:
        """Read back the control registers. Registers that don't answer stay None."""

        async def byte(devtype: int, port: int, card: int, addr: int) -> int | None:
            data = await self.read_twice(devtype, port, card, addr, 1)
            return data[0] if data else None

        state = ControlState(display_mode=await byte(DEV_SENDER, 0, 0, ADDR_VIDEO_DISPLAY_MODE))
        ftb = await self.read_twice(DEV_SENDER, 0, 0, ADDR_VIDEO_FTB_TIME, 2)
        if ftb is not None and len(ftb) == 2:
            state.ftb_time = struct.unpack("<H", ftb)[0]
        if layout:
            state.brightness = await byte(DEV_RECEIVER, min(layout), 0, ADDR_CARD_BRIGHTNESS)
        if inputs is None:
            inputs = await self.read_input_signals()
        state.inputs = [item.signal for item in inputs]
        state.layers = await self.read_layers()
        return state

    async def read_input_signals(self) -> list[InputSignal]:
        """Read the inputs of the controller, in table order. Empty if it has no such table."""
        data = await self.read_twice(DEV_SENDER, 0, 0, ADDR_VIDEO_INPUT_TABLE, 8 * INPUT_RECORD)
        if not data:
            return []
        return [
            decode_input_signal(data[i : i + INPUT_RECORD])
            for i in range(0, len(data) - INPUT_RECORD + 1, INPUT_RECORD)
            if data[i]
        ]

    async def read_monitor_resolution(self) -> OutputResolution | None:
        """Read the monitor output resolution, or None if the controller has none."""
        data = await self.read(DEV_SENDER, 0, 0, ADDR_VIDEO_MONITOR, 7)
        return decode_monitor_resolution(data) if data else None

    async def read_illuminance(self) -> Illuminance | None:
        """Read the light sensor of the controller (None if it has no such register)."""
        data = await self.read(DEV_SENDER, 0, 0, ADDR_SENDER_LUX, 2)
        return decode_illuminance(data) if data else None

    async def read_output_resolution(self) -> OutputResolution | None:
        """Read the output resolution, or None if the controller has no such register."""
        data = await self.read(DEV_SENDER, 0, 0, ADDR_VIDEO_OUTPUT, 9)
        return decode_output_resolution(data) if data else None

    async def read_layers(self) -> list[Layer]:
        """Read the windows of the current picture."""
        header = await self.read_twice(DEV_SENDER, 0, 0, ADDR_VIDEO_WINDOWS, 1)
        if not header:
            return []
        count = min(header[0], MAX_WINDOWS)
        data = await self.read_twice(
            DEV_SENDER, 0, 0, ADDR_VIDEO_WINDOWS + WINDOW_HEADER, count * WINDOW_RECORD
        )
        if not data or len(data) < count * WINDOW_RECORD:
            return []
        records = (data[i * WINDOW_RECORD : (i + 1) * WINDOW_RECORD] for i in range(count))
        return [Layer(bool(r[0]), r[3], r[4], r[2]) for r in records]

    async def read_model_id(self) -> int:
        """Read the controller's model id."""
        data = await self.read(DEV_SENDER, 0, 0, ADDR_MODEL_ID, 2)
        if data is None or len(data) < 2:
            raise NovaError("The controller did not answer the model id request")
        return int.from_bytes(data[:2], "little")

    async def _count_cards(self, port: int, start: int = 0) -> int:
        """Return the index after the last card of an unbroken run that answers on ``port``."""
        count = start
        while count < MAX_CARDS_PER_PORT:
            if not await self.read(DEV_RECEIVER, port, count, ADDR_MODEL_ID, 2):
                break
            count += 1
        return count

    async def discover(self) -> dict[int, int]:
        """Return {output port: number of receiving cards} by probing each index.

        Backup outputs are not listed: they belong to their main output. If a cable is
        broken, the cards after the break only answer on the backup output, so the count
        goes on there. That keeps the layout right even when a scan runs during a fault.
        """
        table = await self.read(DEV_SENDER, 0, 0, ADDR_SENDER_BACKUP_TABLE, 64)
        pairs = decode_redundancy(table or b"")
        backup_of = dict(pairs)
        backups = set(backup_of.values())
        layout: dict[int, int] = {}
        for port in range(MAX_PORTS):
            if port in backups:
                continue
            count = await self._count_cards(port)
            if port in backup_of:
                count = await self._count_cards(backup_of[port], count)
            if count:
                layout[port] = count
        return layout

    async def read_card(self, port: int, index: int) -> CardStatus:
        """Read the monitoring block of one receiving card."""
        data = await self.read(
            DEV_RECEIVER, port, index, ADDR_SCANNER_ALL_MONITOR, LEN_SCANNER_ALL_MONITOR
        )
        if not data or len(data) < 27:
            return CardStatus(port=port, index=index, online=False)
        return decode_monitor(port, index, data)

    async def _read_card_any_path(
        self, port: int, index: int, backup: int | None, retries: list[int]
    ) -> CardStatus:
        """Read a card on its main output, or on the backup output if the cable is broken.

        With a break, the cards behind it answer only on the backup output, under the same
        index. An unanswered request takes about half a second, so a card that was on the
        backup last time is asked there first. A card that answers nowhere is asked once more
        (a busy controller ignores a request now and then, which would flash the card as
        offline for a whole update); ``retries`` limits how many second tries one poll spends.
        """
        key = (port, index)
        # After the first card behind a break, the ones after it are behind it too.
        prefer_backup = key in self._on_backup or port in self._break_ports
        for attempt in range(2):
            order = [(port, False)]
            if backup is not None:
                order.insert(0 if prefer_backup else 1, (backup, True))
            for output, via_backup in order:
                card = await self.read_card(output, index)
                if card.online:
                    if via_backup:
                        self._on_backup.add(key)
                        self._break_ports.add(port)
                    else:
                        self._on_backup.discard(key)
                    return replace(card, port=port, via_backup=via_backup)
            if attempt == 0:
                if retries[0] <= 0:
                    break
                retries[0] -= 1
        self._on_backup.discard(key)
        return CardStatus(port=port, index=index, online=False)

    async def read_bit_errors(self, output: int, index: int, clear: bool = True) -> int | None:
        """Read one card's bit error count, then clear it as NovaLCT does.

        ``output`` is the output the card answers on (its backup output behind a broken
        cable). Returns None when the card gives no count. The counter is cleared only after
        a good read, so errors are never lost without being counted.
        """
        count = decode_bit_errors(
            await self.read(
                DEV_RECEIVER, output, index, ADDR_SCANNER_BIT_ERRORS, LEN_SCANNER_BIT_ERRORS
            )
        )
        if count is not None and clear:
            try:
                await self.write(
                    DEV_RECEIVER, output, index, ADDR_SCANNER_BIT_ERRORS_CLEAR, BIT_ERRORS_CLEAR
                )
            except NovaError:
                if self._writer is None:
                    raise  # the connection dropped, not just this card
        return count

    async def clear_bit_errors(self) -> None:
        """Clear the bit error counter of every receiving card at once."""
        await self.write(
            DEV_RECEIVER,
            PORT_ALL,
            CARD_ALL,
            ADDR_SCANNER_BIT_ERRORS_CLEAR,
            BIT_ERRORS_CLEAR,
            dst=DST_BROADCAST,
        )

    def answering_output(self, port: int, index: int) -> int:
        """The output a card answered on in the last poll: its backup output behind a break."""
        if (port, index) in self._on_backup and port in self._backup_of:
            return self._backup_of[port]
        return port

    async def read_cards_beyond_layout(self, layout: dict[int, int]) -> dict[int, int]:
        """Return {output: number of cards} that answer after the last expected card.

        The expected layout is what a scan found. If a cable was broken at that moment, the
        cards behind the break were missed, and they keep being missed (not read, not on
        the map) until the outputs are scanned again. Cards behind a break answer on the
        backup output, so both are asked.
        """
        extra: dict[int, int] = {}
        for port, count in layout.items():
            end = await self._count_cards(port, count)
            backup = self._backup_of.get(port)
            if backup is not None:
                end = max(end, await self._count_cards(backup, count))
            if end > count:
                extra[port] = end - count
        return extra

    async def _read_card_size(self, port: int, index: int) -> bytes | None:
        """Read the size of the area a card drives, on the output the card answers on."""
        backup = self._backup_of.get(port)
        outputs = [port] if backup is None else [port, backup]
        if (port, index) in self._on_backup:
            outputs.reverse()  # a card behind a break answers only on the backup
        for output in outputs:
            size = await self.read(DEV_RECEIVER, output, index, ADDR_SCANNER_SIZE, 4)
            if size:
                return size
        return None

    async def read_geometry(self, layout: dict[int, int]) -> ScreenGeometry | None:
        """Read where each output and card sits on the screen.

        Returns None if the controller doesn't expose a usable mapping.
        """
        ports: dict[int, Rect] = {}
        area = await self.read(
            DEV_SENDER, 0, 0, ADDR_SENDER_PORT_AREA, PORT_AREA_STRIDE * (max(layout) + 1)
        )
        for port in layout:
            off = port * PORT_AREA_STRIDE
            if area is None or off + 8 > len(area):
                return None
            w, h, x, y = struct.unpack("<HHHH", area[off : off + 8])
            if not w or not h or w == 0xFFFF:
                return None
            ports[port] = Rect(x, y, w, h)
        cards: dict[tuple[int, int], Rect] = {}
        for port, count in layout.items():
            table = await self.read(
                DEV_SENDER,
                0,
                0,
                ADDR_SENDER_CARD_POSITION + port * CARD_POSITION_STRIDE,
                count * 4,
            )
            if table is None or len(table) < count * 4:
                return None
            for index in range(count):
                cx, cy = struct.unpack("<HH", table[index * 4 : index * 4 + 4])
                size = await self._read_card_size(port, index)
                w, h = struct.unpack("<HH", size) if size and len(size) == 4 else (0, 0)
                if not w or not h or w == 0xFFFF:
                    w = h = 0  # card offline right now; sized from its neighbours below
                origin = ports[port]
                cards[(port, index)] = Rect(origin.x + cx, origin.y + cy, w, h)
        known = [r for r in cards.values() if r.width]
        if not known:
            return None
        for rect in cards.values():
            if not rect.width:
                rect.width, rect.height = known[0].width, known[0].height
        width = max(r.x + r.width for r in [*ports.values(), *cards.values()])
        height = max(r.y + r.height for r in [*ports.values(), *cards.values()])
        return ScreenGeometry(width, height, ports, cards)

    async def poll(self, layout: dict[int, int], control: bool = False) -> ControllerStatus:
        """Read the controller, its redundancy state and every expected card.

        With ``control`` it also reads back the control registers.
        """
        status = ControllerStatus(model_id=await self.read_model_id())
        table = await self.read(DEV_SENDER, 0, 0, ADDR_SENDER_BACKUP_TABLE, 64)
        status.redundancy = decode_redundancy(table or b"")
        state = await self.read(DEV_SENDER, 0, 0, ADDR_SENDER_REDUNDANT_STATE, 8) or b""
        for main, _backup in status.redundancy:
            if main < len(state):
                status.redundant_state[main] = state[main]
        backup_of = self._backup_of = dict(status.redundancy)
        self._break_ports = set()
        retries = [CARD_RETRIES_PER_POLL]
        for port, count in layout.items():
            backup = backup_of.get(port)
            for index in range(count):
                card = await self._read_card_any_path(port, index, backup, retries)
                if card.via_backup:
                    status.cards_on_backup[port] = status.cards_on_backup.get(port, 0) + 1
                status.cards[(port, index)] = card
        for main, _backup in status.redundancy:
            status.backup_port_responding[main] = status.cards_on_backup.get(main, 0) > 0
        status.module_flag_baseline = module_flag_baseline(status.cards.values())
        status.input_signals = await self.read_input_signals()
        status.output_resolution = await self.read_output_resolution()
        status.monitor_resolution = await self.read_monitor_resolution()
        status.illuminance = await self.read_illuminance()
        if control:
            status.control = await self.read_control(layout, status.input_signals)
        return status


@dataclass(frozen=True)
class FoundController:
    """A controller that answered the discovery broadcast."""

    host: str
    mode: str | None = None  # "App" while the controller runs its normal program
    version: str | None = None


def decode_discovery_reply(data: bytes, host: str) -> FoundController | None:
    """Decode one answer to the discovery broadcast, or None if it isn't one."""
    if not data.startswith(DISCOVERY_REPLY):
        return None
    text = data[len(DISCOVERY_REPLY) :].decode("ascii", errors="ignore")
    mode, _, version = text.partition(",")
    return FoundController(host, mode.strip() or None, version.strip() or None)


async def discover_controllers(
    broadcast_addresses: Iterable[str],
    timeout: float = 2.0,
    port: int = DISCOVERY_PORT,
) -> list[FoundController]:
    """Broadcast the discovery request and return the controllers that answer.

    Only sends the request and listens; it never writes to a controller.
    """
    found: dict[str, FoundController] = {}

    class Listener(asyncio.DatagramProtocol):
        def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
            if controller := decode_discovery_reply(data, addr[0]):
                found.setdefault(controller.host, controller)

    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(
        Listener, local_addr=("0.0.0.0", 0), allow_broadcast=True
    )
    try:
        for address in broadcast_addresses:
            try:
                transport.sendto(DISCOVERY_REQUEST, (address, port))
            except OSError:
                continue  # an interface that can't broadcast must not stop the others
        await asyncio.sleep(timeout)
    finally:
        transport.close()
    return list(found.values())
