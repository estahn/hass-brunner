"""Offline OCR regression tests — no hardware, no Home Assistant.

Reads known values from the committed reference screenshots in docs/screens/ to
guard the bundled digit templates (glyphs.npz) against regressions. Imports the
ocr module directly, so it needs only Pillow + numpy.
"""

from __future__ import annotations

import importlib.util
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
_BRUNNER = os.path.join(ROOT, "custom_components", "brunner")
_OCR_PATH = os.path.join(_BRUNNER, "ocr.py")
_ENUMS_PATH = os.path.join(_BRUNNER, "enums.py")
_GLYPHS = os.path.join(_BRUNNER, "glyphs.npz")
_LANDMARKS = os.path.join(_BRUNNER, "landmarks.npz")
_SCREENS = os.path.join(ROOT, "docs", "screens")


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
    ("system-overview.png", (250, 142, 315, 166), False, 3.0),  # outdoor
    # Bold '9' used to read as '3' (outdoor) and '0' (buffer 39 -> 30).
    ("system-overview-9c.png", (250, 142, 315, 166), False, 9.0),  # outdoor
    ("system-overview-9c.png", (263, 345, 305, 362), True, 39.0),
    ("system-overview-9c.png", (263, 246, 293, 262), True, 55.0),
    ("system-overview-9c.png", (263, 296, 293, 312), True, 41.0),
    ("system-overview-9c.png", (66, 250, 102, 268), False, 6.2),
    ("bwp-sensors.png", (290, 122, 322, 140), False, 0.0),
    ("bwp-sensors.png", (228, 293, 248, 309), False, 6.0),
    ("bwp-sensors.png", (288, 293, 308, 309), False, 3.0),
    # A 5 px wide small-font '7' ("7 bar") used to read as '1'.
    ("bwp-sensors-de.png", (228, 293, 248, 309), False, 7.0),
    ("bwp-sensors-de.png", (288, 293, 308, 309), False, 5.0),
    ("hotwater-a.png", (272, 269, 302, 284), False, 50.0),
    # Wood stove combustion chamber (large font)
    ("brunner-eos.png", (249, 145, 345, 180), False, 246.0),
    ("eos-stove.png", (249, 145, 345, 180), False, 151.0),
    ("eos-stove.png", (28, 360, 120, 380), False, 40.1),
    # Thin (non-bold) '9' used to read as '0' (10 px font) or '5'/'0' (9 px).
    ("eos-stove-nines-de.png", (293, 196, 322, 212), False, 2.9),  # was 2.5
    ("eos-stove-nines-de.png", (28, 360, 120, 380), False, 16.9),  # was 16.0
    ("eos-stove-nines-de.png", (249, 145, 345, 180), False, 150.0),
    ("brunner-eos.png", (293, 196, 322, 212), False, 4.9),  # was 4.5
    ("eos-stove-de.png", (293, 196, 322, 212), False, 9.7),  # was 0.7
    ("bwp-sensors.png", (279, 207, 322, 224), False, 19.0),
    ("bwp-consumption-991-de.png", (240, 266, 307, 286), False, 49.8),  # was 40.8
    ("bwp-consumption-991-de.png", (240, 390, 307, 410), False, 988.0),  # was 88
    ("bwp-consumption-991-de.png", (507, 142, 574, 162), False, 989.6),  # was 80.6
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
        ("bwp-consumption-991-de.png", "bwp_energy_today", 0.7),
        ("bwp-consumption-991-de.png", "bwp_energy_total", 991.0),  # was 91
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
    "bwp-sensors-de.png": "bwp_sensors",
    "eos-stove-de.png": "eos_stove",
    "eos-stove-glut-de.png": "eos_stove",
    "eos-stove-nines-de.png": "eos_stove",
    "hotwater-de.png": "hot_water",
    "bwp-consumption-de.png": "bwp_consumption",
    "bwp-consumption-991-de.png": "bwp_consumption",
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
        ("eos-stove-glut-de.png", "stove_state", "embers"),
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


# --- Per-run screenshot saving -----------------------------------------------

screenshots = _load("brunner_screenshots_test", os.path.join(_BRUNNER, "screenshots.py"))


def _img(color=(0, 0, 0)):
    return Image.new("RGB", (8, 8), color)


