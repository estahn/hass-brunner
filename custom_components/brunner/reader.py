"""Tie VNC capture, navigation and OCR together into a single poll.

Kept free of Home Assistant imports so it can be exercised standalone against a
live display (see scripts/poll_once.py).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from functools import lru_cache

from PIL import Image

from .buttons import TABS, find_icon, is_icon, load_buttons, tab_active, tab_visible
from .enums import EnumMatcher, landmark_matches, load_landmarks
from .ocr import GlyphOcr
from .regions import (
    ENUM_SCREENS,
    PAGE_UP,
    PAGE_UP_BOX,
    SCREENS,
    TAB_EOS,
    EnumScreen,
    Region,
    Screen,
)
from .screensaver import is_screensaver
from .theme import as_light, is_connecting, is_dark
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


# The orange bar reads "Fernzugriff" while someone uses the panel remotely with the
# BRUNNER app. The same bar says "Verbindungsaufbau" while the panel is connecting.
REMOTE_LANDMARK_KEY = "remote_access"
REMOTE_LANDMARK_BOX = (490, 458, 580, 472)

# The scroll arrow scores 0.000 in the dark design and 0.019 in the light one,
# everything else >= 0.13. No system seen so far has more than two pages.
PAGE_UP_LANDMARK_KEY = "page_up"
_PAGE_UP_THRESHOLD = 0.04
_PAGE_UP_TRIES = 3

# While the panel shows "connecting", and for a moment after, it ignores taps.
# Look again this often, this many times, before giving up on it.
_WAIT_STEP = 1.0
_CONNECTING_TRIES = 10
_TAB_TRIES = 4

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
    """Someone is, or may be, using the panel: at the display or with the app."""


def screensaver_showing(host: str, port: int) -> bool:
    """Passive check: one capture, no tap, so it never wakes the panel.

    Raises PanelInUseError if the BRUNNER app is using the panel.
    """
    return is_screensaver(_grab(host, port, "screensaver", None))


def _landmark_refs(landmarks: dict, name: str) -> list:
    """All references for a screen: ``name`` plus per-language ``name@xx``."""
    return [v for k, v in landmarks.items() if k == name or k.startswith(name + "@")]


@lru_cache(maxsize=1)
def _remote_refs() -> list:
    return _landmark_refs(load_landmarks(), REMOTE_LANDMARK_KEY)


def _remote_access(image: Image.Image) -> bool:
    """True while the panel says that someone is using it with the app."""
    return is_connecting(image) and any(
        landmark_matches(image, REMOTE_LANDMARK_BOX, ref) for ref in _remote_refs()
    )


def _page_up_showing(image: Image.Image, landmarks: dict) -> bool:
    view = as_light(image)
    return any(
        landmark_matches(view, PAGE_UP_BOX, ref, threshold=_PAGE_UP_THRESHOLD)
        for ref in _landmark_refs(landmarks, PAGE_UP_LANDMARK_KEY)
    )


def _modal_present(image: Image.Image, landmarks: dict) -> bool:
    image = as_light(image)
    return any(
        landmark_matches(image, MODAL_LANDMARK_BOX, ref, threshold=MODAL_THRESHOLD)
        for ref in _landmark_refs(landmarks, MODAL_LANDMARK_KEY)
    )


CaptureHook = Callable[[str, Image.Image], None]


def _grab(host: str, port: int, label: str, on_capture: CaptureHook | None) -> Image.Image:
    """Capture the framebuffer as an image and hand it to ``on_capture``.

    Raises PanelInUseError if the BRUNNER app is using the panel, which ends the
    poll before its next tap.
    """
    frame = capture_once(host, port)
    image = Image.frombytes("RGB", (frame.width, frame.height), frame.rgb)
    if on_capture is not None:
        on_capture(label, image)
    if _remote_access(image):
        raise PanelInUseError("the BRUNNER app is using the panel; not scanning")
    return image


def _grab_until(host, port, label, on_capture, tries, accept):
    """Capture until ``accept(image)``, at most ``tries`` times. Only the last
    frame is handed to ``on_capture``."""
    for attempt in range(1, tries + 1):
        image = _grab(host, port, label, None)
        if accept(image) or attempt == tries:
            break
        time.sleep(_WAIT_STEP)
    if on_capture is not None:
        on_capture(label, image)
    return image


def _wait_connected(host, port, image, label, on_capture):
    """Wait while the panel is connecting. Returns the latest frame."""
    if not is_connecting(image):
        return image
    return _grab_until(
        host, port, f"{label}_connecting", on_capture, _CONNECTING_TRIES,
        lambda im: not is_connecting(im),
    )


def _read_region(ocr: GlyphOcr, image: Image.Image, dark: bool, region: Region):
    invert = region.invert or (dark and not region.inset)
    if region.not_celsius:
        x0, y0, x1, y1 = region.box
        if ocr.has_degree_sign(image, (x0, y0, x1 + 30, y1), invert):
            return None
    num = ocr.read_number(image, region.box, invert, region.thousands)
    return round(num * region.scale, 2) if num is not None else None


def _tap_tab(host, port, tab, image, buttons, label, settle, on_capture=None):
    """Tap a bottom tab, but only if it is where we expect it.

    ``image`` is the latest frame (the tabs look the same on every screen).
    Returns the frame after the tap, which may still show another tab if the panel
    ignored it. Raises UnknownLayoutError, without tapping, if the tab isn't there.
    """
    image = _wait_connected(host, port, image, label, on_capture)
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
    image = _grab_until(
        host, port, f"{label}_menu", on_capture, _TAB_TRIES,
        lambda im: tab_active(im, tab, buttons),
    )
    # Switching tabs can start connecting; a menu icon tapped meanwhile is ignored.
    return _wait_connected(host, port, image, label, on_capture)


def _scroll_to_top(host, port, landmarks, name, settle, on_capture=None):
    """Scroll up to the first page. Returns the latest frame."""
    for _ in range(_PAGE_UP_TRIES):
        image = _grab(host, port, f"{name}_page", on_capture)
        image = _wait_connected(host, port, image, name, on_capture)
        if not _page_up_showing(image, landmarks):
            break
        tap_once(host, port, *PAGE_UP, settle=settle)
    return image


def _go_home(host, port, image, buttons, settle, on_capture=None):
    """Leave the panel on the EOS tab's Home screen. Returns the latest frame."""
    image = _tap_tab(host, port, TAB_EOS, image, buttons, "home", settle, on_capture)
    home = find_icon(image, TAB_EOS, _HOME_ICON, buttons)
    if home is not None:
        tap_once(host, port, *home, settle=settle)
    return image


