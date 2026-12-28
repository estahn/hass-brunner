"""Screen navigation and value regions for the Brunner touchdisplay.

Coordinates are in the fixed 640x480 framebuffer. Each ``Screen`` is reached by
a sequence of taps from any state (tab along the bottom, then an icon along the
top, then any drill-in/scroll), and exposes a set of ``Region``s. A region is a
pixel box, a polarity (``invert=True`` for white-on-colour text such as the
buffer temperatures) and a scale applied to the parsed number.

Boxes were measured and verified against live captures (see
scripts/train_glyphs.py and docs/sensor-map.md). Small-font values (buffer
pressure) are lower-confidence than the medium/large value fonts.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Region:
    key: str
    box: tuple[int, int, int, int]
    invert: bool = False
    scale: float = 1.0
    # German digit grouping possible ("1.726 kWh"); see GlyphOcr.read_number.
    thousands: bool = False
    # Dark text on a light field in the dark design too (editable setpoints).
    inset: bool = False
    # The same box shows a temperature instead of power on some systems; those
    # readings are dropped (see GlyphOcr.has_degree_sign).
    not_celsius: bool = False


@dataclass(frozen=True)
class Screen:
    name: str
    taps: tuple[tuple[int, int], ...]  # from any state, in order
    regions: tuple[Region, ...] = field(default_factory=tuple)
    # Text-enum fields read from the SAME capture as `regions` (no extra nav).
    enum_regions: tuple[EnumRegion, ...] = field(default_factory=tuple)
    # A static label region unique to this screen, used to confirm navigation
    # landed correctly (taps are occasionally dropped). None = no check.
    landmark: tuple[int, int, int, int] | None = None
    # (previous screen, taps): a shorter path that works only straight from that
    # screen. Used when it was just captured and confirmed; else ``taps``.
    shortcut: tuple[str, tuple[tuple[int, int], ...]] | None = None


@dataclass(frozen=True)
class EnumRegion:
    """A text field matched against seeded whole-region templates."""

    key: str
    field: str
    box: tuple[int, int, int, int]


@dataclass(frozen=True)
class EnumScreen:
    name: str
    taps: tuple[tuple[int, int], ...]
    regions: tuple[EnumRegion, ...] = field(default_factory=tuple)
    landmark: tuple[int, int, int, int] | None = None
    # See Screen.shortcut.
    shortcut: tuple[str, tuple[tuple[int, int], ...]] | None = None


# Bottom tabs and common top icons (640x480)
TAB_EOS = (230, 465)
TAB_HEIZUNG = (300, 465)
TAB_BWP = (370, 465)

# The arrow that scrolls a page up. In a tap sequence it means "go to the first
# page": it is tapped only while it is showing.
PAGE_UP = (48, 139)
PAGE_UP_BOX = (28, 120, 72, 162)

# Grouped by tab, starting with the EOS tab where Home leaves the panel, so a
# poll doesn't have to switch back and forth (see reader._taps_from).
SCREENS: tuple[Screen, ...] = (
    Screen(
        "eos_stove",
        taps=(TAB_EOS, (118, 45)),  # EOS tab -> Tile stove (combustion) screen
        regions=(
            Region("combustion_chamber_temp", (249, 145, 345, 180)),
            Region("stove_power", (293, 196, 322, 212)),
            Region("stove_yield_today", (28, 360, 108, 380)),
        ),
        enum_regions=(
            EnumRegion("stove_state", "stove_state", (148, 396, 345, 424)),
        ),
        landmark=(152, 122, 290, 142),  # "Comb.chamber" label
    ),
    Screen(
        "system_overview",
        taps=(TAB_HEIZUNG, (40, 45)),
        regions=(
            Region("outdoor_temp", (250, 142, 315, 166)),  # wide: "-12 °C" grows left
            Region("solar_pv_power", (66, 145, 102, 163)),
            Region("fireplace_power", (66, 250, 102, 268), not_celsius=True),
            Region("buffer_top_temp", (263, 246, 293, 262), invert=True),
            Region("buffer_middle_temp", (263, 296, 293, 312), invert=True),
            Region("buffer_bottom_temp", (263, 345, 305, 362), invert=True),
            # Must stop before "bar": in this font it is no taller than the digits.
            Region("buffer_pressure", (315, 405, 343, 421)),
        ),
        landmark=(470, 337, 545, 356),  # "Hot water" label (Solar-PV is optional)
    ),
    Screen(
        "heating_circuit_1",
        taps=(TAB_HEIZUNG, (360, 45), (228, 152), (45, 400)),
        regions=(
            Region("hk1_flow_set", (550, 142, 605, 165)),
            Region("hk1_flow_actual", (515, 204, 605, 227)),
            Region("hk1_return_actual", (515, 266, 605, 289)),
            Region("hk1_flow_rate", (525, 330, 590, 350)),
        ),
        landmark=(112, 142, 270, 166),  # "Heating circ. 1" label
    ),
    Screen(
        "hot_water",
        taps=(TAB_HEIZUNG, (440, 45)),
        regions=(
            Region("dhw_set_temp", (272, 269, 302, 284), inset=True),
        ),
        landmark=(118, 142, 215, 166),  # "Water pump" label
    ),
    Screen(
        "fireplace",
        taps=(TAB_HEIZUNG, (199, 45)),  # Heizung tab -> Fireplace screen
        regions=(
            Region("stove_flow_temp", (278, 142, 345, 166)),
            Region("stove_return_temp", (545, 142, 612, 166)),
        ),
        landmark=(118, 204, 170, 228),  # "Pump" label
    ),
)


# Heat pump energy counters: Heizung tab -> BWP (Waermepumpe) -> "Waermeertraege"
# shows heat produced; its down-arrow scrolls to "BWP Verbrauch", the heat pump's
# ELECTRICAL consumption (the Energy-dashboard source). Values are right-aligned
# "<n> kWh"; boxes stop just left of the fixed-width "kWh" unit, which otherwise
# runs into the number in this small font. Cumulative values switch to German
# digit grouping past 999 ("1.726 kWh"), hence thousands=True.
# With a second heat source, such as an oil boiler, the BWP icon opens that one's
# page; the heat pump's is above it.
_HEAT_YIELD_TAPS = (TAB_HEIZUNG, (280, 45), PAGE_UP, (497, 398))
# The rotated page title. Without the scroll arrows above and below it: they are
# brighter than the title in the dark design and would decide the comparison.
_TITLE_BOX = (28, 163, 72, 377)
_SCROLL_DOWN = (48, 398)
SCREENS = SCREENS + (
    Screen(
        "bwp_heat_yield",
        taps=_HEAT_YIELD_TAPS,
        regions=(
            Region("bwp_heat_today", (240, 142, 307, 162), thousands=True),
        ),
        landmark=_TITLE_BOX,  # "BWP 13" or "Brunner WP"
    ),
    Screen(
        "bwp_consumption",
        taps=_HEAT_YIELD_TAPS + (_SCROLL_DOWN,),  # down to "BWP Verbrauch"
        shortcut=("bwp_heat_yield", (_SCROLL_DOWN,)),
        regions=(
            Region("bwp_energy_today", (240, 142, 307, 162), thousands=True),
            Region("bwp_energy_total", (480, 328, 574, 348), thousands=True),
        ),
        landmark=_TITLE_BOX,  # "BWP Verbrauch"
    ),
    Screen(
        "bwp_sensors",
        taps=(TAB_BWP, (118, 45)),
        regions=(
            Region("bwp_cop", (290, 122, 322, 140)),
            Region("bwp_flow_rate", (250, 150, 322, 168)),
            Region("bwp_flow_temp", (279, 179, 322, 196)),
            Region("bwp_return_temp", (279, 207, 322, 224)),
            Region("bwp_air_intake_temp", (282, 235, 322, 252)),
            Region("bwp_heating_power", (262, 264, 296, 282)),
            Region("bwp_pressure_high", (228, 293, 248, 309)),
            Region("bwp_pressure_low", (288, 293, 308, 309)),
        ),
        landmark=(62, 122, 150, 144),  # "COP" label
    ),
)


# Text enum fields (BWP Status screen). States are matched against seeded
# whole-region templates (see enums.py, scripts/train_enums.py). Only seeded
# states are recognised; others read as None until captured and added.
ENUM_SCREENS: tuple[EnumScreen, ...] = (
    EnumScreen(
        "bwp_status",
        taps=(TAB_BWP, (360, 45)),
        regions=(
            EnumRegion("bwp_status", "bwp_status", (200, 328, 352, 352)),
            EnumRegion("bwp_mode", "bwp_mode", (258, 390, 352, 414)),
            EnumRegion("bwp_defrost", "bwp_defrost", (555, 204, 612, 228)),
        ),
        landmark=(112, 142, 210, 166),  # "Brunner HP" label
    ),
)
