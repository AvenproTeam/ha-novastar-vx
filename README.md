<p align="center">
  <img src="custom_components/novastar_vx/brand/icon.png" alt="NovaStar LED controller" width="96">
</p>

<h1 align="center">NovaStar LED Controller for Home Assistant</h1>

<p align="center">
  <a href="https://hacs.xyz/docs/faq/custom_repositories"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg" alt="HACS Custom"></a>
  <a href="https://github.com/AvenproTeam/ha-novastar-vx/releases"><img src="https://img.shields.io/github/v/release/AvenproTeam/ha-novastar-vx" alt="Release"></a>
  <a href="https://github.com/AvenproTeam/ha-novastar-vx/actions/workflows/validate.yml"><img src="https://github.com/AvenproTeam/ha-novastar-vx/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
  <a href="https://github.com/AvenproTeam/ha-novastar-vx/actions/workflows/tests.yml"><img src="https://github.com/AvenproTeam/ha-novastar-vx/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/AvenproTeam/ha-novastar-vx" alt="License"></a>
</p>

Monitor, and optionally control, an LED video wall driven by a **NovaStar** controller (such as the **VX1000**) from Home Assistant. You can see every receiving card (cabinet) and its temperature and voltage, find out at once when a cabinet stops answering, and know when an output has switched to its backup cable. A live **screen map** shows each cabinet where it physically sits, coloured green, yellow or red, so a technician can walk straight to the faulty one.

