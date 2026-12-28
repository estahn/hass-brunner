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
theme = _load("brunner_theme_test", os.path.join(_BRUNNER, "theme.py"))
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
    ("system-overview.png", (315, 405, 343, 421), False, 1.5),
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
    # Fireplace (stove loop) flow and return
    ("fireplace.png", (278, 142, 345, 166), False, 63.0),
    ("fireplace.png", (545, 142, 612, 166), False, 58.0),
    # Small bold '1' (setpoint fields) used to read as '3'.
    ("heating-circuit-1a.png", (252, 328, 332, 349), False, 17.0),
    ("heating-circuit-1a.png", (519, 204, 599, 225), False, 1.0),
    ("dark-system-overview-de.png", (315, 405, 343, 421), True, 1.4),
    ("dark-bwp-heat-yield-de.png", (240, 142, 307, 162), True, 0.0),
    ("dark-bwp-heat-yield-de.png", (240, 204, 307, 224), True, 39.5),
    ("dark-bwp-consumption-de.png", (240, 142, 307, 162), True, 0.0),
    ("dark-bwp-consumption-de.png", (240, 204, 307, 224), True, 11.1),
    ("dark-bwp-consumption-de.png", (480, 328, 574, 348), True, 4156.0),
    # The gap between "1" and "7" used to end the number.
    ("bwp-sensors-17-de.png", (279, 179, 322, 196), False, 17.0),
    # Regular-weight '9' used to read as '0' or '5'.
    ("bwp-consumption-991-de.png", (480, 328, 574, 348), False, 991.0),
    ("bwp-consumption-991-de.png", (480, 142, 574, 162), False, 989.6),
    ("bwp-consumption-991-de.png", (240, 390, 307, 410), False, 988.0),
    ("bwp-consumption-991-de.png", (240, 266, 307, 286), False, 49.8),
    ("bwp-consumption-de.png", (240, 142, 307, 162), False, 17.9),
    ("bwp-consumption-de.png", (240, 328, 307, 348), False, 459.0),
    ("fireplace-de.png", (545, 142, 612, 166), False, 59.7),
    ("eos-stove-9-de.png", (293, 196, 322, 212), False, 3.9),
    ("bwp-sensors.png", (279, 207, 322, 224), False, 19.0),
    ("eos-stove-de.png", (293, 196, 322, 212), False, 9.7),
    ("brunner-eos.png", (293, 196, 322, 212), False, 4.9),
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
    "bwp-sensors-de.png": "bwp_sensors",
    "eos-stove-de.png": "eos_stove",
    "eos-stove-glut-de.png": "eos_stove",
    "hotwater-de.png": "hot_water",
    "bwp-consumption-de.png": "bwp_consumption",
    "bwp-heat-yield-de.png": "bwp_heat_yield",
    "screensaver-clock.png": None,
    # Dark design
    "dark-bwp-sensors-de.png": "bwp_sensors",
    "dark-bwp-status-de.png": "bwp_status",
    "dark-eos-stove-de.png": "eos_stove",
    "dark-fireplace-de.png": "fireplace",
    "dark-system-overview-de.png": "system_overview",
    "dark-system-overview-no-solar-de.png": "system_overview",
    "dark-brunner-eos-de.png": None,
    "dark-hotwater-b-de.png": None,
    "dark-heat-pump-de.png": None,
    "dark-viessmann-connecting-de.png": None,
    "dark-bwp-heat-yield-de.png": "bwp_heat_yield",
    "dark-bwp-consumption-de.png": "bwp_consumption",
    # The overview behind the dialog; the reader checks for the dialog itself.
    "dark-modal-pin-de.png": "system_overview",
}


@pytest.fixture(scope="module")
def landmarks():
    return enums.load_landmarks(_LANDMARKS)


@pytest.mark.parametrize("screenshot,owner", sorted(_LANDMARK_SHOTS.items()))
def test_landmarks_identify_screen(landmarks, screenshot, owner):
    image = theme.as_light(Image.open(os.path.join(_SCREENS, screenshot)).convert("RGB"))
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
        ("screensaver-analog.png", True),
        ("dark-brunner-eos-de.png", False),
        ("dark-bwp-status-de.png", False),
        ("dark-modal-pin-de.png", False),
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
    assert seen == ["screensaver", "dialog_check_1", "home_menu", "nolandmark", "home_menu"]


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
    assert seen == [
        "screensaver", "dialog_check_1", "home_menu", "lost", "lost_retry", "home_menu",
    ]


