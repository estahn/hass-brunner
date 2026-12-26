"""Tie VNC capture, navigation and OCR together into a single poll.

Kept free of Home Assistant imports so it can be exercised standalone against a
live display (see scripts/poll_once.py).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from PIL import Image

from .buttons import TABS, icon_visible, is_icon, load_buttons, tab_visible
from .enums import EnumMatcher, landmark_matches, load_landmarks
from .ocr import GlyphOcr
from .regions import ENUM_SCREENS, SCREENS, TAB_EOS, EnumScreen, Screen
from .screensaver import is_screensaver
from .vnc import capture_once, tap_once

_LOGGER = logging.getLogger(__name__)

# Home baseline: tap Home on the EOS tab so every screen's tap sequence starts
# from a known place.
_HOME_ICON = (40, 45)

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


def _grab(host: str, port: int, label: str, on_capture: CaptureHook | None) -> Image.Image:
    """Capture the framebuffer as an image and hand it to ``on_capture``."""
    frame = capture_once(host, port)
    image = Image.frombytes("RGB", (frame.width, frame.height), frame.rgb)
    if on_capture is not None:
        on_capture(label, image)
    return image


def _tap_tab(host, port, tab, image, buttons, label, settle, on_capture=None):
    """Tap a bottom tab, but only if it is where we expect it.

    ``image`` is the latest frame (the tabs look the same on every screen).
    Returns the frame after the tap. Raises UnknownLayoutError, without tapping,
    if the tab isn't there.
    """
    if not tab_visible(image, tab, buttons):
        # Look again before giving up: the frame may be from mid-transition.
        time.sleep(settle)
        image = _grab(host, port, f"{label}_tabs", on_capture)
        if not tab_visible(image, tab, buttons):
            raise UnknownLayoutError(
                f"the {TABS[tab][0].upper()} tab isn't where this integration expects "
                "it (different BRUNNER units or design, or a dialog is open); not "
                "tapping any further"
            )
    tap_once(host, port, *tab, settle=settle)
    return _grab(host, port, f"{label}_menu", on_capture)


def _go_home(host, port, image, buttons, settle, on_capture=None):
    """Leave the panel on the EOS tab's Home screen. Returns the latest frame."""
    image = _tap_tab(host, port, TAB_EOS, image, buttons, "home", settle, on_capture)
    if icon_visible(image, TAB_EOS, _HOME_ICON, buttons):
        tap_once(host, port, *_HOME_ICON, settle=settle)
    return image


def _run_taps(host, port, taps, image, buttons, name, settle, on_capture=None):
    """Run a screen's tap sequence, checking each tab and menu icon first.

    Returns ``(image, done)``. ``done`` is False if a menu icon wasn't where we
    expect it; the rest of the sequence is then not tapped.
    """
    tab = None
    for tap in taps:
        if tap in TABS:
            tab = tap
            image = _tap_tab(host, port, tab, image, buttons, name, settle, on_capture)
            continue
        if is_icon(tap) and (
            tab is None or not icon_visible(image, tab, tap, buttons)
        ):
            return image, False
        tap_once(host, port, *tap, settle=settle)
    return image, True


def _navigate_and_capture(
    host, port, taps, settle, landmark_box, landmarks, name, image, buttons,
    on_capture=None,
):
    """Run a tap sequence and capture; if a check fails, retry once.

    ``image`` is the latest frame, used to check the first button.

    Returns ``(image, confirmed)``. ``confirmed`` is False when a menu icon wasn't
    where we expect it, or the screen's landmark never matched: the image is then
    some *other* screen, and reading its regions would publish that screen's
    numbers under the wrong names.
    """
    refs = _landmark_refs(landmarks, name)
    for attempt in (1, 2):
        image, done = _run_taps(
            host, port, taps, image, buttons, name, settle, on_capture
        )
        if not done:
            _LOGGER.debug(
                "Brunner: menu icon for %s not found (attempt %d)", name, attempt
            )
            continue
        label = name if attempt == 1 else f"{name}_retry"
        image = _grab(host, port, label, on_capture)
        if landmark_box is None or not refs:
            return image, True
        if any(landmark_matches(image, landmark_box, ref) for ref in refs):
            return image, True
        _LOGGER.debug("Brunner: wrong screen for %s (attempt %d), retrying", name, attempt)
    _LOGGER.warning(
        "Brunner: screen %s not confirmed after retry; its values are skipped", name
    )
    return image, False


def read_all(
    host: str,
    port: int,
    ocr: GlyphOcr,
    enum_matcher: EnumMatcher | None = None,
    settle: float = 1.0,
    screens: tuple[Screen, ...] = SCREENS,
    enum_screens: tuple[EnumScreen, ...] = ENUM_SCREENS,
    on_screen: Callable[[str, Image.Image], None] | None = None,
    require_screensaver: bool = True,
    on_capture: CaptureHook | None = None,
) -> dict[str, object]:
    """Navigate every screen and read its regions, one tap per VNC connection.

    Returns a flat ``{sensor_key: value}`` dict (numbers, enum strings, and a
    derived ``bwp_running`` bool). Unreadable regions map to None.

    ``on_screen(name, image)`` gets the final frame of each screen read.
    ``on_capture(label, image)`` gets *every* frame, in capture order: the
    screensaver check, the dialog checks, the menu of each tab tapped
    (``<screen>_menu``) and each navigation attempt (a retry is labelled
    ``<screen>_retry``). Used to save screenshots per run.
    """
    landmarks = load_landmarks()
    buttons = load_buttons()
    values: dict[str, object] = {}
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
        image = _grab(host, port, f"dialog_check_{attempt}", on_capture)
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
    image = _go_home(host, port, image, buttons, 0.5, on_capture)
    for screen in screens:
        image, ok = _navigate_and_capture(
            host, port, screen.taps, settle, screen.landmark, landmarks, screen.name,
            image, buttons, on_capture,
        )
        if on_screen is not None:
            on_screen(screen.name, image)
        for region in screen.regions:
            num = (
                ocr.read_number(image, region.box, region.invert, region.thousands)
                if ok
                else None
            )
            values[region.key] = (
                round(num * region.scale, 2) if num is not None else None
            )
        if enum_matcher is not None:
            for er in screen.enum_regions:
                values[er.key] = enum_matcher.match(image, er.box, er.field) if ok else None
    if enum_matcher is not None:
        for screen in enum_screens:
            image, ok = _navigate_and_capture(
                host, port, screen.taps, settle, screen.landmark, landmarks, screen.name,
                image, buttons, on_capture,
            )
            if on_screen is not None:
                on_screen(screen.name, image)
            for region in screen.regions:
                values[region.key] = (
                    enum_matcher.match(image, region.box, region.field) if ok else None
                )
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
    # Return the panel to a neutral Home screen for the local user.
    try:
        _go_home(host, port, image, buttons, 0.3, on_capture)
    except UnknownLayoutError:  # e.g. a dialog just opened; the values are fine
        _LOGGER.debug("Brunner: tabs not visible after the poll; not going Home")
    return values
