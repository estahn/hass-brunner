"""Tie VNC capture, navigation and OCR together into a single poll.

A poll has two phases: :func:`capture_screens` drives the panel and collects one
frame per screen, then :func:`parse_screens` reads the values offline.

Kept free of Home Assistant imports so it can be exercised standalone against a
live display (see scripts/poll_once.py).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from PIL import Image

from .buttons import TABS, icon_box, icon_visible, is_icon, load_buttons, tab_visible
from .enums import EnumMatcher, landmark_matches, load_landmarks
from .ocr import GlyphOcr
from .regions import ENUM_SCREENS, SCREENS, TAB_EOS, EnumScreen, Screen
from .screensaver import is_screensaver
from .vnc import BrunnerVnc, Frame, capture_once, tap_once

_LOGGER = logging.getLogger(__name__)

# Home baseline: tap Home on the EOS tab so every screen's tap sequence starts
# from a known place.
_HOME_TAPS = (TAB_EOS, (40, 45))

# A PIN / setpoint keypad dialog left open on the panel overlays every screen and
# swallows navigation taps, so the poller would capture a frozen frame and OCR
# garbage (a 1.1-million-degree flow temp, etc.). We detect it by matching the
# modal's title bar, press its "esc" to dismiss, and skip the poll if it persists
# rather than publish nonsense. Seed the reference with scripts/train_modal.py.
MODAL_LANDMARK_KEY = "modal"
MODAL_LANDMARK_BOX = (235, 58, 410, 86)
# Clean screens score >= 0.061 against the modal title; modal frames score ~0.0.
MODAL_THRESHOLD = 0.03
# "esc" key on the centred keypad (cancel — harmless on any dialog).
_MODAL_ESC_TAP = (410, 412)


# Only scan while the clock screensaver is up (see screensaver.py).
# The first touch on the screensaver only wakes the panel. Tap the harmless EOS
# tab (the same tap the home baseline starts with) so a tap that *does* reach the
# UI underneath can't press anything that matters.
_WAKE_TAP = (230, 465)

# Waiting for a screen after the last tap of its path, in seconds: first look
# after _MIN_SETTLE, then every _POLL_STEP, giving up (and retrying) after
# _MAX_WAIT. Between the taps of a path the fixed ``settle`` applies: with 0.5 s
# a live panel lost the next tap on 3 of 9 screens.
_MIN_SETTLE = 0.3
_POLL_STEP = 0.15
_MAX_WAIT = 2.0
# Pause before looking a second time for a button that isn't there.
_RECHECK = 1.0


class ModalPresentError(RuntimeError):
    """A blocking dialog is open on the panel and could not be dismissed."""


class UnknownLayoutError(RuntimeError):
    """The panel's tabs aren't the ones we know, so tapping would be guesswork."""


class PanelInUseError(RuntimeError):
    """The screensaver isn't showing, so someone may be using the panel."""


def screensaver_showing(host: str, port: int) -> bool:
    """Passive check: one capture, no tap, so it never wakes the panel."""
    frame = capture_once(host, port)
    return is_screensaver(Image.frombytes("RGB", (frame.width, frame.height), frame.rgb))


def _landmark_refs(landmarks: dict, name: str) -> list:
    """All references for a screen: ``name`` plus per-language ``name@xx``."""
    return [v for k, v in landmarks.items() if k == name or k.startswith(name + "@")]


def _modal_present(image: Image.Image, landmarks: dict) -> bool:
    return any(
        landmark_matches(image, MODAL_LANDMARK_BOX, ref, threshold=MODAL_THRESHOLD)
        for ref in _landmark_refs(landmarks, MODAL_LANDMARK_KEY)
    )


CaptureHook = Callable[[str, Image.Image], None]


def _to_image(frame: Frame) -> Image.Image:
    return Image.frombytes("RGB", (frame.width, frame.height), frame.rgb)


def _grab(
    host: str, port: int, label: str, on_capture: CaptureHook | None, boxes: list | None = None
) -> Image.Image:
    """Capture an image and hand it to ``on_capture``.

    Only ``boxes`` are fetched, unless ``on_capture`` wants to see the frame.
    """
    image = _to_image(
        capture_once(host, port, boxes=boxes if on_capture is None else None)
    )
    if on_capture is not None:
        on_capture(label, image)
    return image