def test_run_recorder_writes_numbered_pngs_and_summary(tmp_path):
    import json
    from datetime import datetime

    rec = screenshots.RunRecorder(str(tmp_path), 5, now=datetime(2026, 12, 14, 15, 30, 0))
    rec("screensaver", _img())
    rec("bwp_sensors", _img((255, 255, 255)))
    rec("bwp_sensors_retry", _img())
    rec.finish("ok", {"bwp_flow_rate": 1.5})
    run = tmp_path / "20261214-153000"
    assert sorted(p.name for p in run.iterdir()) == [
        "01_screensaver.png",
        "02_bwp_sensors.png",
        "03_bwp_sensors_retry.png",
        "run.json",
    ]
    summary = json.loads((run / "run.json").read_text())
    assert summary["outcome"] == "ok"
    assert summary["values"] == {"bwp_flow_rate": 1.5}
    assert summary["screenshots"][0] == "01_screensaver.png"


def test_run_recorder_same_second_gets_own_folder(tmp_path):
    from datetime import datetime

    t = datetime(2026, 12, 14, 15, 30, 0)
    for _ in range(2):
        rec = screenshots.RunRecorder(str(tmp_path), 5, now=t)
        rec("screensaver", _img())
        rec.finish("ok")
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "20261214-153000",
        "20261214-153000-2",
    ]


def test_run_recorder_drops_panel_in_use_runs(tmp_path):
    rec = screenshots.RunRecorder(str(tmp_path), 5)
    rec("screensaver", _img((200, 200, 200)))
    rec.finish(screenshots.OUTCOME_PANEL_IN_USE)
    assert list(tmp_path.iterdir()) == []


def test_run_recorder_prunes_oldest_beyond_retention(tmp_path):
    from datetime import datetime, timedelta

    (tmp_path / "keep-me").mkdir()  # not a run folder: never pruned
    t0 = datetime(2026, 12, 14, 12, 0, 0)
    for i in range(5):
        rec = screenshots.RunRecorder(str(tmp_path), 3, now=t0 + timedelta(minutes=i))
        rec("screensaver", _img())
        rec.finish("ok")
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "20261214-120200",
        "20261214-120300",
        "20261214-120400",
        "keep-me",
    ]


def test_run_recorder_survives_unwritable_base(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    rec = screenshots.RunRecorder(str(blocker / "sub"), 3)
    rec("screensaver", _img())  # must not raise
    rec.finish("ok")


def _load_reader():
    """Import reader.py with its package-relative imports, skipping __init__.py
    (which needs Home Assistant)."""
    import importlib
    import types

    pkg = types.ModuleType("brunner_pkg_test")
    pkg.__path__ = [_BRUNNER]
    sys.modules["brunner_pkg_test"] = pkg
    return importlib.import_module("brunner_pkg_test.reader")


def test_read_all_hands_every_capture_to_on_capture(monkeypatch):
    reader = _load_reader()
    saver = Image.open(os.path.join(_SCREENS, "screensaver-clock.png")).convert("RGB")
    ui = Image.open(os.path.join(_SCREENS, "system-overview.png")).convert("RGB")
    frames = iter([saver] + [ui] * 50)

    class _Frame:
        def __init__(self, im):
            self.width, self.height, self.rgb = im.width, im.height, im.tobytes()

    monkeypatch.setattr(reader, "capture_once", lambda h, p: _Frame(next(frames)))
    monkeypatch.setattr(reader, "tap_once", lambda *a, **k: None)
    Screen = reader.Screen
    screens = (Screen(name="nolandmark", taps=(), regions=(), landmark=None),)
    seen = []
    reader.read_all(
        "h", 0, ocr=None, screens=screens, enum_screens=(),
        on_capture=lambda label, im: seen.append(label),
    )
    assert seen == ["screensaver", "dialog_check_1", "nolandmark"]


def test_read_all_labels_navigation_retry(monkeypatch):
    reader = _load_reader()
    saver = Image.open(os.path.join(_SCREENS, "screensaver-clock.png")).convert("RGB")
    ui = Image.open(os.path.join(_SCREENS, "system-overview.png")).convert("RGB")
    frames = iter([saver] + [ui] * 50)

    class _Frame:
        def __init__(self, im):
            self.width, self.height, self.rgb = im.width, im.height, im.tobytes()

    monkeypatch.setattr(reader, "capture_once", lambda h, p: _Frame(next(frames)))
    monkeypatch.setattr(reader, "tap_once", lambda *a, **k: None)
    # A landmark that never matches forces the one retry.
    monkeypatch.setattr(reader, "load_landmarks", lambda: {"lost": object()})
    monkeypatch.setattr(reader, "landmark_matches", lambda *a, **k: False)
    screens = (reader.Screen(name="lost", taps=(), landmark=(0, 0, 1, 1)),)
    seen = []
    reader.read_all(
        "h", 0, ocr=None, screens=screens, enum_screens=(),
        on_capture=lambda label, im: seen.append(label),
    )
    assert seen == ["screensaver", "dialog_check_1", "lost", "lost_retry"]
