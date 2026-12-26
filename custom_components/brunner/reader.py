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

from .enums import EnumMatcher, landmark_matches, load_landmarks
from .ocr import GlyphOcr
from .regions import ENUM_SCREENS, SCREENS, TABS, EnumScreen, Screen
from .screensaver import is_screensaver
from .vnc import BrunnerVnc, Frame, capture_once, tap_once

_LOGGER = logging.getLogger(__name__)

# Home baseline: tap Home on the EOS tab so every screen's tap sequence starts
# from a known place.
_HOME_TAPS = ((230, 465), (40, 45))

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


class ModalPresentError(RuntimeError):
    """A blocking dialog is open on the panel and could not be dismissed."""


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
    if target.shortcut is not None and target.shortcut[0] == current.name:
        return target.shortcut[1]
    # Already on the right tab: its icons stay visible on every sub-screen.
    if target.taps[0] in TABS and target.taps[0] == current.taps[0]:
        return target.taps[1:]
    return target.taps


def _navigate_and_capture(
    host: str,
    port: int,
    screen: Screen | EnumScreen,
    taps: tuple[tuple[int, int], ...],
    settle: float,
    landmarks: dict,
    on_capture: CaptureHook | None = None,
) -> tuple[Image.Image, bool]:
    """Run a tap sequence and capture; if a landmark check fails, retry once.

    The first attempt watches for the screen on the connection that sent the
    last tap (still one tap per connection), so it goes as fast as the panel
    draws. The retry takes the full ``screen.taps`` path with fixed waits.

    Returns ``(image, confirmed)``. ``confirmed`` is False when the screen's
    landmark never matched: the image is then some *other* screen, and reading
    its regions would publish that screen's numbers under the wrong names.
    """
    name = screen.name
    refs = _landmark_refs(landmarks, name)
    if screen.landmark is None or not refs:
        # Nothing to recognise the screen by, so only a fixed wait will do.
        for tap in screen.taps:
            tap_once(host, port, *tap, settle=settle)
        return _grab(host, port, name, on_capture, _value_boxes(screen)), True

    for tap in taps[:-1]:
        tap_once(host, port, *tap, settle=settle)
    with BrunnerVnc(host, port) as vnc:
        vnc.tap(*taps[-1], settle=0)
        image, ok = _wait_for_screen(vnc, screen, refs, full=on_capture is not None)
    if on_capture is not None:
        on_capture(name, image)
    if ok:
        return image, True

    _LOGGER.debug("Brunner: wrong screen for %s, retrying slowly", name)
    for tap in screen.taps:
        tap_once(host, port, *tap, settle=settle)
    boxes = [screen.landmark, *_value_boxes(screen)]
    image = _grab(host, port, f"{name}_retry", on_capture, boxes)
    if any(landmark_matches(image, screen.landmark, ref) for ref in refs):
        return image, True
    _LOGGER.warning(
        "Brunner: screen %s not confirmed after retry; its values are skipped", name
    )
    return image, False


@dataclass(frozen=True)
class Capture:
    """One screen's final frame, waiting to be read by :func:`parse_screens`."""

    screen: Screen | EnumScreen
    image: Image.Image
    # False when the landmark never matched: the frame shows some other screen,
    # so its values must not be read.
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
    attempt (a retry is labelled ``<screen>_retry``). It runs while the panel is occupied, so it
    should return quickly. Without it only the parts of a screen that get read
    are fetched, which is much faster.
    """
    landmarks = load_landmarks()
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
    for tap in _HOME_TAPS:
        tap_once(host, port, *tap, settle=0.5)
    captures: list[Capture] = []
    for screen in screens:
        taps = screen.taps
        if captures and captures[-1].confirmed:
            taps = _taps_from(captures[-1].screen, screen)
        image, ok = _navigate_and_capture(
            host, port, screen, taps, settle, landmarks, on_capture
        )
        captures.append(Capture(screen, image, ok))
    # Return the panel to a neutral Home screen for the local user.
    for tap in _HOME_TAPS:
        tap_once(host, port, *tap, settle=0.3)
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