def _value_boxes(screen: Screen | EnumScreen) -> list[tuple[int, int, int, int]]:
    boxes = [region.box for region in screen.regions]
    if isinstance(screen, Screen):
        boxes += [region.box for region in screen.enum_regions]
    return boxes


def _wait_for_screen(
    vnc: BrunnerVnc, screen: Screen | EnumScreen, refs: list, full: bool
) -> tuple[Image.Image, bool]:
    """Capture until ``screen`` is fully drawn, for at most ``_MAX_WAIT`` seconds.

    The landmark alone isn't enough: a label may be drawn before the values. So
    two frames in a row must match it and agree on every value box. When time
    runs out the last frame counts if its landmark matches.

    Only the landmark and the value boxes are fetched (~0.05 s against ~1 s for
    a whole screen over Wi-Fi), unless ``full`` asks for complete frames.
    """
    boxes = _value_boxes(screen)
    deadline = time.monotonic() + _MAX_WAIT
    time.sleep(_MIN_SETTLE)
    previous: list[bytes] | None = None
    while True:
        last_chance = time.monotonic() >= deadline
        image = _to_image(vnc.capture(None if full else [screen.landmark, *boxes]))
        ok = any(landmark_matches(image, screen.landmark, ref) for ref in refs)
        current = [image.crop(box).tobytes() for box in boxes] if ok else None
        if last_chance or (ok and current == previous):
            return image, ok
        previous = current
        time.sleep(min(_POLL_STEP, max(0.0, deadline - time.monotonic())))


def _taps_from(
    current: Screen | EnumScreen, target: Screen | EnumScreen
) -> tuple[tuple[int, int], ...]:
    """The shortest path to ``target`` while ``current`` is known to be showing."""
    if not (target.taps and current.taps):
        return target.taps
    if target.shortcut is not None and target.shortcut[0] == current.name:
        return target.shortcut[1]
    # Already on the right tab: its icons stay visible on every sub-screen.
    if target.taps[0] in TABS and target.taps[0] == current.taps[0]:
        return target.taps[1:]
    return target.taps


def _button_box(tap: tuple[int, int]) -> tuple[int, int, int, int] | None:
    """Where to look before tapping, or None for buttons inside a screen."""
    if tap in TABS:
        return TABS[tap][1]
    return icon_box(tap) if is_icon(tap) else None


def _button_there(
    image: Image.Image, tab: tuple[int, int], tap: tuple[int, int], buttons: dict
) -> bool:
    if tap in TABS:
        return tab_visible(image, tap, buttons)
    return icon_visible(image, tab, tap, buttons)


def _tap_checked(
    vnc: BrunnerVnc,
    tap: tuple[int, int],
    tab: tuple[int, int],
    buttons: dict,
    name: str,
    settle: float,
    on_capture: CaptureHook | None = None,
) -> bool:
    """Tap a button, but only if it is where we expect it (see buttons.py).

    The check fetches just that button, on the connection that then taps it, so
    it is as fresh as can be. ``tab`` is the tab whose menu should be showing.
    Buttons inside a screen have no reference and are tapped unchecked.

    Returns False, without tapping, if a menu icon isn't there. Raises
    UnknownLayoutError if a tab isn't.
    """
    box = _button_box(tap)
    if box is not None and not _button_there(
        _to_image(vnc.capture([box])), tab, tap, buttons
    ):
        # Look again before giving up: the panel may be in mid-transition.
        time.sleep(_RECHECK)
        if not _button_there(_to_image(vnc.capture([box])), tab, tap, buttons):
            is_tab = tap in TABS
            if on_capture is not None:
                label = f"{name}_{'tabs' if is_tab else 'menu'}"
                on_capture(label, _to_image(vnc.capture()))
            if is_tab:
                raise UnknownLayoutError(
                    f"the {TABS[tap][0].upper()} tab isn't where this integration "
                    "expects it (different BRUNNER units or design, or a dialog is "
                    "open); not tapping any further"
                )
            return False
    vnc.tap(*tap, settle=settle)
    return True