Made and maintained by [Avenpro](https://github.com/AvenproTeam) and shared with the community.

<p align="center">
  <img src="assets/screen-map.png" alt="Screen map card: 144 cabinets in their real positions, five shown in yellow, one selected with its details" width="600">
</p>

## Features

- **Set up from the UI.** You only need the controller's IP address. Each Ethernet output and the cards behind it are found automatically.
- **Local, and read-only unless you say otherwise.** It talks straight to the controller over your network, the same way NovaLCT does. No cloud, no account. Out of the box it only reads; the [control entities](#control) (freeze, black, brightness…) don't exist until you turn on **Allow control**.
- **Control (optional).** Freeze the image, go to black, set the brightness and the fade-to-black time, and choose the input of each layer. Tested on a real VX1000: see [Control](#control).
- **Every cabinet monitored.** Temperature, voltage and online status for each receiving card, plus summaries per output and for the whole screen.
- **Instant fault detection.** A cabinet that stops answering (no power, broken data cable, failed card) or overheats raises a problem right away. The attributes name the exact cabinet.
- **Backup awareness.** If your outputs have backups (redundancy), a sensor tells you when an output has switched to its backup path.
- **Live screen map card.** Every cabinet is drawn where it really is on the screen and updates on each poll. Tap one to see its column, row, temperature and voltage. A **back view** mirrors the map for work from behind the screen.
- **Incident history on the map.** A **History** view colours every cabinet that had trouble over the last hour, day, week or month (offline, bit errors, temperature, backup), with how many times, and lists when it happened and for how long. A cabinet that dropped for a minute or had bit errors in one reading doesn't go unnoticed once it looks fine again.
- **Scales to large walls.** Per-card entities can be turned off to keep only the summaries, while the map still shows every cabinet.
- **Translated** into English, Spanish and Catalan.
- **Diagnostics download** for easy troubleshooting.

## Supported devices

| Device | Status |
| --- | --- |
| NovaStar VX1000 (with A8s-X receiving cards) | Tested |
| Other NovaStar senders and all-in-one controllers that NovaLCT reaches over LAN (VX series, MCTRL series, NovaPro…) | Should work, untested |

The integration uses NovaStar's standard register protocol, which NovaLCT uses for every sending card. If you try another model, please [open an issue](https://github.com/AvenproTeam/ha-novastar-vx/issues) and attach the diagnostics file, even if it works. That helps us extend the list.

## Requirements

- Home Assistant **2026.8** or newer.
- The controller on a network Home Assistant can reach, with its **TCP port 5200** open. You can check the controller's IP address on its front panel or in NovaLCT. A fixed IP or DHCP reservation is recommended.
- The screen already configured with NovaLCT (receiving cards mapped to outputs).

## Installation

### With HACS (recommended)

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=AvenproTeam&repository=ha-novastar-vx&category=integration)

Or by hand:

1. In Home Assistant, open **HACS**, then the ⋮ menu → **Custom repositories**.
2. Add `https://github.com/AvenproTeam/ha-novastar-vx` with type **Integration**.
3. Search for **NovaStar LED Controller**, open it and select **Download**.
4. Restart Home Assistant.

### Manual

1. Download the latest release from the [releases page](https://github.com/AvenproTeam/ha-novastar-vx/releases).
2. Copy the `custom_components/novastar_vx` folder into the `custom_components` folder of your Home Assistant configuration (create it if it doesn't exist).
3. Restart Home Assistant.

## Adding a controller

[![Add the integration to your Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=novastar_vx)

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **NovaStar LED Controller**.
3. Pick your controller from the list of those found on the network, or type its IP address (for example when it is on another network, through a VPN). Leave the port at 5200 unless you changed it.

Home Assistant then scans every output for receiving cards, which takes a few seconds. **The cards it finds become the expected layout**, so add the controller while the whole screen is powered and working. Any expected card that later stops answering is reported as a problem.

The scan uses the same broadcast V-Can uses, so it finds controllers on the networks Home Assistant is connected to. Once one controller is added, Home Assistant also checks every 15 minutes for other controllers and offers them under **Discovered**.

You get one device for the controller and one device per Ethernet output.

### Options

| Where | What |
| --- | --- |
| **Configure** on the integration entry | Update interval (10–3600 s, default 60 s, what NovaLCT does). Quick refresh (2–60 s, default 15 s): how often the controls, resolutions and light sensor are read. Pause between requests (0–1000 ms, default 100 ms). Card temperature alarm (default 70 °C). Whether to create entities for every card. **Allow control**: creates the [control entities](#control) (off by default). **Bit error detection** and its interval (1–30 min, default 5): see [Bit errors](#bit-errors) (off by default). **Scan the outputs again**: use after adding, removing or re-cabling cabinets (cards that answer beyond the expected layout are also added by themselves, see [What "running on backup" means](#what-running-on-backup-means)). |
| **Reconfigure** on the integration entry | Change the controller's address. The outputs are scanned again. |

## Entities

### Controller device

| Entity | Type | Notes |
| --- | --- | --- |
| Screen problem | Binary sensor (problem) | On when any cabinet is offline or over the temperature alarm, or any output runs on backup. Attributes `cards` and `outputs_on_backup` say which. |
| Cards online | Sensor | Attributes: `expected` and `offline_cards`. |
| Highest card temperature | Sensor (°C) | Attribute `card` names the hottest cabinet. |
| Lowest card voltage | Sensor (V) | Attribute `card` names the cabinet. |
| Cards with module flag | Sensor | See [Module flag](#module-flag). |
| Output resolution | Sensor | The resolution the controller outputs, which is the size of the LED screen (for example `2048x1152`). Attributes `width`, `height` and `refresh_rate` (Hz). |
| Monitor output resolution | Sensor | The resolution of the controller's monitor (HDMI) output, for example `1920x1080`. Same attributes as the output resolution. |
| Input *name* resolution | Sensor (one per input) | The resolution of the signal on that input, for example `1920x1080`. It is unknown while the input has no signal; the attribute `signal` says which. Other attributes: `width`, `height`, `refresh_rate`. |
| Connection | Binary sensor (diagnostic) | Whether the last poll reached the controller. |
| Pause monitoring | Switch | While on, the integration sends **nothing** to the controller. Turn it on before working with NovaLCT (calibration, for example) so the controller only talks to NovaLCT. It is off again after a restart. It does not need control to be turned on. |
| Ambient light | Sensor (lx) | The reading of the light sensor plugged into the controller (the VX1000 Pro has a port for it). Unknown while there is no reading. Read only. |
| Bit errors | Sensor | Only with bit error detection on. Errors of all cards since the previous reading. Attributes `cards` (the cards with errors), `since`, `read_at` and `full`. |
| Clear bit errors | Button (diagnostic) | Only with bit error detection on. Clears every card's counter, as NovaLCT's Clear button does. |
| Requests per minute, Response time, Refused requests (last hour) | Sensors (diagnostic) | How much the integration asks the controller and how it answers, to compare with any problem on the screen. Refused includes cards that don't answer on their main output because of a cable break. |

### Output device (one per Ethernet output)

| Entity | Type | Notes |
| --- | --- | --- |
| Running on backup | Binary sensor (problem) | Only for outputs that have a backup configured. |
| Card problem | Binary sensor (problem) | Any cabinet on this output offline or too hot. |
| Cards online, Highest card temperature, Lowest card voltage | Sensor | Like the controller ones, for this output only. |
| Bit errors | Sensor | Only with bit error detection on. Like the controller one, for this output only. |
| Card *N* temperature / voltage / problem | Sensor / binary sensor | One set per receiving card, numbered in chain order from the output. Can be turned off in the options. |
| Card *N* bit errors | Sensor | Only with bit error detection on, and with the card entities. |

Cabinets are named **P*output*-*card*** in attributes and on the map, for example `P2-014` is the 14th card in the chain on output 2.

## Screen map card

The card is included with the integration and loads automatically. You don't need to add a resource. Add it to any dashboard:

```yaml
type: custom:novastar-screen-card
```

Or pick **NovaStar screen map** in the card picker; it has a visual editor. In a **Sections** view it takes the full width by default (change it in the card's **Layout** tab). In the classic **Masonry** view cards are limited to one column, so use a **Panel** view there to give the map the whole screen.

| Option | Default | What it does |
| --- | --- | --- |
| `entry_id` | first controller | Which controller to show, if you have several. |
| `title` | controller name | Card title. |
| `view` | `front` | `back` mirrors the map left-to-right, as seen from behind the screen. You can also switch with the button on the card. |
| `hide_labels` | `false` | Hide cabinet names and temperatures on the map (useful on small screens). |
| `mode` | `live` | `history` opens the card on the incident history. You can also switch with the **Live / History** buttons. |
| `history_hours` | `24` | Period the history view opens on: `1`, `6`, `24`, `168` (7 days) or `720` (30 days). |

**Colours**

| Colour | Meaning |
| --- | --- |
| 🟩 Green | Answering and within limits. |
| 🟨 Yellow | Worth a look: within 10 °C of the temperature alarm, or the module flag differs from most cards. |
| 🟥 Red, blinking | Offline (not answering) or over the temperature alarm. |
| Hatched, purple border | That cabinet is fed through the backup output. It keeps its colour, so a hot or offline cabinet still shows. |
| ✕ between two cabinets | The cut point: the cable between the last cabinet that answers on the main output and the first one that answers on the backup. That is the cable to check. |
| **B** badge on a cabinet | Where the backup signal enters, at the end of the chain. |

Tap a cabinet that runs on backup and the details say which backup output feeds it and which two cabinets the cable to check lies between. If a whole output runs on backup, the main cable of that output is the one to check.

**History view**

The live map only shows the last poll: a cabinet that lost power for a minute, or had bit errors in one reading, is green again at the next one. The **History** button shows instead every cabinet that had an incident in the chosen period (last hour, 6 h, 24 h, 7 or 30 days), coloured by the worst one (red: offline or over the temperature alarm; yellow: bit errors, high temperature, module flag; purple: on backup) with a badge counting them. Cabinets without incidents are dimmed.

- Below the map, **Latest incidents** lists them newest first. Incidents of the same kind that started and ended together, such as a power cut that took out a row, are one line ("29 cabinets · Not answering · 1 min 40 s"); tap it to outline those cabinets on the map.
- Tap a cabinet to see each of its incidents: when it started and how long it lasted, and the number of bit errors.
- The filter picks one kind: not answering, bit errors, temperature or backup. **All incidents** leaves out backup, since an output can run on backup for days.
- The integration keeps the history itself, in Home Assistant's storage (`.storage/novastar_vx.incidents.<entry id>`), for 30 days, across restarts, and it works with per-card entities turned off. It is small: about 200 bytes per incident in memory and 60 in the file, at most 5000 incidents (about 1 MB and 300 KB); the file is written only when something changes.
- The first time it runs it fills itself in from the recorder, so problems from before you installed it show up too, as far back as the recorder keeps them (10 days by default). It reads the screen-wide *Screen problem*, *Bit errors* and *Running on backup* entities, so those need to be recorded.
- While the controller doesn't answer, nothing is recorded for its cabinets. Admins can clear the history with **Clear history**.

The texts of the card follow the language of Home Assistant (English, Spanish and Catalan).

Cabinet positions come from the screen configuration stored in the controller (made with NovaLCT). If the controller doesn't report them, the card falls back to one row per output in chain order and tells you so.

## Control

> The registers come from NovaStar's own V-Can software (its VX1000 description and protocol library) and were each tested on a real VX1000 by writing a value and reading it back. Other models may differ.

Control is **off by default**, so a freshly updated installation still never writes anything. To use it, open **Configure** on the integration entry and turn on **Allow control**. The entities below then appear on the controller device. Turn it off again and they are removed.

| Entity | Type | What it does |
| --- | --- | --- |
| Display mode | Select | `normal` (live picture), `freeze` (holds the last picture) or `black`. |
| Freeze image, Black out | Switch | Shortcuts for the display mode, handy for dashboards and automations. Turning one off returns to normal, but only if the screen is still in that mode. |
| Layer N input | Select (one per layer) | The input shown in each layer of the current picture: HDMI 1/2, DVI (HDMI 1.4) 1–4, SDI, fibre, DVI mosaic… The list comes from the controller. A layer that is switched off in V-Can still shows its input; the `enabled` attribute says whether it is on. |
| Brightness | Number (0–100 %) | Sets every receiving card at once. The value shown is read from the first card. |
| Fade to black time | Number (0.5–2 s) | How long the fade to black lasts, in steps of 0.02 s. |

Freeze and black act on the PGM output, the same as the Freeze and Black buttons in V-Can.

Each entity shows the value read back from the controller, so changes made from the front panel, V-Can or NovaLCT show up too. A light **quick refresh** reads just the controls, resolutions and light sensor every 15 seconds (see the options), without waiting for the full update that reads every card. After you send a command the entity updates at once, and the next poll corrects it if the controller didn't apply it. The **raw** attribute of the display mode shows the register value (3 normal, 4 frozen, 5 black), which helps when checking another model.

```yaml
action: select.select_option
target:
  entity_id: select.novastar_vx1000_display_mode
data:
  option: freeze
```

```yaml
action: switch.turn_on
target:
  entity_id: switch.novastar_vx1000_black_out
```

### What isn't available

The transition (cut / fade) effect and time, presets, and layer position, size or on/off aren't offered. They are tied to your show configuration, so they only get added once they have been checked against what V-Can sends. If you need one, open an [issue](https://github.com/AvenproTeam/ha-novastar-vx/issues); the [V-Can proxy](CONTRIBUTING.md#capturing-what-v-can-sends) makes that capture easy.

## How it works, and what to expect

NovaStar controllers have no official public API. NovaLCT talks to them over TCP port 5200 using a binary register protocol, and this integration sends the same requests: reads for monitoring, and writes only for the optional [control](#control) entities. Each poll reads:

- the controller's model and its backup (redundancy) table, and the redundancy state,
- the output and monitor resolutions and the input table (which inputs have a signal, and its resolution),
- the monitoring block of every expected receiving card (temperature, voltage, status),
- every 10 minutes, the screen layout (where each output and cabinet sits),
- with control allowed, the display mode, brightness and fade-to-black time registers, the input table and the layers.

### How much it asks the controller

The controller answers one request at a time, and each card read is passed on to the cabinets. So the integration paces itself, as NovaLCT does:

- the full update (every card, about 155 requests on a 144-card screen) runs every **60 s**, the same as NovaLCT's monitoring;
- between two requests there is a **pause of 100 ms** (set it in the options), so the controller is never kept busy by one long burst while NovaLCT waits;
- the quick refresh is about ten small requests every 15 s.

That is around 3 requests per second on average. The three diagnostic sensors show the real figures. **Before calibrating or doing other heavy work in NovaLCT, turn on *Pause monitoring*** (or disable the integration): the controller then only talks to NovaLCT. A calibration that is slow to answer while the integration is polling is the first thing to rule out.

### What "running on backup" means

When the controller has a backup table (outputs paired as main → backup in NovaLCT), each Ethernet output is a loop that can be fed from either end. If a cable breaks, the cards after the break stop answering on the main output and answer on the backup output instead, under the same card number.

Every poll, a card that doesn't answer on its main output is also asked on the backup output. If it answers there, it counts as online and the output's **Running on backup** sensor turns on. Its attribute `cards_on_backup` lists those cards (for example `P3-026` to `P3-036`). The attributes `break_after_card` and `break_before_card` name the two cabinets the cable to check lies between (`P3-025` and `P3-026`), `backup_entry_card` the cabinet where the backup signal enters (`P3-036`), and `backup_runs` every run of cabinets on backup. They can go into a notification, for example `{{ state_attr('binary_sensor.…_running_on_backup', 'break_after_card') }}`. The sensor also turns on if the controller's own redundancy state reports an error.

If more cards answer than the expected layout includes (for example because the outputs were scanned while a cable was broken, so the cards behind the break were missed), Home Assistant shows a notice under **Repairs** and, if they are still answering ten minutes later, adds them to the layout by itself. The layout only grows this way; a card that stops answering stays expected and is reported as offline.

This was checked on a real VX1000 with three outputs running on backup. The controller's redundancy state register did not change in that situation, so the cards are what the detection relies on. If a card doesn't answer on either output, it is reported as offline.

### Bit errors

Each receiving card counts the corrupt packets that reach it on its input cable. A cable or connector that is wet, rusty or loose can let enough through that the output never falls back to its backup, while the picture flickers or goes black now and then. That doesn't show up as an offline card, but it does show up here.

With **Bit error detection** on, every interval the integration reads each card's counter and clears it, the way NovaLCT's bit error detection does (register `0x0200014A`, cleared by writing `0x05` to `0x01000076`). Each reading is the number of errors since the previous one. The first card with errors along an output points at the cable or connector just before it; behind a break, on the backup output, the signal comes in from the other end. A card with errors is shown yellow on the screen map. A value of 65535 means the counter was full: at least that many.

Some things to know:

- When the integration starts, it clears every counter and shows nothing until the first interval has passed. The counters had often been filling up for years (NovaLCT showed 65535 on most cards of a real screen); that number says nothing about when the errors happened.
- Clearing is a write to the receiving cards, which is why it is off by default. It doesn't change the picture.
- NovaLCT uses the same counters and clears them when it reads them. While both read, each one sees only the errors since the other's last reading. Use **Pause monitoring** while working in NovaLCT.
- A few errors right after powering the screen or plugging in a cable are normal.
- Cards that didn't answer the last update are skipped.

### Module flag

Each receiving card reports a 16-byte block that NovaStar calls the row/line information of the module status. Its last byte is the **module flag**. Nobody has documented what it means, and the rest of the block looks like configuration (data group order, a 0..F table) rather than a health report.

On a real VX1000 **every card reports the same value**: `0xFF` at one time and `0x00` at another, with no fault anywhere. So the integration doesn't compare it with a fixed value. It looks at what most cards of the screen report (the attribute `usual_flag` of **Cards with module flag**) and highlights a card only when it differs from that. A cabinet highlighted this way is the odd one out, which is worth a look in NovaLCT, but it isn't treated as a fault. If all cards agree, nothing is highlighted.

### What it can't see

Without NovaStar monitoring cards or smart modules, the controller doesn't report individual LED module health (flat cables, pixels, module temperature). The receiving card's own temperature and voltage and its online status are what's available. A dead module behind a live receiving card won't show up.

## Examples

### Notify when a cabinet fails

```yaml
automation:
  - alias: "LED screen: cabinet problem"
    triggers:
      - trigger: state
        entity_id: binary_sensor.novastar_vx1000_screen_problem
        to: "on"
    actions:
      - action: notify.notify
        data:
          title: "LED screen"
          message: >
            Cabinets: {{ state_attr('binary_sensor.novastar_vx1000_screen_problem', 'cards') }}.
            Outputs on backup: {{ state_attr('binary_sensor.novastar_vx1000_screen_problem', 'outputs_on_backup') }}.
```

### Warn when the screen runs hot

```yaml
automation:
  - alias: "LED screen: running hot"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.novastar_vx1000_highest_card_temperature
        above: 60
        for: "00:05:00"
    actions:
      - action: notify.notify
        data:
          message: >
            Cabinet {{ state_attr('sensor.novastar_vx1000_highest_card_temperature', 'card') }}
            is at {{ states('sensor.novastar_vx1000_highest_card_temperature') }} °C.
```

Entity IDs depend on the device name. Check the real IDs on the device page.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| "Can't reach a NovaStar controller" | Is port 5200 reachable from Home Assistant? Try `nc -vz <ip> 5200`. Check the controller's IP address and that no firewall or VLAN is in between. |
| "No receiving cards answered" | Is the screen powered and configured? Do the cards show up in NovaLCT? |
| A card shows offline but the cabinet looks fine | Its data or power may be intermittent. Or the layout changed: run **Scan the outputs again** from the options. |
| The map shows rows instead of the real layout | The controller didn't return cabinet positions. Please open an issue with the diagnostics file. |
| Temperatures read 0.5 °C steps | That's the controller's resolution. |

To see what the integration does, add this to `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.novastar_vx: debug
```

When you report a problem, please attach the file from **Download diagnostics** on the controller's device page. It holds the layout, the redundancy state and raw monitoring bytes. The IP address is redacted.

## Contributing

Bug reports, captures from other controller models, translations and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

The register addresses come from [sarakusha/novastar](https://github.com/sarakusha/novastar) (MIT), a reverse-engineered NovaStar library. The control commands come from the NovaStar protocol sheets published in that repository's `doc` folder. Many thanks to its author.

The cable cut marker on the screen map uses the *circle-xmark* icon (Regular style) from [Font Awesome Free](https://fontawesome.com) 7.3.1 by Fonticons, Inc., licensed [CC BY 4.0](https://fontawesome.com/license/free).

## Disclaimer

This is a community project. It is not made, endorsed or supported by Xi'an NovaStar Tech Co., Ltd. NovaStar, VX1000, NovaLCT and related names are trademarks of their owner and are used here only to identify the products this integration works with. By default the integration only reads data; the optional control entities change the controller's settings. Test them on your own equipment first. You use it at your own risk.

## License

[MIT](LICENSE) © Avenpro and contributors
