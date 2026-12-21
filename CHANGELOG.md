# Changelog

## 1.8.1 – 2026-12-21

- **New:** the incident history **fills itself in from the recorder** the first time it runs, so problems from before 1.8.0 show up too, as far back as the recorder keeps them (10 days by default, up to the 30 the history keeps). It reads only five screen-wide entities, whose attributes name the cabinets (*Screen problem*, *Bit errors* and each output's *Running on backup*): a few thousand rows for a month, and it works with per-card entities turned off. It runs once; clearing the history doesn't bring it back.
- **Changed:** the history file is written only when something changes (and, while an incident lasts, its "last seen" time every 15 minutes) instead of every minute, which spares the SD card or eMMC of small Home Assistant hosts.
- **Changed:** smaller history: times in whole seconds, rows instead of objects in the file and in the message to the card (about 60 bytes per incident), and cabinet names shared in memory. 5000 incidents, the most it keeps, take about 1 MB of memory and a 300 KB file; a month like the one that led to this feature, about 0.4 MB and 110 KB. The 1.8.0 file is read and converted.

## 1.8.0 – 2026-12-21

- **New:** **incident history** on the screen map. The integration now records every period in which a cabinet was offline, had bit errors, ran hot, had an unusual module flag or ran on backup, with its start and end, and keeps it for 30 days in Home Assistant's storage. The card has a **Live / History** switch: the history view colours each cabinet that had incidents in the last hour, 6 h, 24 h, 7 or 30 days, with a count badge, lists the latest incidents (those that happened together, such as a power cut, on one line), and shows each incident of a tapped cabinet with its time and duration. A filter picks one kind of incident. New card options `mode` and `history_hours`. New websocket commands `novastar_vx/incidents` and `novastar_vx/clear_incidents` (admin).

## 1.7.0 – 2026-12-20

- **New:** **bit error detection** (option, off by default). Every 1–30 minutes (slider, default 5) the integration reads how many corrupt packets each receiving card got on its input cable and clears the counter, as NovaLCT's bit error detection does. It adds a **Bit errors** sensor for the screen, each output and each card, and a **Clear bit errors** button; a card with errors shows yellow on the screen map. Meant for a link that flickers without failing over to the backup. The register and the way NovaLCT clears it were checked by capturing NovaLCT talking to a VX1000 with A8S cards.
- **Changed (developer tool):** `tools/vcan_proxy.py` now also serves NovaLCT. It names each client connection, measures how many requests it sends and how long the controller takes to answer, reports the rates every 30 s, writes a JSON lines file for analysis, and has an observe-only mode (`--block-writes`) that refuses writes instead of sending them on. It has tests.

## 1.6.1 – 2026-12-06

- **Fixed:** the input of each layer (and the display mode, brightness, fade time, resolutions and light reading) no longer turns "unknown" for a few seconds when one reply from the controller is lost. On a real installation the layer inputs went unknown about once every two minutes during working hours, for 13 s each time, while the controller answered in 21 ms on average. A read of the control registers that gets no answer is now asked once more, and if it still fails the last known value is kept for up to 3 updates in a row; after that it shows as unknown, so a controller that really stopped answering is still visible.

## 1.6.0 – 2026-12-02

Gentler on the controller. Reading NovaLCT's own code showed that it reads its monitoring data every 60 s and pauses between the reads of each card, while the integration sent about 155 requests in one burst every 30 s plus a quick refresh every 5 s. A controller that is also being calibrated in NovaLCT answers slowly under that.

- **Changed:** a **pause between requests** (default 100 ms, option "Pause between requests") so a full update is no longer one burst.
- **Changed:** the full update runs every **60 s** by default (was 30 s) and the quick refresh every **15 s** (was 5 s). Entries still on the old defaults are moved to the new ones; values someone chose are kept.
- **New:** the **Pause monitoring** switch: while on, the integration sends nothing to the controller, for working with NovaLCT. It is off again after a restart.
- **New:** diagnostic sensors **Requests per minute**, **Response time** and **Refused requests (last hour)**, to see whether the load matches any problem.
- **New:** the **Ambient light** sensor (lx), the reading of the light sensor plugged into the controller. NovaLCT reads it with a plain read of register `0x0200000F` of the sender; the value is valid when the top bit of the second byte is set, and is that byte (without the top bit) and the first byte, times two. Read only.
- **Changed:** scanning for other controllers no longer opens a connection to a controller that is already added.

## 1.5.1 – 2026-11-29

- The screen map card is calmer: the purple outline around a whole output is gone (the hatched cabinets are enough), the chips of outputs on backup are grey, and the cabinet where the backup signal enters is marked with a "B" badge instead of an arrow, since the direction of the cable can't be drawn from inside the map. The cable cut marker is now the *circle-xmark* icon (Regular style) from Font Awesome Free (CC BY 4.0), also in the legend.

## 1.5.0 – 2026-11-29

- **New:** the screen map card shows which cabinets run on the backup output. They are hatched with a purple border and keep their health colour. A ✕ marks the cut point between the last cabinet that answers on the main output and the first on the backup, which is the cable to check, and an arrow marks the cabinet where the backup signal enters. Tapping a cabinet on backup says which backup output feeds it and between which two cabinets to look. If a whole output runs on backup, it points to the output's main cable.
- **New:** the texts of the screen map card follow the language of Home Assistant (English, Spanish, Catalan).
- **New:** the "Running on backup" sensors have the attributes `break_after_card`, `break_before_card`, `backup_entry_card` and `backup_runs`, to use in notifications.
- The module flag text on the card now says the flag differs from most cards, matching how it is judged.

## 1.4.3 – 2026-11-29

- **Fixed:** an output running on its backup could go unnoticed, and part of it be missing from the screen map. A layout saved while a cable was broken misses the cards behind the break, so they weren't read, and nothing told you to scan the outputs again.
- **New:** the expected layout now extends itself. In the background (every ten minutes) Home Assistant checks whether more cards answer than the layout includes, on the main output or on its backup. The first time it shows a notice under Repairs naming the outputs. If the cards are still answering at the next check, they are added to the layout and the notice goes away. The layout only grows this way: a card that stops answering stays expected, so it is still reported as a problem. "Scan the outputs again" in the options still does it at once. The screen problem sensor lists the cards in `outputs_with_more_cards`.

## 1.4.2 – 2026-11-29

- **Fixed:** in 1.4.1 the screen layout was not read at all during the first ten minutes after a host started, so the screen map fell back to one row per output until then. It is now read on the first update whatever the uptime. This also fixes a failing test on GitHub, which runs on a freshly started machine.

## 1.4.1 – 2026-11-29

- **Fixed:** Home Assistant took a long time to start with this integration. The first update read the position of every card, one request each, and every card behind a broken cable waited half a second for a refusal on its main output first. On a real VX1000 with three outputs on backup, that made the first update about 54 seconds, and every ten minutes one update about 26 seconds long. Now:
  - the screen layout is read in the background, so it no longer holds up startup or the updates;
  - after the first card behind a break, the next ones on that output are asked on the backup output first;
  - the same applies when reading the card sizes for the layout.
  The first update on that unit dropped from about 54 s to about 11 s over a VPN (it is quicker on a local network).
- The quick refresh no longer makes every entity write its state again when nothing changed.

## 1.4.0 – 2026-11-29

- **Fixed:** outputs running on their backup now show as running on backup. Before, only the first card of the backup output was checked, but after a broken cable the backup output answers for the cards behind the break, so it was never noticed (and the controller's redundancy register doesn't change). Now a card that doesn't answer on its main output is asked on the backup output, counts as online when it answers there, and the output's "Running on backup" sensor lists those cards in `cards_on_backup`.
- **Fixed:** scanning the outputs during a cable break (when adding the controller, or with "Scan the outputs again") now counts the cards behind the break too, so the expected layout isn't left short.
- **Fixed:** nearly every cabinet turned yellow with a module flag. The integration expected `0xFF`, but a real VX1000 reports the same value for every card, and today it is `0x00`. The flag is now compared with what most cards report, and only a card that differs is highlighted. "Cards with module flag" shows the usual value in `usual_flag`.
- **Fixed:** a card that ignores one request (a busy controller does this now and then) is asked again before it is reported offline, so single cards no longer flash as faults for one update. A card that was on the backup output last time is asked there first, which keeps the update short when many cards are behind a break.
- **New:** network discovery. The add-controller screen lists the controllers found on the network (the same broadcast V-Can uses) and still accepts any typed address. With one controller added, Home Assistant looks for others every 15 minutes and offers them under "Discovered".

## 1.3.0 – 2026-11-29

- **New:** quick refresh. Display mode, brightness, fade-to-black time, layer inputs and all resolutions are now read every 5 seconds, separately from the full update that reads every card. Changes made in V-Can or on the front panel show up within seconds instead of at the next full update. Set the interval in the options ("Quick refresh", 2–60 s).

## 1.2.0 – 2026-11-29

Control now uses the registers a real VX1000 answers to. In 1.1.x the freeze, black and display-mode controls wrote to registers taken from the VX4S sheet, which the VX1000 ignores.

- **Fixed:** freeze, black out and the display mode select now work on a VX1000. They use the same register as V-Can (3 normal, 4 frozen, 5 black).
- **New:** fade-to-black time (0.5–2 s).
- **New:** sensors for the output resolution (the LED screen size), the monitor output resolution and the resolution of every input. They only read, so they exist without turning on control.
- **New:** the input of each layer (HDMI, DVI, SDI, fibre…), with the same command V-Can sends. The inputs and layers are read from the controller.
- **New:** `tools/vcan_proxy.py`, which lets V-Can control a controller on another network (for example through a VPN) and logs every command it sends.
- Brightness unchanged (already worked).
- **Removed:** input source, picture in picture and front-panel lock. They never worked on a VX1000. The old entities are deleted on update.
- Each register was tested on a real VX1000 by writing and reading back.

## 1.1.2 – 2026-11-28

- Options screen: clearer labels, a description under every option, and "Create control entities" for the control switch.
- Wide NovaStar logo (`logo.png`) added to the brand images.

## 1.1.1 – 2026-11-28

- Fix the structure of the error messages in the translations, so control errors show correctly and Hassfest passes.

## 1.1.0 – 2026-11-28

- **Control** (new, off by default; turn on "Allow control" in the options): input source, display mode (normal / freeze / black) with freeze and black-out switches, brightness (0–100 %), picture in picture and front-panel lock. Commands come from NovaStar's own VX4S protocol sheet and are **untested on a real VX1000**.
- Control entities show the value read back from the controller on each poll. Nothing is written until you use one of them.
- Diagnostics include the raw control register values.
- New icon: the NovaStar logo.

## 1.0.1 – 2026-11-25

- Screen map card: takes the full width by default in Sections views.
- Screen map card: visual editor (controller, title, default view, hide labels).
- Screen map card: `hide_labels` replaces `labels` (the old `labels: false` still works).

## 1.0.0 – 2026-11-25

First release.

- Set up NovaStar controllers from the UI; outputs and receiving cards are found automatically.
- Per card: temperature, voltage and problem (offline / over temperature).
- Per output and for the whole screen: cards online, highest temperature, lowest voltage, problem.
- Running on backup, for outputs with a backup configured.
- Live screen map Lovelace card, loaded automatically: every cabinet in its real position, green / yellow / red, details on tap, front and back view.
- Options: update interval, temperature alarm, per-card entities on/off, rescan outputs. Reconfigure to change the address.
- Diagnostics download.
- English, Spanish and Catalan translations.
