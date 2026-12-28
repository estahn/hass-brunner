# Brunner Heating for Home Assistant

🇩🇪 [Deutsche Anleitung](https://github.com/estahn/hass-brunner/blob/main/README.de.md)

[![Release](https://img.shields.io/github/v/release/estahn/hass-brunner?style=flat-square)](https://github.com/estahn/hass-brunner/releases/latest)
[![HACS](https://img.shields.io/badge/HACS-custom-41BDF5?style=flat-square)](https://hacs.xyz/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.1%2B-18BCF2?style=flat-square&logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![Validate](https://img.shields.io/github/actions/workflow/status/estahn/hass-brunner/validate.yml?branch=main&style=flat-square&label=validate)](https://github.com/estahn/hass-brunner/actions/workflows/validate.yml)
[![License](https://img.shields.io/github/license/estahn/hass-brunner?style=flat-square)](LICENSE)

Bring your **BRUNNER** heating system into Home Assistant: heat pump, wood
stove, buffer tank, heating circuit, hot water and solar values, read straight
from the Touchdisplay on your local network. No cloud, and no paid
Energiemanager / Smart Home (BSH) Modbus board.

![Brunner Heating for Home Assistant](docs/social-preview.png)

## Features

- **34 entities** from one config entry: temperatures, flow rates, power,
  pressures, COP, energy counters, heat pump status/mode/defrost and stove state.
- **Energy dashboard ready:** the heat pump's electrical consumption as a
  `total_increasing` kWh sensor, protected against OCR spikes.
- **Fully local:** talks to the display's built-in VNC server. Nothing leaves
  your network, and nothing extra needs to be installed on the heating system.
- **Polite to people at the panel:** it only reads while the display shows its
  clock screensaver, and waits if someone is using it.
- **No extra system packages:** the OCR runs on Pillow and numpy, which Home
  Assistant already ships.

## Requirements

- A BRUNNER system with a **Touchdisplay 2.0/3.0** that Home Assistant can reach
  over the network. See [Supported setups](#supported-setups).
- The display's VNC server on port 5900 (enabled by default on the systems
  tested).
- Home Assistant 2024.1 or newer.

## Supported setups

The integration reads values from fixed positions on the display, so it works
where the screens look like the ones it was built from.

| Setup | Status |
| --- | --- |
| BWP 13 green heat pump, EOS wood stove (Kachelofen), BHZ, Solar-PV, one heating circuit; Touchdisplay in German and English | ✅ Tested daily |
| Dark design (Touchdisplay 2.0), BWP 9, no Solar-PV, an oil boiler as second heat source, two heating circuits (the first is read) | 🧪 Built from users' screenshots, not yet confirmed on a real display; heat pump energy values may be missing |
| Other BWP models, other units | ❓ Untested: may work partly or not at all |
| Other display firmware or languages | ❓ Untested: may not work at all |

> [!WARNING]
> The integration taps fixed positions on the display. On another setup, a
> different button can be there, for example the flue gas test. It therefore
> checks each tab and menu icon before tapping it, and leaves the panel alone if
> the tabs aren't the ones it knows. Buttons *inside* a screen aren't checked.
> If your setup isn't the tested one, stay at the panel for the first poll and
> disable the integration if it does something unexpected.

Values that a setup doesn't have, or that sit somewhere else on its screens,
show as *unknown* or wrong. **Help add your setup:**
[take a screenshot](#take-a-screenshot) of each screen and
[open a bug report](https://github.com/estahn/hass-brunner/issues/new?template=bug_report.yml)
with the PNGs and what each screen should read.

## Installation

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=estahn&repository=hass-brunner&category=integration)

Or manually:

1. In Home Assistant, open **Settings → Marketplace** (called **HACS** before
   Home Assistant 2026.11), choose **⋮ → Custom repositories**, and add
   `https://github.com/estahn/hass-brunner` as type *Integration*.
2. Install **Brunner Heating** and restart Home Assistant.
3. Add the integration:

   [![Open your Home Assistant instance and start setting up Brunner Heating.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=brunner)

   or go to **Settings → Devices & services → Add integration → Brunner
   Heating**, and enter the Touchdisplay's IP address.

## Configuration

Set during setup, and changeable later under **Settings → Devices & services →
Brunner Heating → Configure**:

| Option | Default | |
| --- | --- | --- |
| Poll interval | 300 s | How often to read the display. Each read briefly takes over the panel, so keep it slow (minimum 30 s). |
| Save screenshots of every poll | off | For troubleshooting, see [below](#troubleshooting). |
| Number of poll folders to keep | 50 | How many saved polls to keep (about 4 hours at the default interval). |

## Entities

All entities belong to one **Brunner Heating** device. Names follow Home
Assistant's language (English and German so far); entities you already have
keep their IDs. The *Screen* column shows where the value is on the
Touchdisplay, so you can compare.

<details>
<summary><b>Heat pump (BWP)</b>: 11 sensors, 1 binary sensor</summary>

| Entity | Unit | Screen |
| --- | --- | --- |
| Heat pump COP | | BWP → Sensors |
| Heat pump flow rate | l/min | BWP → Sensors |
| Heat pump flow temperature | °C | BWP → Sensors |
| Heat pump return temperature | °C | BWP → Sensors |
| Heat pump air intake temperature | °C | BWP → Sensors |
| Heat pump heating power | kW | BWP → Sensors |
| Heat pump high pressure | bar | BWP → Sensors |
| Heat pump low pressure | bar | BWP → Sensors |
| Heat pump status | text | BWP → Status |
| Heat pump mode | text | BWP → Status |
| Heat pump defrost | text | BWP → Status |
| Heat pump running | on/off | derived from flow and heating power |

</details>

<details>
<summary><b>Energy</b>: 3 sensors</summary>

| Entity | Unit | Screen |
| --- | --- | --- |
| Heat pump energy consumption today | kWh | Heizung → BWP → Wärmeerträge → ▼ |
| Heat pump energy consumption total | kWh | Heizung → BWP → Wärmeerträge → ▼ |
| Heat pump heat produced today | kWh | Heizung → BWP → Wärmeerträge |

</details>

<details>
<summary><b>System overview and buffer</b>: 7 sensors</summary>

| Entity | Unit | Screen |
| --- | --- | --- |
| Outdoor temperature | °C | Heizung → Home |
| Solar PV power | kW | Heizung → Home |
| Fireplace power | kW | Heizung → Home |
| Buffer top temperature | °C | Heizung → Home |
| Buffer middle temperature | °C | Heizung → Home |
| Buffer bottom temperature | °C | Heizung → Home |
| Buffer pressure | bar | Heizung → Home |

</details>

<details>
<summary><b>Heating circuit 1 and hot water</b>: 5 sensors</summary>

| Entity | Unit | Screen |
| --- | --- | --- |
| Heating circuit 1 flow setpoint | °C | Heizung → Heizung → HK 1 |
| Heating circuit 1 flow temperature | °C | Heizung → Heizung → HK 1 |
| Heating circuit 1 return temperature | °C | Heizung → Heizung → HK 1 |
| Heating circuit 1 flow rate | l/min | Heizung → Heizung → HK 1 |
| Hot water setpoint | °C | Heizung → Wasser |

</details>

<details>
<summary><b>Wood stove (EOS)</b>: 6 sensors, 1 binary sensor</summary>

| Entity | Unit | Screen |
| --- | --- | --- |
| Combustion chamber temperature | °C | EOS → Kachelofen |
| Stove power | kW | EOS → Kachelofen |
| Stove yield today | kWh | EOS → Kachelofen |
| Stove state | text | EOS → Kachelofen |
| Stove flow temperature | °C | Heizung → Kamin |
| Stove return temperature | °C | Heizung → Kamin |
| Stove pump | on/off | derived from stove power |

</details>

<details>
<summary><b>Diagnostics</b>: 1 button, 1 image</summary>

| Entity | |
| --- | --- |
| Take screenshot | Saves what the display is showing, see [below](#take-a-screenshot) |
| Screenshot | The last screenshot taken with the button |

</details>

Text sensors (status, mode, defrost, stove state) only recognise states that
have been captured so far; others show as *unknown* until they are added.
[docs/sensor-map.md](docs/sensor-map.md) has every mapped screen and value.

## Energy dashboard

Add **Heat pump energy consumption today** under **Settings → Energy →
Individual devices**. It has 0.1 kWh resolution and resets at midnight. The
lifetime total counts whole kWh only, and **Heat pump heat produced today**
gives you a real daily COP (heat produced ÷ consumption).

One OCR misread could otherwise leave a permanent spike in the statistics, so
readings no real meter can produce (a drop other than the midnight reset, or a
rise faster than 30 kW) are rejected and the previous value is kept.

## How it works

The Touchdisplay runs a VNC server on your local network. BRUNNER's own app and
cloud (`mybrunner.de`) are screen sharing on top of that same VNC: there is no
data API behind them, and no Modbus without the Energiemanager board. So this
integration reads the screen the way you would:

1. connect to the display over VNC (a small pure-Python client),
2. tap through the screens and capture each one, checking each tab and menu icon
   before tapping it,
3. release the panel, then read the numbers at known positions in the captures
   with a bundled digit matcher,
4. publish them as Home Assistant entities.

> [!NOTE]
> Reading the screens takes over the panel for about 30 seconds. It only happens
> while the display shows its clock screensaver. If someone is using the panel,
> the integration waits until the screensaver is back (it learns how long the
> panel takes to time out), and the entities keep their last values meanwhile.
>
> The BRUNNER app shows and controls the same screen. If the display shows
> "Fernzugriff" (remote access) during a read, the integration stops and tries
> again later.

## Troubleshooting

**A value is wrong or missing.** Turn on **Save screenshots of every poll** in
the options. Each poll then writes a folder to
`/config/brunner_screenshots/<entry id>/<timestamp>/` with every captured frame
as a numbered PNG and a `run.json` with the outcome and the values read. Polls
skipped because someone was using the panel aren't saved. Please
[open a bug report](https://github.com/estahn/hass-brunner/issues/new?template=bug_report.yml)
with the PNG of the affected screen, then turn the option off again.

### Take a screenshot

To record any screen, including ones the integration doesn't visit:

1. Open the screen on the Touchdisplay.
2. Before the screensaver starts (often after a minute), press **Take
   screenshot** on the **Brunner Heating** device page in Home Assistant (a phone works well).
3. Open the **Screenshot** entity to see the picture and save it from there.

This only copies the picture; it never taps the display. Every screenshot is also
kept as a PNG in `/config/brunner_screenshots/<entry id>/manual/`. The button
works even if the integration doesn't recognise your display. While a poll is
running it shows an error instead, because the poll is switching screens.

**The log says *display layout not recognised*.** Your panel's tabs differ from
the ones the integration knows, or a dialog was open. It didn't tap any further,
and the entities are unavailable. If it keeps happening, your setup isn't
supported yet: see [Supported setups](#supported-setups).

**Sensors show *unknown* after a restart.** The first read waits until nobody is
using the panel. Values appear after the first successful poll.

## Security

> [!WARNING]
> The Touchdisplay's VNC server has **no password**. This is how the panel
> ships, not something this integration adds: anyone who can reach port 5900
> can see and operate your heating. Keep the display on a trusted network and
> never expose that port to the internet. See [SECURITY.md](SECURITY.md) for
> more, and to report a vulnerability.

## Development

<details>
<summary>Tests, OCR internals and repository layout</summary>

### Tests

```bash
pip install -r requirements-test.txt -r requirements-lint.txt
ruff check .
pytest tests/test_ocr_offline.py tests/test_backoff.py   # offline OCR regression
```

- **Mocked setup:** sets up the integration in a real Home Assistant core with
  the display mocked. Install `requirements-test-ha.txt` and run
  `pytest tests/test_setup_mocked.py -o asyncio_mode=auto`.
- **Live end-to-end:** needs the display. Run
  `BRUNNER_TEST_HOST=<display-ip> pytest tests/test_live_setup.py -o asyncio_mode=auto`.

### OCR

Values use a fixed GUI font at fixed positions, so the OCR
([`ocr.py`](custom_components/brunner/ocr.py)) is a digit template matcher. It
crops each region, thresholds it (some values are white on colour), splits it
into glyphs and matches each glyph against bundled templates
([`glyphs.npz`](custom_components/brunner/glyphs.npz)). Only the number is read;
units are known from the region. The templates are built by
[`scripts/train_glyphs.py`](scripts/train_glyphs.py), which uses Tesseract only
at training time. To check readings against your own display, run
`python scripts/poll_once.py <host> --dump`.

### Repository layout

```
custom_components/brunner/
  vnc.py            dependency-free VNC client (capture and tap)
  reader.py         navigates the screens and reads one full poll
  regions.py        screens, tap paths and value regions
  ocr.py            digit matcher; glyphs.npz holds its templates
  buttons.py        checks a button before it is tapped; buttons.npz holds references
  enums.py          text states; enum_templates.npz holds their templates
  theme.py          light and dark display design
  screensaver.py    clock screensaver detection
  backoff.py        retry timing while the panel is in use
  counters.py       energy counter spike guard
  screenshots.py    saves screenshots, per poll or by hand
  coordinator.py    poll loop
  sensor.py, binary_sensor.py, button.py, image.py, config_flow.py
docs/sensor-map.md  every mapped screen, value and entity
docs/screens/       reference screenshots (also used by the tests)
scripts/            capture, probe and training tools
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the release steps.

</details>

## Disclaimer

Unofficial, and not affiliated with Ulrich Brunner GmbH. The integration only
reads values and isn't meant to change any settings, but it does operate the
panel by tapping; use it at your own risk.
"BRUNNER", "myBRUNNER", "BWP", "EOS" and "BHZ" are trademarks of their owner.
