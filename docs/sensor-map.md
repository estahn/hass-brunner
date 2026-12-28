# Brunner BWP 13 green — sensor map (via touchdisplay VNC)

Access: `192.168.x.x:5900` (your touchdisplay's IP), x11vnc, no password,
framebuffer **640×480**.
Captured 2026‑11‑09 ~17:26. Heat pump was in standby, wood fireplace (EOS) running, outdoor 3 °C.

Navigation is by on‑screen taps over VNC:
- Bottom tabs switch subsystem: **EOS** (wood stove) · **Heizung** (central unit / BHZ) · **BWP** (heat pump).
- Top bar switches screen within a subsystem: Home · Sensors · Menu · Archive · **Status (0123)** · Settings · Info. The icon set changes per tab.
- `◄ ►` bottom arrows had no effect here (single page each).

Each value below is a fixed text box on a fixed screen → good OCR targets. Value column is right‑aligned; left panel values sit around x≈120–345, right panel around x≈380–610. Row pitch ≈ 28 px starting y≈122.

---

## BWP tab → Home  (`brunner-bwp.png`)
| Value | Reading | Unit | Notes |
|---|---|---|---|
| Outdoor temp | 3 | °C | top‑left thermometer |
| Mode (left btn) | Standby/Pause | — | operating request |
| Mode (right btn) | Off | — | on/off state |
| Fan | 0 | % | |
| Compressor | 0 | rev/s | |
| Flow (supply) | 24 | °C | arrow out, top‑right |
| Return | 20 | °C | arrow in, bottom‑right |

## BWP tab → Sensors  (`bwp-sensors.png`)
| Value | Reading | Unit |
|---|---|---|
| COP | 0.0 | — |
| Flow (volumetric) | 0.0 | l/min |
| Flow (supply temp) | 22 | °C |
| Return | 19 | °C |
| Air intake | 0 | °C |
| Heating power | 0.0 | kW |
| High pressure | 6 | bar |
| Low pressure | 3 | bar |
| Status | 1 STAND BY | enum |
| COP graph | — | — | last 2 h, right panel |

## BWP tab → Status (0123)  (`bwp-status.png`)
| Field | Reading | Notes |
|---|---|---|
| Brunner HP | HP OT | model/variant code |
| IP | (shown `x.y.0.0`) | masked placeholder on screen |
| Motor‑type | PB52FA1MT 400 | compressor model |
| Defrost | Off | enum |
| Env.-zone | 6 Low comp.ratio | operating envelope zone |
| Status HP | 1 STAND BY | numeric+text enum |
| Error | (none) | fault code field |
| HP Mode | Heating | Heating / Cooling / ... |
| HP loading | Aus (off) | load request |

---

## Heizung tab → Home = system overview (BHZ 3.0)  (`system-overview.png`)
Richest single screen — the whole hydraulic picture.
| Value | Reading | Unit |
|---|---|---|
| Solar‑PV power | 0.0 | kW |
| Fireplace power | 4.5 | kW |
| BWP 13 state | Off | enum |
| Outdoor temp | 3 | °C |
| Buffer top | 55 | °C |
| Buffer middle | 35 | °C |
| Buffer bottom | 34 | °C |
| Buffer pressure | 1.5 | bar |
| Buffer volume | 1000 | l (static label) |
| Heating circuit (HK "Family") | 2.1 | kW |
| Hot water state | Ready | enum |

## Heizung tab → Solar‑PV screen  (`solar-pv.png`)
| Field | Reading | Notes |
|---|---|---|
| Activation | Supply | mode |
| El.heater power | 0.0 kW | immersion heater |
| PV use | El.heater/HP | surplus routing |
| Program | Day | schedule |
| El.heater power graph | — | per clock time |
*(left down‑arrow scrolls to more rows — not yet captured)*

## Heizung tab → Heating → Heat.circuit 1  (`heating-circuit-1a.png`, `heating-circuit-1b.png`)
Page 1 (settings):
| Field | Reading |
|---|---|
| HK | On |
| Program | Family |
| Heating power | 1.8 kW |
| Warmer/Colder (offset) | +1 °C |
| Setback | Cooldown prot. |
| Absence | 0 days |
| Summer from | 17 °C |
| Permanent | 0 hrs |

Page 2 (live sensors — the useful ones):
| Value | Reading | Unit |
|---|---|---|
| Circuit type | Radiators | — |
| HC1 pump | On | enum |
| HK1 flow setpoint | 43 | °C |
| HK1 flow actual | 35.1 | °C |
| HK1 return actual | 34.2 | °C |
| HK1 flow rate actual | 25.6 | l/min |

## Heizung tab → Water (hot water / DHW)  (`hotwater-a.png`, `hotwater-b.png`)
| Field | Reading |
|---|---|
| Water pump | Off |
| Heating power | 0.0 kW |
| HW set temp | 50 °C |
| Water program | early riser |
| DHW source | BWP 13 @ 50 °C set |
| HW loading S4 | Ja, S3 |
| Additional heat | 0 °C |
| DHW priority (WW‑Vorrang) | OFF |
*(No separate "actual DHW temp" box on these pages; overview shows DHW state = Ready.)*

## BWP/EOS tab → Archive (0123 neighbour)  (`archive.png` in scratchpad)
Graphical only: pick a series (COP, Flow, Return, Air intake, Heating power, Low pressure)
and see a rolling **~2 h** chart. No tables, no export → not an OCR/backfill target.

---

## EOS tab → Home (wood stove)  (`brunner-eos.png`)
| Value | Reading | Unit |
|---|---|---|
| Combustion chamber | 246 | °C |
| Power | 4.9 | kW |
| Boiler | 65 | °C |
| Buffer top | 55 | °C |
| Buffer middle | 35 | °C |
| Buffer bottom | 34 | °C |
| Weather (outdoor) | 3 | °C |
| Yield today | 31.0 | kWh |
| Eco function | Yes | enum |
| State | Stage 1 Light‑up | enum |

---

## Candidate Home Assistant entities
Core heat‑pump set (poll BWP Home + Sensors + Status):
`sensor.bwp_outdoor_temp`, `sensor.bwp_flow_temp`, `sensor.bwp_return_temp`,
`sensor.bwp_flow_rate` (l/min), `sensor.bwp_air_intake_temp`, `sensor.bwp_fan` (%),
`sensor.bwp_compressor_speed` (rev/s), `sensor.bwp_heating_power` (kW), `sensor.bwp_cop`,
`sensor.bwp_pressure_high` / `_low` (bar), `sensor.bwp_status`, `sensor.bwp_mode`,
`binary_sensor.bwp_defrost`, `sensor.bwp_error`.

System set (poll Heizung overview): buffer top/mid/bottom °C, buffer bar,
solar‑pv kW, fireplace kW, heating‑circuit kW, hot‑water state.

Heating circuit (poll HC1 page 2): `sensor.hk1_flow_set`, `sensor.hk1_flow_actual`,
`sensor.hk1_return_actual`, `sensor.hk1_flow_rate`, `binary_sensor.hk1_pump`,
`sensor.hk1_heating_power`.

Hot water (poll Water): `sensor.dhw_set_temp`, `binary_sensor.dhw_pump`,
`sensor.dhw_heating_power`, `binary_sensor.dhw_priority`.

## Mapping status
All sensor‑bearing screens now captured: BWP Home/Sensors/Status, system overview,
Solar‑PV, Heating circuit 1 (2 pages), Hot water (2 pages), EOS stove.
Archive is rolling 2 h graphs only — no history backfill.

## Poller build — done
- Exact pixel boxes + polarity per value live in `custom_components/brunner/regions.py`.
- Navigation macros (tap sequences, one tap per VNC connection) in `reader.py`.
- A poll captures all screens first (`capture_screens`), returns the panel to
  Home, then reads the frames (`parse_screens`). Only the screensaver, dialog and
  landmark checks look at pixels while the panel is occupied; they steer
  navigation. Debug PNGs are also written after the panel is released.
- Captures use Hextile (lossless): a whole screen is ~400 kB and takes ~1 s
  instead of 1.2 MB and 3-4 s Raw, measured over Wi-Fi on 2026-12-26. A poll only
  fetches the landmark and value boxes (~0.05 s), unless screenshots are saved.
  Opening a connection takes ~0.5 s.
- 1 s wait between the taps of a path (0.5 s lost taps on 3 of 9 screens). After
  the last tap the reader watches on the same connection from 0.3 s on until the
  landmark matches and two frames in a row agree on every value box, for at most
  2 s. If the screen isn't confirmed, it retries the full path with fixed waits,
  twice: the panel was seen dropping the same icon tap two times in a row.
- Every tab and menu icon is checked right before it is tapped (`buttons.py`), on
  the same connection and fetching only that button. This includes the shorter
  paths; the icons look the same on every sub-screen of a tab.
- Screens are read tab by tab, and the tab isn't tapped again while a confirmed
  screen of it is showing. `bwp_consumption` is one scroll tap from
  `bwp_heat_yield` (its `shortcut`).
- OCR via bundled digit templates (`ocr.py` + `glyphs.npz`), verified live.
- Default poll cadence 5 min (`const.py`) to minimise local‑display takeover.

## Text enums — done (seeded states only)
- `bwp_status`, `bwp_mode`, `bwp_defrost` read via whole-region template match
  (`enums.py` + `enum_templates.npz`, seeded by `scripts/train_enums.py`).
- Only seeded states are recognised (currently: status=standby, mode=heating,
  defrost=off); other states read as None until captured and added. The leading
  state code in "1 STAND BY" is part of the matched region.
- `bwp_running` (binary) is derived from flow rate / heating power — more
  reliable than the tiny fan/compressor pills.

## Validated in Home Assistant
- Set up as a real config entry in HA core (pytest-homeassistant-custom-component)
  against the live display: all 24 entities populate with real values.
- Navigation is landmark-checked per screen (`landmarks.npz`, seeded by
  `scripts/train_landmarks.py`): a dropped tap that lands on the wrong screen is
  detected and the navigation retried once. This fixed an intermittent
  wrong-screen misread (hot-water setpoint reading 0).
- Blocking-dialog guard: a PIN/setpoint keypad left open on the panel overlays
  every screen and swallows navigation taps, so the poller would otherwise
  capture a frozen frame and publish garbage (seen live: a 1 113 331 C flow temp
  plus ~11 `unknown`s, clock frozen). The reader matches the modal's title bar
  (`modal` landmark in `landmarks.npz`, seeded by `scripts/train_modal.py` from
  `docs/screens/modal-pin.png`), presses the keypad's `esc` once to dismiss it,
  and if it persists raises `ModalPresentError` → `UpdateFailed` so the entities
  go `unavailable` instead of recording nonsense. Clean screens score >= 0.061
  against the template, modal frames ~0.0; threshold 0.03. Covered by
  `tests/test_ocr_offline.py`.

## Fireplace (Heizung -> Fireplace screen)
- `stove_flow_temp` (S12/T2/ST34 Wood) and `stove_return_temp` (Return) read from
  this screen. It also shows `Pump: Off/On` and `Power` — Pump and Power track
  each other (pump off <-> power 0), so `binary_sensor.stove_pump` is derived
  from stove power > 0 (reliable for both states; the "On" text can't be seeded
  until the pump runs). Landmark: the "Pump" label.
- The refill signal of choice: pump On->Off while the combustion chamber is still
  hot = fire burning down, time to add wood. BRUNNER's own "Reloading info"
  (Nachlegehinweis) hint is in EOS -> Menu and was found switched OFF.

## Screensaver gate, German UI, energy (2026-12-14)
- **Screensaver gate**: a poll only runs while the panel shows its clock
  screensaver (`screensaver.py`: >85 % near-black pixels + some bright ink;
  measured clock 0.99, UI < 0.01). The panel returns to the clock ~60 s after
  the last touch; passive VNC captures don't wake it. Not on the clock ->
  `PanelInUseError` -> the coordinator keeps the last values and retries every
  60 s. The first tap (EOS tab, harmless) wakes the panel. (Retry timing
  replaced by the backoff below.)
- **German UI**: the panel was switched to German (Sensoren, Menü, Heizen, Aus).
  English landmarks/enums still sat under the old 0.04 threshold by luck
  (0.012–0.036). Landmarks and enum templates now have per-language entries
  (`<screen>@de`, `<field>::<label>@de`; same sensor values in either language).
  `scripts/train_landmarks.py --lang de` merges instead of overwriting.
- **Landmark threshold 0.04 -> 0.012**: right screen scores 0.000, closest
  wrong screen 0.022 — at 0.04 HC1's landmark "matched" the energy pages.
  A screen that still isn't confirmed after the retry now yields None for its
  values instead of OCR'ing the wrong screen (seen live: `dhw_set_temp` = 0
  read off the system overview).