def _tap_path(
    host: str,
    port: int,
    taps: tuple[tuple[int, int], ...],
    tab: tuple[int, int],
    buttons: dict,
    name: str,
    settle: float,
    on_capture: CaptureHook | None = None,
) -> bool:
    """Tap a sequence, one connection per tap; stop at a button that isn't there."""
    for tap in taps:
        with BrunnerVnc(host, port) as vnc:
            if not _tap_checked(vnc, tap, tab, buttons, name, settle, on_capture):
                return False
    return True


def _navigate_and_capture(
    host: str,
    port: int,
    screen: Screen | EnumScreen,
    taps: tuple[tuple[int, int], ...],
    settle: float,
    landmarks: dict,
    buttons: dict,
    on_capture: CaptureHook | None = None,
) -> tuple[Image.Image | None, bool]:
    """Run a tap sequence and capture; if a check fails, retry twice.

    The first attempt watches for the screen on the connection that sent the
    last tap (still one tap per connection), so it goes as fast as the panel
    draws. The retries take the full ``screen.taps`` path with fixed waits. Two of
    them, because a live panel was seen dropping the same tap twice in a row.

    Returns ``(image, confirmed)``. ``confirmed`` is False when a menu icon wasn't
    where we expect it, or the screen's landmark never matched: the image is then
    missing or some *other* screen, and reading its regions would publish that
    screen's numbers under the wrong names.
    """
    name = screen.name
    refs = _landmark_refs(landmarks, name) if screen.landmark is not None else []
    boxes = _value_boxes(screen) + ([screen.landmark] if refs else [])
    tab = screen.taps[0] if screen.taps else TAB_EOS
    image = None
    for attempt, path in enumerate((taps, screen.taps, screen.taps), start=1):
        # Without a landmark there is nothing to watch for: use fixed waits.
        watch = attempt == 1 and bool(refs) and bool(path)
        lead = path[:-1] if watch else path
        if not _tap_path(host, port, lead, tab, buttons, name, settle, on_capture):
            _LOGGER.debug("Brunner: menu icon for %s not found (attempt %d)", name, attempt)
            continue
        if watch:
            with BrunnerVnc(host, port) as vnc:
                if not _tap_checked(vnc, path[-1], tab, buttons, name, 0, on_capture):
                    _LOGGER.debug("Brunner: menu icon for %s not found", name)
                    continue
                image, ok = _wait_for_screen(vnc, screen, refs, full=on_capture is not None)
            if on_capture is not None:
                on_capture(name, image)
        else:
            label = name + ("", "_retry", "_retry2")[attempt - 1]
            image = _grab(host, port, label, on_capture, boxes)
            ok = not refs or any(
                landmark_matches(image, screen.landmark, ref) for ref in refs
            )
        if ok:
            return image, True
        _LOGGER.debug("Brunner: wrong screen for %s (attempt %d)", name, attempt)
    _LOGGER.warning(
        "Brunner: screen %s not confirmed after retry; its values are skipped", name
    )
    return image, False


@dataclass(frozen=True)
class Capture:
    """One screen's final frame, waiting to be read by :func:`parse_screens`."""

    screen: Screen | EnumScreen
    image: Image.Image | None  # None if the screen was never reached
    # False when a menu icon or the landmark never matched: the frame is missing
    # or shows some other screen, so its values must not be read.
    confirmed: bool


