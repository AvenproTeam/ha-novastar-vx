# Changelog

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