- **Energy**: Heizung -> BWP (280,45) -> Wärmeerträge (497,398) shows heat
  produced (Heute / Gestern / 5 Tage / 4 Wochen / 6 Monate / per year); its
  down arrow (48,398) scrolls to **BWP Verbrauch**, the electrical consumption,
  with the same rows plus **Gesamt** (lifetime). Read: consumption today +
  total, heat today. Values > 999 use German grouping (`1.726 kWh`), handled by
  `Region(thousands=True)`. Boxes stop left of the "kWh" unit, which otherwise
  runs into the number in this 10 px font. A 10 px `7` is as narrow as a `1`
  (4 or 5 px wide); `ocr.py` tells them apart by where the bottom stroke sits.
- `stove_state` German states: `burn_off` ("Stufe 3 - Abbrand"), `burn_out`
  ("Stufe 4 - Ausbrand" — the natural reload-wood signal), `embers`
  ("Stufe 5 - Glut").
- The blocking-dialog references are `modal` (English) and `modal@de`.

## Screensaver backoff (2026-12-14)
- **Setup no longer fails while the panel is in use.** Setup only checks the
  display answers (one passive capture, `ConfigEntryNotReady` if not), then
  runs the first full poll in the background. Entities stay `unknown` until it
  succeeds.
- **Retry timing** (`backoff.py`): the panel's screensaver timeout T isn't on
  any mapped screen, so it's measured. After each successful poll the
  coordinator knows its own last tap; passive captures every 5 s (no taps, so
  they don't wake the panel) find when the clock is back. T = smallest of the
  last 5 samples (a person touching the panel only makes a sample longer;
  sampling adds up to 5 s). Default 60 s until measured; not persisted, so it
  is re-learned after a restart. The watch stops 10 s before the next poll and
  is cancelled when a poll starts.
- Panel in use -> retry after T + 10 s, then 2x, 4x, ... capped at the scan
  interval (minimum 30 s); a successful poll resets it.

## Dark design and other units (Touchdisplay 2.0, 2026-12-26)
From the screenshots in issues #9 (BWP 13, Solar-PV, oil boiler, two heating
circuits) and #10 (BWP 9, no Solar-PV, two heating circuits).
- **Dark design**: same pixels as the light one, other colours. Frames are
  inverted before landmarks and text states are compared (`theme.py`), so the
  light references work for both (scores 0.0001-0.001, threshold 0.012). Only
  the tabs and menu icons need dark references (`<name>@dark` in `buttons.npz`).
  Setpoint fields are dark-on-light in both (`Region(inset=True)`).
