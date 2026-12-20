# Contributing

Thanks for helping! Bug reports, captures from other controllers, translations and pull requests are all welcome.

## Reporting a bug or a new controller model

Open an [issue](https://github.com/AvenproTeam/ha-novastar-vx/issues/new/choose) and include:

- your Home Assistant version and the integration version,
- the controller model and firmware, and the receiving card model (NovaLCT shows both),
- the diagnostics file from the controller's device page (**Download diagnostics**),
- debug logs if you have them (see the README's Troubleshooting section).

**Especially useful:** a diagnostics file captured *while an output is running on backup*, or while a monitoring card or smart module is fitted. Those are the cases we couldn't test.

## Development setup

You need Python 3.13 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements_test.txt
pytest
```

The tests use a small fake controller (`tests/fake_device.py`) that speaks the real protocol on localhost, so you don't need hardware to run them.

To try your changes in a real Home Assistant, copy `custom_components/novastar_vx` into the `custom_components` folder of a test instance and restart it.

## Code layout

| File | What it does |
| --- | --- |
| `protocol.py` | The NovaStar TCP protocol: framing, register addresses, decoding. Standard library only, so you can use it on its own. |
| `coordinator.py` | Polls the controller. |
| `config_flow.py` | Setup, reconfigure and options screens. |
| `entity.py` | Devices and the shared status logic (what counts as a problem or a warning). |
| `sensor.py`, `binary_sensor.py` | Monitoring entities. |
| `select.py`, `switch.py`, `number.py` | Control entities. Created only when "Allow control" is on. |
| `websocket.py` | Feeds the screen map card. |
| `frontend/novastar-screen-card.js` | The screen map card. Plain JavaScript, no build step. |
| `translations/` | UI text. Add a `<language>.json` copied from `en.json` to add a language. |
| `brand/` | Icon shown in Home Assistant. |

## Pull requests

- Keep changes focused; one feature or fix per pull request.
- Add or update tests for what you change.
- Run `ruff check` and `ruff format` before you push.
- If you add a text the user sees, add it to every file in `translations/`.
- **Monitoring must stay read-only.** Only the control entities (`select.py`, `switch.py`, `number.py`) may write, and only when the user turned on "Allow control". Never write from a poll, a setup step or a test against a real device.

## The protocol in short

Requests are sent over TCP port 5200. All multi-byte fields are little endian:

```
55 AA | ack | serial | FE | dst | device type | output | card index (2) | code | 00 | address (4) | length (2) | data | checksum (2)
```

Device type 0 is the sending card, 1 a receiving card. The code is 0 to read and 1 to write; the integration only reads. The checksum is the sum of every byte after `55 AA`, plus `0x5555`, truncated to 16 bits. Replies start with `AA 55` and have the same layout; `ack` is 0 on success. A receiving card index that doesn't exist gets a non-zero `ack`, which is how cards are discovered.

| Register | Device | What |
| --- | --- | --- |
| `0x00000002` | sender / card | Model id (2 bytes) |
| `0x0A000000` | card | Monitoring block (82 bytes): temperature, humidity, voltage, module status, monitoring card data |
| `0x020000B1` | sender | Per output: width, height, x, y (4 × u16) + 1 spare byte |
| `0x03000000 + output × 0x1000` | sender | Per card: x, y (u16) inside the output |
| `0x02000017` | card | Width, height (u16) of the area the card drives |
| `0x02300000` | sender | Backup table: main → backup output pairs |
| `0x02000098` | sender | Redundancy state, one byte per output (bit 7 = valid, low bits 0 = OK) |
| `0x0200014A` | card | Bit errors on the card's input since the last clear: flag byte, then the count (u16, stops at `0xFFFF`) |
| `0x01000076` | card (write) | Write `0x05` to clear the bit error counter; NovaLCT sends it to each card after reading it, and once to every card (broadcast) when its detection starts |

The addresses come from [sarakusha/novastar](https://github.com/sarakusha/novastar), which reverse-engineered NovaLCT's address map.

## Capturing what V-Can or NovaLCT send

To add a command, or to see how heavy a tool is on the controller, the most reliable source is the tool itself. V-Can and NovaLCT find controllers with a UDP broadcast, so if the controller is on another network (a VPN, say) they can't see it. `tools/vcan_proxy.py` makes it visible and logs everything. Run it on a computer that reaches the controller and that the computer running the tool reaches (it can be the same one):

```bash
python3 tools/vcan_proxy.py <controller IP>
```

V-Can or NovaLCT then find a controller at the address of the computer running the proxy. If not, add it by that IP in the tool. Allow incoming connections if the system asks.

- `vcan_proxy.log` has one readable line per request and reply, labelled with the connection (`c1`, `c2`…), and every 30 s the requests per second and the answer times of each connection.
- `vcan_proxy.jsonl` has one JSON object per frame, for analysis.
- `--block-writes` only observes: every write request is answered with a refusal instead of reaching the controller (the connection handshake to `01000000` still goes through; `--allow-write ADDR` lets others through). Some tools may complain about the refused writes; run without it if so.
- `--ignore-local` refuses connections from the computer the proxy runs on. V-Can's own server runs in the background on its computer and polls any controller it finds, which would add traffic to what you are measuring.
- Do one thing at a time, wait a few seconds, and note the time of each action.

V-Can and NovaLCT really change the controller, so use a safe moment. **Don't calibrate through the proxy**: if the proxy or the link drops halfway, the cards could be left half written. Attach the relevant log lines to an issue.
