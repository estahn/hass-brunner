"""Offline OCR regression tests — no hardware, no Home Assistant.

Reads known values from the committed reference screenshots in docs/screens/ to
guard the bundled digit templates (glyphs.npz) against regressions. Imports the
ocr module directly, so it needs only Pillow + numpy.
"""

from __future__ import annotations

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
_BRUNNER = os.path.join(ROOT, "custom_components", "brunner")
_OCR_PATH = os.path.join(_BRUNNER, "ocr.py")
_ENUMS_PATH = os.path.join(_BRUNNER, "enums.py")
_GLYPHS = os.path.join(_BRUNNER, "glyphs.npz")
_LANDMARKS = os.path.join(_BRUNNER, "landmarks.npz")
_SCREENS = os.path.join(ROOT, "docs", "screens")

import sys


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # let dataclasses resolve the module
    spec.loader.exec_module(mod)
    return mod


ocr = _load("brunner_ocr_test", _OCR_PATH)
enums = _load("brunner_enums_test", _ENUMS_PATH)
regions = _load("brunner_regions_test", os.path.join(_BRUNNER, "regions.py"))
screensaver = _load("brunner_screensaver_test", os.path.join(_BRUNNER, "screensaver.py"))
counters = _load("brunner_counters_test", os.path.join(_BRUNNER, "counters.py"))

Image = pytest.importorskip("PIL.Image")

# Mirror of the modal-detection constants in reader.py (not importable standalone
# — it uses package-relative imports). Keep in sync with reader.py.
MODAL_LANDMARK_KEY = "modal"
MODAL_LANDMARK_BOX = (235, 58, 410, 86)
MODAL_THRESHOLD = 0.03


# (screenshot, box, invert, expected)
CASES = [
    ("heating-circuit-1b.png", (550, 142, 605, 165), False, 43.0),
    ("heating-circuit-1b.png", (525, 330, 590, 350), False, 25.6),
    ("system-overview.png", (263, 246, 293, 262), True, 55.0),
    ("system-overview.png", (263, 296, 293, 312), True, 35.0),
    ("system-overview.png", (263, 345, 305, 362), True, 34.0),
    ("system-overview.png", (66, 145, 102, 163), False, 0.0),
    ("system-overview.png", (66, 250, 102, 268), False, 4.5),
    ("system-overview.png", (315, 405, 345, 421), False, 1.5),
    ("bwp-sensors.png", (290, 122, 322, 140), False, 0.0),
    ("bwp-sensors.png", (228, 293, 248, 309), False, 6.0),
    ("bwp-sensors.png", (288, 293, 308, 309), False, 3.0),
    ("hotwater-a.png", (272, 269, 302, 284), False, 50.0),
    # Wood stove combustion chamber (large font)
    ("brunner-eos.png", (249, 145, 345, 180), False, 246.0),
    ("eos-stove.png", (249, 145, 345, 180), False, 151.0),
    ("eos-stove.png", (28, 360, 120, 380), False, 40.1),
    # Fireplace (stove loop) flow and return
    ("fireplace.png", (278, 142, 345, 166), False, 63.0),
    ("fireplace.png", (545, 142, 612, 166), False, 58.0),
]


@pytest.fixture(scope="module")
def reader():
    return ocr.GlyphOcr.load(_GLYPHS)


@pytest.mark.parametrize("screenshot,box,invert,expected", CASES)
def test_reads_known_value(reader, screenshot, box, invert, expected):
    image = Image.open(os.path.join(_SCREENS, screenshot))
    assert reader.read_number(image, box, invert) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("0.0", 0.0),
        ("35,3", 35.3),
        ("-4", -4.0),
        ("1000", 1000.0),
        ("", None),
        ("--", None),
    ],
)
def test_parse_number(text, expected):
    assert ocr.parse_number(text) == expected