- **Menu order**: units a system lacks have no icon, and the others move left.
  Without Solar-PV, Settings (PIN dialog) sits where Water used to be. Icons are
  therefore looked up along the whole menu bar (`find_icon`).
- **"Verbindungsaufbau"** (orange bar instead of the clock): the display ignores
  tab taps meanwhile. The reader waits for it to go, and checks that the tapped
  tab really became the active one.
- The overview's stove box can show a temperature instead of kW; it is then not
  read as `fireplace_power`. Its landmark is the hot water label, as Solar-PV is
  optional.
- Open for these systems: `bwp_heat_today` needs the page title "BWP 13", so not
  on a BWP 9.

## Second heat source, remote access (2026-12-28)
From the second set of screenshots in issue #9; not yet confirmed on that panel.
- **Second heat source**: the BWP icon opens the "Viessmann" (oil boiler) page.
  The heat pump's page, "Wärmepumpe", is one page up. `PAGE_UP` in a tap sequence
  taps the up arrow only while it is showing, so other systems are unaffected.
- The page title is the unit's name: "Brunner WP" there, "BWP 13" elsewhere. The
  landmark box now covers only the title. With the scroll arrows in it, the
  "Wärmepumpe" page scored 0.0117 against "Brunner WP" (threshold 0.012); now the
  closest wrong screen scores 0.035.