def _run_taps(
    host, port, taps, image, buttons, landmarks, name, settle, on_capture=None
):
    """Run a screen's tap sequence, checking each tab and menu icon first.

    A menu icon that moved is tapped where it is now. Returns ``(image, done)``.
    ``done`` is False if the panel didn't switch to the tab or its menu doesn't
    have the icon; the rest of the sequence is then not tapped.
    """
    tab = None
    for tap in taps:
        if tap in TABS:
            tab = tap
            image = _tap_tab(host, port, tab, image, buttons, name, settle, on_capture)
            if not tab_active(image, tab, buttons):
                return image, False
            continue
        if tap == PAGE_UP:
            image = _scroll_to_top(host, port, landmarks, name, settle, on_capture)
            continue
        if is_icon(tap):
            tap = find_icon(image, tab, tap, buttons) if tab is not None else None
            if tap is None:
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
    found, or the screen's landmark never matched: the image is then
    some *other* screen, and reading its regions would publish that screen's
    numbers under the wrong names.
    """
    refs = _landmark_refs(landmarks, name)
    for attempt in (1, 2):
        image, done = _run_taps(
            host, port, taps, image, buttons, landmarks, name, settle, on_capture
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
        view = as_light(image)
        # A dialog only dims the screen behind it, so the landmark can still match.
        if not _modal_present(image, landmarks) and any(
            landmark_matches(view, landmark_box, ref) for ref in refs
        ):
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
    ``on_capture(label, image)`` gets every frame acted on, in capture order: the
    screensaver check, the dialog checks, the menu of each tab tapped
    (``<screen>_menu``), a page that may have to be scrolled up
    (``<screen>_page``), a wait for the panel to connect
    (``<screen>_connecting``) and each navigation attempt (a retry is labelled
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
        dark, view = is_dark(image), as_light(image)
        for region in screen.regions:
            values[region.key] = _read_region(ocr, image, dark, region) if ok else None
        if enum_matcher is not None:
            for er in screen.enum_regions:
                values[er.key] = enum_matcher.match(view, er.box, er.field) if ok else None
    if enum_matcher is not None:
        for screen in enum_screens:
            image, ok = _navigate_and_capture(
                host, port, screen.taps, settle, screen.landmark, landmarks, screen.name,
                image, buttons, on_capture,
            )
            if on_screen is not None:
                on_screen(screen.name, image)
            view = as_light(image)
            for region in screen.regions:
                values[region.key] = (
                    enum_matcher.match(view, region.box, region.field) if ok else None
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