# --- Blocking-modal detection -----------------------------------------------
# A PIN/setpoint keypad left open on the panel freezes the frame and would make
# the poller OCR garbage. The reader detects it by matching the modal title bar
# and skips the poll. These guard the seeded template and the clean/modal gap.


@pytest.fixture(scope="module")
def modal_ref():
    landmarks = enums.load_landmarks(_LANDMARKS)
    assert MODAL_LANDMARK_KEY in landmarks, "modal landmark not seeded in landmarks.npz"
    return landmarks[MODAL_LANDMARK_KEY]


def _modal_matches(ref, screenshot):
    image = Image.open(os.path.join(_SCREENS, screenshot))
    return enums.landmark_matches(image, MODAL_LANDMARK_BOX, ref, MODAL_THRESHOLD)


def test_modal_detected_on_modal_frame(modal_ref):
    assert _modal_matches(modal_ref, "modal-pin.png") is True


@pytest.mark.parametrize(
    "screenshot",
    [
        "system-overview.png",
        "eos-stove.png",
        "brunner-eos.png",
        "heating-circuit-1b.png",
        "bwp-sensors.png",
        "hotwater-a.png",
        "fireplace.png",
    ],
)
def test_modal_not_detected_on_clean_frame(modal_ref, screenshot):
    assert _modal_matches(modal_ref, screenshot) is False


# --- Heat pump energy counters (German UI) ----------------------------------
_REGION = {
    r.key: r for s in regions.SCREENS for r in s.regions
}


@pytest.mark.parametrize(
    "screenshot,key,expected",
    [
        ("bwp-consumption-de.png", "bwp_energy_today", 17.9),
        ("bwp-consumption-de.png", "bwp_energy_total", 866.0),
        ("bwp-heat-yield-de.png", "bwp_heat_today", 57.6),
    ],
)
def test_energy_regions(reader, screenshot, key, expected):
    image = Image.open(os.path.join(_SCREENS, screenshot)).convert("RGB")
    r = _REGION[key]
    assert reader.read_number(image, r.box, r.invert, r.thousands) == expected


@pytest.mark.parametrize(
    "box,expected",
    [
        # German digit grouping + a small-font '7' (used to read as '1').
        ((480, 142, 574, 162), 4374.0),  # "4.374 kWh" (2026)
        ((240, 328, 307, 348), 1726.0),  # "1.726 kWh" (last 4 weeks)
    ],
)
def test_thousands_and_small_seven(reader, box, expected):
    image = Image.open(os.path.join(_SCREENS, "bwp-heat-yield-de.png")).convert("RGB")
    assert reader.read_number(image, box, thousands=True) == expected


@pytest.mark.parametrize(
    "text,thousands,expected",
    [
        ("1.726", True, 1726.0),
        ("12.345.678", True, 12345678.0),
        ("848.6", True, 848.6),
        ("0.00", True, 0.0),
        ("1.726", False, 1.726),
    ],
)
def test_parse_number_thousands(text, thousands, expected):
    assert ocr.parse_number(text, thousands=thousands) == expected


# --- Landmarks: each screen matches itself and nothing else (both languages) --
_LANDMARK_SHOTS = {
    # English UI
    "bwp-sensors.png": "bwp_sensors",
    "system-overview.png": "system_overview",
    "heating-circuit-1b.png": "heating_circuit_1",
    "hotwater-a.png": "hot_water",
    "fireplace.png": "fireplace",
    "eos-stove.png": "eos_stove",
    "bwp-status.png": "bwp_status",
    # German UI
    "bwp-status-de.png": "bwp_status",
    "eos-stove-de.png": "eos_stove",
    "hotwater-de.png": "hot_water",
    "bwp-consumption-de.png": "bwp_consumption",
    "bwp-heat-yield-de.png": "bwp_heat_yield",
    "screensaver-clock.png": None,
}


@pytest.fixture(scope="module")
def landmarks():
    return enums.load_landmarks(_LANDMARKS)