- **"Fernzugriff"** (remote access, same orange bar as "Verbindungsaufbau"): shown
  while the BRUNNER app uses the panel. The poll stops before its next tap and
  counts as "panel in use"; the screensaver watch stops too. Our own connections
  didn't cause it in the 20 frames of a poll on that panel.
- **Menu icons are ignored while connecting**, like tabs. The reader now also
  waits after switching tabs, before it taps an icon.

## Still open
- Fan % and compressor rev/s: rendered in a ~6px pill font, too small to OCR
  reliably (a "0" misreads as "1"); use `bwp_running` instead. Revisit if a
  larger readout exists.
- Occasional last-decimal misread on the smallest value fonts (e.g. 35.3 -> 35.1).
  Integer and most decimal reads are stable; could add a re-read/median.
- More enum states: capture status/mode/defrost in running/cooling/defrost
  states and add them to `scripts/train_enums.py` (Env.-zone is highly dynamic).
- EOS stove: combustion chamber temp, stove power, yield today and stove state
  are now read from the stable "Tile stove" detail screen (EOS tab -> Tile stove
  icon). The EOS *home* screen alternates layouts; the detail screen does not.
  `stove_state` enum seeded with "lighting_up" ("Stage 1 Light-up"); capture the
  refill/"Nachlegen" state when it occurs and add it to train_enums.py.