# --- Buttons are checked before they are tapped ------------------------------
TAB_EOS, TAB_HEIZUNG, TAB_BWP = regions.TAB_EOS, regions.TAB_HEIZUNG, regions.TAB_BWP
_HOME_SHOTS = {
    TAB_EOS: "brunner-eos.png",
    TAB_HEIZUNG: "system-overview.png",
    TAB_BWP: "brunner-bwp.png",
}
_WAKE_TAP = (230, 465)


def _shot(name):
    return Image.open(os.path.join(_SCREENS, name)).convert("RGB")


class _FakePanel:
    """Shows the tab last tapped, passed through ``alter``; records all taps."""

    def __init__(self, reader, monkeypatch, alter=lambda im: im, drop=()):
        self.taps, self.tab, self.awake = [], TAB_HEIZUNG, False
        self._alter, self._drop = alter, set(drop)
        monkeypatch.setattr(reader, "capture_once", self._capture)
        monkeypatch.setattr(reader, "tap_once", self._tap)
        monkeypatch.setattr(reader.time, "sleep", lambda s: None)

    def _tap(self, host, port, x, y, settle=0):
        self.taps.append((x, y))
        if not self.awake:
            self.awake = True  # the first tap only wakes the panel
        elif len(self.taps) not in self._drop and (x, y) in _HOME_SHOTS:
            self.tab = (x, y)

    def _capture(self, host, port):
        from types import SimpleNamespace

        im = (
            self._alter(_shot(_HOME_SHOTS[self.tab]))
            if self.awake
            else _shot("screensaver-clock.png")
        )
        return SimpleNamespace(width=im.width, height=im.height, rgb=im.tobytes())


def _invert(im):
    from PIL import ImageOps

    return ImageOps.invert(im)