@pytest.mark.parametrize("screenshot,owner", sorted(_LANDMARK_SHOTS.items()))
def test_landmarks_identify_screen(landmarks, screenshot, owner):
    image = Image.open(os.path.join(_SCREENS, screenshot)).convert("RGB")
    matched = set()
    for scr in regions.SCREENS + regions.ENUM_SCREENS:
        refs = [v for k, v in landmarks.items() if k == scr.name or k.startswith(scr.name + "@")]
        if scr.landmark and any(enums.landmark_matches(image, scr.landmark, r) for r in refs):
            matched.add(scr.name)
    assert matched == ({owner} if owner else set())


# --- Enums in both languages map to the same state ---------------------------
_ENUM_BOX = {r.field: r.box for s in regions.ENUM_SCREENS for r in s.regions}
_ENUM_BOX.update({r.field: r.box for s in regions.SCREENS for r in s.enum_regions})


@pytest.mark.parametrize(
    "screenshot,field,expected",
    [
        ("bwp-status-de.png", "bwp_status", "standby"),
        ("bwp-status-de.png", "bwp_mode", "heating"),
        ("bwp-status-de.png", "bwp_defrost", "off"),
        ("eos-stove-de.png", "stove_state", "burn_off"),
        ("eos-stove-ausbrand-de.png", "stove_state", "burn_out"),
    ],
)
def test_german_enums(screenshot, field, expected):
    matcher = enums.EnumMatcher.load(os.path.join(_BRUNNER, "enum_templates.npz"))
    image = Image.open(os.path.join(_SCREENS, screenshot)).convert("RGB")
    assert matcher.match(image, _ENUM_BOX[field], field) == expected


# --- Screensaver gate --------------------------------------------------------
@pytest.mark.parametrize(
    "screenshot,expected",
    [
        ("screensaver-clock.png", True),
        ("system-overview.png", False),
        ("bwp-consumption-de.png", False),
        ("modal-pin.png", False),
        ("eos-stove-de.png", False),
    ],
)
def test_screensaver_detection(screenshot, expected):
    image = Image.open(os.path.join(_SCREENS, screenshot))
    assert screensaver.is_screensaver(image) is expected


# --- Energy counter plausibility guard ---------------------------------------
from datetime import datetime, timedelta  # noqa: E402

_T0 = datetime(2026, 12, 14, 12, 0)


def _guard(prev, new, minutes=5, t0=_T0):
    new = dict(new)
    rejected = counters.guard_counters(new, prev, t0, t0 + timedelta(minutes=minutes))
    return new, rejected


def test_guard_accepts_normal_growth():
    new, rej = _guard({"bwp_energy_total": 866.0}, {"bwp_energy_total": 867.0})
    assert new["bwp_energy_total"] == 867.0 and rej == []


def test_guard_rejects_extra_digit():
    new, rej = _guard({"bwp_energy_total": 866.0}, {"bwp_energy_total": 8667.0})
    assert new["bwp_energy_total"] == 866.0 and rej == ["bwp_energy_total"]


def test_guard_rejects_total_drop():
    new, rej = _guard({"bwp_energy_total": 866.0}, {"bwp_energy_total": 86.0})
    assert new["bwp_energy_total"] == 866.0


def test_guard_rejects_daily_drop_same_day():
    new, rej = _guard({"bwp_energy_today": 17.9}, {"bwp_energy_today": 1.9})
    assert new["bwp_energy_today"] == 17.9


def test_guard_allows_midnight_reset():
    t0 = datetime(2026, 12, 14, 23, 58)
    new, rej = _guard({"bwp_energy_today": 30.2}, {"bwp_energy_today": 0.1}, t0=t0)
    assert new["bwp_energy_today"] == 0.1 and rej == []


def test_guard_holds_value_when_unread():
    new, rej = _guard({"bwp_energy_today": 17.9}, {"bwp_energy_today": None})
    assert new["bwp_energy_today"] == 17.9