def capture_screens(
    host: str,
    port: int,
    settle: float = 1.0,
    screens: tuple[Screen | EnumScreen, ...] = SCREENS + ENUM_SCREENS,
    require_screensaver: bool = True,
    on_capture: CaptureHook | None = None,
) -> list[Capture]:
    """Navigate every screen and capture it, one tap per VNC connection.

    This is the part of a poll that occupies the panel, so nothing is OCR'd
    here: only the checks that steer navigation (screensaver, dialog, landmark)
    look at the pixels. The panel is back on Home when this returns.

    ``settle`` is the wait after each tap that leads towards a screen.

    ``on_capture(label, image)`` gets these frames, in capture order: the
    screensaver check, the dialog checks and the last frame of each navigation
    attempt (retries are labelled ``<screen>_retry`` and ``<screen>_retry2``). If a button isn't where
    we expect it, the frame showing that is added as ``<screen>_tabs`` or
    ``<screen>_menu``. It runs while the panel is occupied, so it
    should return quickly. Without it only the parts of a screen that get read
    are fetched, which is much faster.
    """
    landmarks = load_landmarks()
    buttons = load_buttons()
    # Only take over the panel while its screensaver is showing (nobody is using
    # it). Otherwise leave it alone; the coordinator retries shortly.
    if require_screensaver:
        image = _grab(host, port, "screensaver", on_capture)
        if not is_screensaver(image):
            raise PanelInUseError("Brunner panel is in use (no screensaver); not scanning")
        tap_once(host, port, *_WAKE_TAP, settle=1.0)
    # Before navigating, make sure the panel isn't showing a blocking dialog. Its
    # keypad eats our taps, so navigation would silently read a frozen frame.
    # Try once to dismiss it with "esc"; if it's still up, skip this poll so the
    # coordinator marks entities unavailable instead of publishing garbage.
    for attempt in (1, 2):
        image = _grab(
            host, port, f"dialog_check_{attempt}", on_capture, [MODAL_LANDMARK_BOX]
        )
        if not _modal_present(image, landmarks):
            break
        if attempt == 1:
            _LOGGER.warning(
                "Brunner: a dialog is open on the panel; pressing esc to dismiss"
            )
            tap_once(host, port, *_MODAL_ESC_TAP, settle=1.0)
    else:
        raise ModalPresentError(
            "a dialog is open on the Brunner panel; skipping poll to avoid misreads"
        )
    # Nothing has been tapped in the UI so far. From here on, every tab and menu
    # icon is checked before it is tapped (see buttons.py).
    _tap_path(host, port, _HOME_TAPS, TAB_EOS, buttons, "home", 0.5, on_capture)
    captures: list[Capture] = []
    for screen in screens:
        taps = screen.taps
        if captures and captures[-1].confirmed:
            taps = _taps_from(captures[-1].screen, screen)
        image, ok = _navigate_and_capture(
            host, port, screen, taps, settle, landmarks, buttons, on_capture
        )
        captures.append(Capture(screen, image, ok))
    # Return the panel to a neutral Home screen for the local user.
    try:
        _tap_path(host, port, _HOME_TAPS, TAB_EOS, buttons, "home", 0.3, on_capture)
    except UnknownLayoutError:  # e.g. a dialog just opened; the frames are fine
        _LOGGER.debug("Brunner: tabs not visible after the poll; not going Home")
    return captures


def parse_screens(
    captures: list[Capture], ocr: GlyphOcr, enum_matcher: EnumMatcher
) -> dict[str, object]:
    """Read the values from captured frames; needs no connection to the panel.

    Returns a flat ``{sensor_key: value}`` dict (numbers, enum strings, and the
    derived ``bwp_running`` / ``stove_pump`` bools). Unreadable regions, and all
    regions of an unconfirmed screen, map to None.
    """
    values: dict[str, object] = {}
    for capture in captures:
        screen, image, ok = capture.screen, capture.image, capture.confirmed
        if isinstance(screen, Screen):
            regions, enum_regions = screen.regions, screen.enum_regions
        else:
            regions, enum_regions = (), screen.regions
        for region in regions:
            num = (
                ocr.read_number(image, region.box, region.invert, region.thousands)
                if ok
                else None
            )
            values[region.key] = (
                round(num * region.scale, 2) if num is not None else None
            )
        for er in enum_regions:
            values[er.key] = enum_matcher.match(image, er.box, er.field) if ok else None
    # Derived: the heat pump is running when it moves water / makes heat. This is
    # more reliable than OCR'ing the tiny fan/compressor pills.
    flow_rate = values.get("bwp_flow_rate")
    heat_power = values.get("bwp_heating_power")
    if isinstance(flow_rate, (int, float)) or isinstance(heat_power, (int, float)):
        values["bwp_running"] = bool((flow_rate or 0) > 0 or (heat_power or 0) > 0)
    else:
        values["bwp_running"] = None
    # The stove's charging pump runs iff it is transferring heat to the buffer,
    # i.e. stove power > 0 (pump off <-> power 0, confirmed on the Fireplace screen).
    stove_p = values.get("stove_power")
    values["stove_pump"] = (
        bool(stove_p > 0) if isinstance(stove_p, (int, float)) else None
    )
    return values