def _dim(im):
    return im.point(lambda v: v // 2)


def _other_tabs(im):
    im.paste(im.crop((268, 446, 334, 480)), (204, 446))  # "Heizung" where EOS was
    return im


@pytest.mark.parametrize("alter", [_invert, _dim, _other_tabs])
def test_unknown_layout_is_never_tapped(monkeypatch, alter):
    reader = _load_reader()
    panel = _FakePanel(reader, monkeypatch, alter)
    with pytest.raises(reader.UnknownLayoutError):
        reader.read_all("h", 0, ocr=None)
    assert panel.taps == [_WAKE_TAP]


def test_moved_menu_icon_is_not_tapped(monkeypatch):
    """A system without hot water: another icon sits where Water is expected."""

    def alter(im):
        im.paste(im.crop((480, 0, 560, 93)), (400, 0))
        return im

    reader = _load_reader()
    panel = _FakePanel(reader, monkeypatch, alter)
    screens = tuple(s for s in regions.SCREENS if s.name in ("hot_water", "fireplace"))
    values = reader.read_all("h", 0, ocr=None, screens=screens, enum_screens=())
    assert (440, 45) not in panel.taps
    assert (199, 45) in panel.taps  # icons that are in place still work
    assert values["dhw_set_temp"] is None


def test_dropped_tab_tap_is_retried_without_tapping_the_wrong_menu(monkeypatch):
    reader = _load_reader()
    # Taps: wake, EOS, Home, then Heizung (dropped), Heizung again, icon.
    panel = _FakePanel(reader, monkeypatch, drop=(4,))
    screens = (reader.Screen("x", taps=(TAB_HEIZUNG, (440, 45)), landmark=None),)
    reader.read_all("h", 0, ocr=None, screens=screens, enum_screens=())
    assert panel.taps[3:6] == [TAB_HEIZUNG, TAB_HEIZUNG, (440, 45)]


def test_known_layout_taps_every_screen(monkeypatch):
    reader = _load_reader()
    panel = _FakePanel(reader, monkeypatch)
    screens = tuple(
        reader.Screen(s.name, taps=s.taps)
        for s in regions.SCREENS + regions.ENUM_SCREENS
    )
    reader.read_all("h", 0, ocr=None, screens=screens, enum_screens=())
    home = [TAB_EOS, (40, 45)]
    # This panel's pages never have an arrow to scroll up with.
    taps = [t for s in screens for t in s.taps if t != regions.PAGE_UP]
    expected = [_WAKE_TAP, *home, *taps, *home]
    assert panel.taps == expected


@pytest.mark.parametrize(
    "screenshot",
    sorted(
        f for f in os.listdir(_SCREENS)
        if "modal" not in f and "screensaver" not in f
    ),
)
def test_tabs_recognised_on_every_screen(screenshot):
    buttons = _load("brunner_buttons_test", os.path.join(_BRUNNER, "buttons.py"))
    refs = buttons.load_buttons()
    assert all(buttons.tab_visible(_shot(screenshot), t, refs) for t in buttons.TABS)


# --- Dark design (Touchdisplay 2.0), other units -----------------------------
_ALL_SCREENS = {s.name: s for s in regions.SCREENS + regions.ENUM_SCREENS}


@pytest.mark.parametrize(
    "screenshot", sorted(f for f in os.listdir(_SCREENS) if "screensaver" not in f)
)
def test_dark_design_detected(screenshot):
    image = _shot(screenshot)
    if image.size == (640, 480):
        assert theme.is_dark(image) is screenshot.startswith("dark-")


def test_connecting_bar_detected():
    shots = [f for f in os.listdir(_SCREENS) if _shot(f).size == (640, 480)]
    assert sorted(f for f in shots if theme.is_connecting(_shot(f))) == [
        # The same bar, but "Fernzugriff"; see test_remote_access_detected.
        "dark-bwp-consumption-de.png",
        "dark-bwp-heat-yield-de.png",
        "dark-system-overview-connecting-de.png",
        "dark-viessmann-connecting-de.png",
    ]


def test_remote_access_detected():
    reader = _load_reader()
    shots = [f for f in os.listdir(_SCREENS) if _shot(f).size == (640, 480)]
    assert sorted(f for f in shots if reader._remote_access(_shot(f))) == [
        "dark-bwp-consumption-de.png",
        "dark-bwp-heat-yield-de.png",
    ]


def test_page_up_arrow_detected():
    reader = _load_reader()
    landmarks = reader.load_landmarks()
    shots = [f for f in os.listdir(_SCREENS) if _shot(f).size == (640, 480)]
    assert sorted(f for f in shots if reader._page_up_showing(_shot(f), landmarks)) == [
        "bwp-consumption-991-de.png",
        "bwp-consumption-de.png",
        "dark-bwp-consumption-de.png",
        "dark-hotwater-b-de.png",
        "dark-viessmann-connecting-de.png",
        "heating-circuit-1b.png",
        "hotwater-b.png",
    ]


class _MappedPanel:
    """Follows a map of ``(tab, menu cell) -> screenshot``; a tap on Settings
    opens the PIN dialog. ``ignore`` counts tab taps lost while connecting."""

    def __init__(self, reader, monkeypatch, homes, screens, settings, ignore=0):
        self.homes, self.screens, self.settings = homes, screens, settings
        self.tab, self.shot, self.awake = TAB_BWP, homes[TAB_BWP], False
        self.ignore, self.taps, self.connecting = ignore, [], 0
        monkeypatch.setattr(reader, "capture_once", self._capture)
        monkeypatch.setattr(reader, "tap_once", self._tap)
        monkeypatch.setattr(reader.time, "sleep", lambda s: None)

    def _tap(self, host, port, x, y, settle=0):
        self.taps.append((self.tab, (x, y)))
        if not self.awake:
            self.awake = True
        elif (x, y) in self.homes:
            if self.ignore:
                self.ignore -= 1
                return
            self.tab, self.shot = (x, y), self.homes[(x, y)]
        elif y == 45:
            cell = x // 80
            if cell == self.settings[self.tab]:
                self.shot = "dark-modal-pin-de.png"
            else:
                self.shot = self.screens.get((self.tab, cell), self.homes[self.tab])

    def _capture(self, host, port):
        from types import SimpleNamespace

        im = _shot(self.shot if self.awake else "screensaver-analog.png")
        return SimpleNamespace(width=im.width, height=im.height, rgb=im.tobytes())


def _read_mapped(monkeypatch, overview, stove_cell, settings_cell, **kwargs):
    reader = _load_reader()
    panel = _MappedPanel(
        reader,
        monkeypatch,
        homes={
            TAB_EOS: "dark-eos-stove-de.png",
            TAB_HEIZUNG: overview,
            TAB_BWP: "dark-bwp-sensors-de.png",
        },
        screens={
            (TAB_BWP, 4): "dark-bwp-status-de.png",
            (TAB_HEIZUNG, stove_cell): "dark-fireplace-de.png",
        },
        settings={TAB_EOS: 4, TAB_HEIZUNG: settings_cell, TAB_BWP: 6},
        **kwargs,
    )
    values = reader.read_all(
        "h", 0, ocr=ocr.GlyphOcr.load(_GLYPHS), enum_matcher=enums.EnumMatcher.load()
    )
    return panel, values


# Values on the screenshots shared by both panels below.
_DARK_COMMON = {
    "bwp_cop": 3.5,
    "bwp_flow_rate": 17.3,
    "bwp_flow_temp": 38.0,
    "bwp_return_temp": 34.0,
    "bwp_air_intake_temp": 3.0,
    "bwp_heating_power": 4.7,
    "bwp_pressure_high": 12.0,
    "bwp_pressure_low": 2.0,
    "stove_flow_temp": 63.2,
    "stove_return_temp": 60.3,
    "combustion_chamber_temp": 438.0,
    "stove_power": 5.3,
    "stove_yield_today": 11.8,
    "stove_state": "burn_off",
    "bwp_status": "standby",
    "bwp_mode": "heating",
    "bwp_defrost": "off",
    "bwp_running": True,
    "stove_pump": True,
    # Not on any screenshot, so the simulated panel never shows them.
    "hk1_flow_set": None,
    "hk1_flow_actual": None,
    "hk1_return_actual": None,
    "hk1_flow_rate": None,
    "dhw_set_temp": None,
    "bwp_heat_today": None,
    "bwp_energy_today": None,
    "bwp_energy_total": None,
}


@pytest.mark.parametrize("ignore", [0, 1])
def test_dark_design_with_solar(monkeypatch, ignore):
    """Issue #9. ``ignore``: the panel loses a tab tap, as it did there."""
    panel, values = _read_mapped(
        monkeypatch, "dark-system-overview-de.png", 2, 6, ignore=ignore
    )
    assert values == {
        **_DARK_COMMON,
        "outdoor_temp": 4.0,
        "solar_pv_power": 0.0,
        "fireplace_power": 5.7,
        "buffer_top_temp": 41.0,
        "buffer_middle_temp": 29.0,
        "buffer_bottom_temp": 28.0,
        "buffer_pressure": 1.4,
    }


def test_dark_design_without_solar_follows_moved_icons(monkeypatch):
    """Issue #10: no Solar-PV icon, so Settings sits where Water is expected."""
    panel, values = _read_mapped(
        monkeypatch, "dark-system-overview-no-solar-de.png", 1, 5
    )
    assert values == {
        **_DARK_COMMON,
        "outdoor_temp": 4.0,
        "solar_pv_power": None,  # nothing there; an empty box is not a number
        "fireplace_power": None,  # shows "34 °C", not kW
        "buffer_top_temp": 48.0,
        "buffer_middle_temp": 38.0,
        "buffer_bottom_temp": 25.0,
        "buffer_pressure": 1.5,
    }
    assert (TAB_HEIZUNG, (440, 45)) not in panel.taps  # Settings
    assert (TAB_HEIZUNG, (120, 45)) in panel.taps  # stove, one place to the left
    assert (TAB_HEIZUNG, (360, 45)) in panel.taps  # water


def test_waits_while_the_panel_is_connecting(monkeypatch):
    from types import SimpleNamespace

    reader = _load_reader()
    buttons = reader.load_buttons()
    frames = iter(
        [_shot("dark-system-overview-connecting-de.png")] * 2
        + [_shot("dark-system-overview-de.png"), _shot("dark-bwp-status-de.png")]
    )
    log = []

    def capture(host, port):
        im = next(frames)
        log.append("connecting" if theme.is_connecting(im) else "ready")
        return SimpleNamespace(width=im.width, height=im.height, rgb=im.tobytes())

    monkeypatch.setattr(reader, "capture_once", capture)
    monkeypatch.setattr(reader, "tap_once", lambda *a, **k: log.append("tap"))
    monkeypatch.setattr(reader.time, "sleep", lambda s: None)
    start = _shot("dark-system-overview-connecting-de.png")
    reader._tap_tab("h", 0, TAB_BWP, start, buttons, "x", 0)
    assert log == ["connecting", "connecting", "ready", "tap", "ready"]


def test_dark_german_dialog_is_dismissed_before_navigating(monkeypatch):
    reader = _load_reader()
    panel = _MappedPanel(
        reader, monkeypatch,
        homes=dict.fromkeys((TAB_EOS, TAB_HEIZUNG, TAB_BWP), "dark-modal-pin-de.png"),
        screens={}, settings={},
    )
    with pytest.raises(reader.ModalPresentError):
        reader.read_all("h", 0, ocr=None)
    assert [tap for _, tap in panel.taps] == [_WAKE_TAP, (410, 412)]  # only "esc"


def test_screen_behind_a_dialog_is_not_confirmed(monkeypatch):
    from types import SimpleNamespace

    reader = _load_reader()
    im = _shot("dark-modal-pin-de.png")
    frame = SimpleNamespace(width=im.width, height=im.height, rgb=im.tobytes())
    monkeypatch.setattr(reader, "capture_once", lambda h, p: frame)
    screen = _ALL_SCREENS["system_overview"]
    _, confirmed = reader._navigate_and_capture(
        "h", 0, (), 0, screen.landmark, reader.load_landmarks(), screen.name, im, {}
    )
    assert confirmed is False


def test_dialog_not_seen_on_other_screens():
    reader = _load_reader()
    landmarks = reader.load_landmarks()
    shots = [f for f in os.listdir(_SCREENS) if _shot(f).size == (640, 480)]
    assert sorted(f for f in shots if reader._modal_present(_shot(f), landmarks)) == [
        "dark-modal-pin-de.png", "modal-pin.png",
    ]


class _TwoHeatSources:
    """Issue #9: the BWP icon opens the oil boiler, the heat pump is one page up.

    While ``connecting`` frames remain after a tap on the Heizung tab, the panel
    ignores taps. With ``remote_after``, someone opens the BRUNNER app after that
    many taps.
    """

    _NEXT = {
        ("overview", (280, 45)): "viessmann",
        ("viessmann", (48, 139)): "pump",
        ("pump", (497, 398)): "yield",
        ("yield", (48, 398)): "consumption",
    }
    _SHOTS = {
        "eos": "dark-eos-stove-de.png",
        "overview": "dark-system-overview-de.png",
        "viessmann": "dark-viessmann-connecting-de.png",
        "pump": "dark-heat-pump-de.png",
        "yield": "dark-bwp-heat-yield-de.png",
        "consumption": "dark-bwp-consumption-de.png",
    }
    _BAR = (400, 450, 590, 480)

    def __init__(self, reader, monkeypatch, connecting=0, remote_after=None):
        self.page, self.awake, self.taps = "eos", False, []
        self._connecting, self._wait, self._remote_after = connecting, 0, remote_after
        monkeypatch.setattr(reader, "capture_once", self._capture)
        monkeypatch.setattr(reader, "tap_once", self._tap)
        monkeypatch.setattr(reader.time, "sleep", lambda s: None)

    def _tap(self, host, port, x, y, settle=0):
        self.taps.append((x, y))
        if not self.awake:
            self.awake = True
        elif self._wait:
            pass
        elif (x, y) == TAB_EOS:
            self.page = "eos"
        elif (x, y) == TAB_HEIZUNG:
            self.page, self._wait = "overview", self._connecting
        else:
            self.page = self._NEXT.get((self.page, (x, y)), self.page)

    def _capture(self, host, port):
        from types import SimpleNamespace

        if self.awake:
            im = _shot(self._SHOTS[self.page])
            if self._remote_after is not None and len(self.taps) >= self._remote_after:
                bar = "dark-bwp-heat-yield-de.png"
            elif self._wait:
                self._wait -= 1
                bar = "dark-system-overview-connecting-de.png"
            else:
                bar = "dark-system-overview-de.png"
            im.paste(_shot(bar).crop(self._BAR), self._BAR[:2])
        else:
            im = _shot("screensaver-analog.png")
        return SimpleNamespace(width=im.width, height=im.height, rgb=im.tobytes())


_ENERGY = tuple(
    s for s in regions.SCREENS if s.name in ("bwp_heat_yield", "bwp_consumption")
)


@pytest.mark.parametrize("connecting", [0, 3])
def test_heat_pump_energy_with_a_second_heat_source(monkeypatch, connecting):
    reader = _load_reader()
    panel = _TwoHeatSources(reader, monkeypatch, connecting)
    values = reader.read_all(
        "h", 0, ocr=ocr.GlyphOcr.load(_GLYPHS), screens=_ENERGY, enum_screens=()
    )
    assert values["bwp_heat_today"] == 0.0
    assert values["bwp_energy_today"] == 0.0
    assert values["bwp_energy_total"] == 4156.0
    # No retry: nothing was tapped while the panel ignored it.
    assert panel.taps.count(TAB_HEIZUNG) == 2


# After the wake tap, and in the middle of a poll.
@pytest.mark.parametrize("remote_after", [1, 6])
def test_poll_stops_when_the_app_takes_over(monkeypatch, remote_after):
    reader = _load_reader()
    panel = _TwoHeatSources(reader, monkeypatch, remote_after=remote_after)
    with pytest.raises(reader.PanelInUseError):
        reader.read_all("h", 0, ocr=None, screens=_ENERGY, enum_screens=())
    assert len(panel.taps) == remote_after


def test_screensaver_watch_stops_when_the_app_is_in_use(monkeypatch):
    reader = _load_reader()
    _TwoHeatSources(reader, monkeypatch, remote_after=0).awake = True
    with pytest.raises(reader.PanelInUseError):
        reader.screensaver_showing("h", 0)
