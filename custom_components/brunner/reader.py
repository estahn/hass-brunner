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
from dataclasses import dataclass, field
from functools import lru_cache

from PIL import Image

from .buttons import (
    MENU_BOXES,
    TABS,
    find_icon,
    icon_box,
    is_icon,
    load_buttons,
    tab_active,
    tab_visible,
)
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
from .theme import CONNECTING_BOX, as_light, is_connecting, is_dark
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
# The orange bar reads "Fernzugriff" while someone uses the panel remotely with the
# BRUNNER app. The same bar says "Verbindungsaufbau" while the panel is connecting.
REMOTE_LANDMARK_KEY = "remote_access"
REMOTE_LANDMARK_BOX = (490, 458, 580, 472)

# The scroll arrow scores 0.000 in the dark design and 0.019 in the light one,
# everything else >= 0.13. No system seen so far has more than two pages.
PAGE_UP_LANDMARK_KEY = "page_up"
_PAGE_UP_THRESHOLD = 0.04
_PAGE_UP_TRIES = 3

# The part of the bar that tells both apart. Included in every partial capture, so
# that each check before a tap notices the app.
_BAR_BOX = (CONNECTING_BOX[0], CONNECTING_BOX[1], *REMOTE_LANDMARK_BOX[2:])

# While the panel shows "connecting", and for a moment after, it ignores taps.
# Look again this often, this many times, before giving up on it.
_WAIT_STEP = 1.0
_CONNECTING_TRIES = 10
_TAB_TRIES = 4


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
    image = _to_image(capture_once(host, port))
    _stop_if_remote(image)
    return is_screensaver(image)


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


def _stop_if_remote(image: Image.Image) -> None:
    """End the poll, before its next tap, if the BRUNNER app is using the panel."""
    if _remote_access(image):
        raise PanelInUseError("the BRUNNER app is using the panel; not scanning")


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


Box = tuple[int, int, int, int]
Tap = tuple[int, int]


def _to_image(
    frame: Frame, boxes: list[Box] | None = None, blank: tuple[int, int, int] = (255, 255, 255)
) -> Image.Image:
    """The frame as an image. If only ``boxes`` were fetched, the rest is ``blank``,
    so a part nobody asked for can't be mistaken for a button or a value."""
    image = Image.frombytes("RGB", (frame.width, frame.height), frame.rgb)
    if boxes is None:
        return image
    canvas = Image.new("RGB", image.size, blank)
    for box in boxes:
        canvas.paste(image.crop(box), box[:2])
    return canvas


@dataclass
class _Panel:
    """What a poll knows about the panel it is navigating."""

    host: str
    port: int
    settle: float = 1.0
    on_capture: CaptureHook | None = None
    landmarks: dict = field(default_factory=lambda: load_landmarks())
    buttons: dict = field(default_factory=lambda: load_buttons())
    # Background of its design, for the parts of a frame that aren't fetched:
    # is_dark() and as_light() judge a frame by its overall brightness.
    blank: tuple[int, int, int] = (255, 255, 255)

    def connect(self) -> BrunnerVnc:
        return BrunnerVnc(self.host, self.port)

    def look(self, vnc: BrunnerVnc, boxes: list[Box] | None = None) -> Image.Image:
        """Capture ``boxes`` (or everything) on an open connection.

        Raises PanelInUseError if the BRUNNER app is using the panel.
        """
        if boxes is not None:
            boxes = [*boxes, _BAR_BOX]
        image = _to_image(vnc.capture(boxes), boxes, self.blank)
        _stop_if_remote(image)
        return image

    def look_connected(self, vnc: BrunnerVnc, boxes: list[Box]) -> Image.Image:
        """Like ``look``, but wait while the panel is connecting: it ignores taps."""
        image = self.look(vnc, boxes)
        for _ in range(_CONNECTING_TRIES):
            if not is_connecting(image):
                break
            time.sleep(_WAIT_STEP)
            image = self.look(vnc, boxes)
        return image

    def grab(self, label: str, boxes: list[Box] | None = None) -> Image.Image:
        """Capture on a new connection and hand the frame to ``on_capture``.

        Only ``boxes`` are fetched, unless ``on_capture`` wants to see the frame.
        Raises PanelInUseError if the BRUNNER app is using the panel.
        """
        if self.on_capture is not None:
            boxes = None
        elif boxes is not None:
            boxes = [*boxes, _BAR_BOX]
        image = _to_image(
            capture_once(self.host, self.port, boxes=boxes), boxes, self.blank
        )
        if self.on_capture is not None:
            self.on_capture(label, image)
        _stop_if_remote(image)
        return image

    def save(self, vnc: BrunnerVnc, label: str) -> None:
        """Show ``on_capture`` the whole screen, to explain a failed check."""
        if self.on_capture is not None:
            self.on_capture(label, self.look(vnc))


def _celsius_box(region: Region) -> Box:
    """The region's box, widened to include the degree sign of a temperature."""
    x0, y0, x1, y1 = region.box
    return (x0, y0, x1 + 30, y1)


def _value_boxes(screen: Screen | EnumScreen) -> list[Box]:
    if isinstance(screen, EnumScreen):
        return [region.box for region in screen.regions]
    return [
        _celsius_box(region) if region.not_celsius else region.box
        for region in screen.regions
    ] + [region.box for region in screen.enum_regions]


def _screen_showing(
    panel: _Panel, image: Image.Image, screen: Screen | EnumScreen, refs: list
) -> bool:
    # A dialog only dims the screen behind it, so the landmark can still match.
    if _modal_present(image, panel.landmarks):
        return False
    view = as_light(image)
    return any(landmark_matches(view, screen.landmark, ref) for ref in refs)


def _wait_for_screen(
    panel: _Panel, vnc: BrunnerVnc, screen: Screen | EnumScreen, refs: list
) -> tuple[Image.Image, bool]:
    """Capture until ``screen`` is fully drawn, for at most ``_MAX_WAIT`` seconds.

    The landmark alone isn't enough: a label may be drawn before the values. So
    two frames in a row must match it and agree on every value box. When time
    runs out the last frame counts if its landmark matches.

    Only the parts that get checked or read are fetched (~0.05 s against ~1 s for
    a whole screen over Wi-Fi), unless ``on_capture`` wants to see the frames.
    """
    values = _value_boxes(screen)
    boxes = (
        [screen.landmark, MODAL_LANDMARK_BOX, *values] if panel.on_capture is None else None
    )
    deadline = time.monotonic() + _MAX_WAIT
    time.sleep(_MIN_SETTLE)
    previous: list[bytes] | None = None
    while True:
        last_chance = time.monotonic() >= deadline
        image = panel.look(vnc, boxes)
        ok = _screen_showing(panel, image, screen, refs)
        current = [image.crop(box).tobytes() for box in values] if ok else None
        if last_chance or (ok and current == previous):
            return image, ok
        previous = current
        time.sleep(min(_POLL_STEP, max(0.0, deadline - time.monotonic())))


def _taps_from(
    current: Screen | EnumScreen, target: Screen | EnumScreen
) -> tuple[Tap, ...]:
    """The shortest path to ``target`` while ``current`` is known to be showing."""
    if not (target.taps and current.taps):
        return target.taps
    if target.shortcut is not None and target.shortcut[0] == current.name:
        return target.shortcut[1]
    # Already on the right tab: its icons stay visible on every sub-screen.
    if target.taps[0] in TABS and target.taps[0] == current.taps[0]:
        return target.taps[1:]
    return target.taps


def _check_tab(panel: _Panel, vnc: BrunnerVnc, tab: Tap, name: str) -> None:
    """Return once ``tab`` can be tapped; raise UnknownLayoutError if it isn't there."""
    boxes = [TABS[tab][1]]
    image = panel.look_connected(vnc, boxes)
    if tab_visible(image, tab, panel.buttons):
        return
    # Look again before giving up: the frame may be from mid-transition.
    time.sleep(_WAIT_STEP)
    if tab_visible(panel.look(vnc, boxes), tab, panel.buttons):
        return
    panel.save(vnc, f"{name}_tabs")
    raise UnknownLayoutError(
        f"the {TABS[tab][0].upper()} tab isn't where this integration expects "
        "it (different BRUNNER units or design, or a dialog is open); not "
        "tapping any further"
    )


def _locate_icon(
    panel: _Panel, vnc: BrunnerVnc, tab: Tap, icon: Tap, name: str
) -> Tap | None:
    """Where the menu icon is on this panel, or None if it can't be tapped.

    ``tab`` has to be the one showing: a panel that ignored the tap on it still
    shows another tab's menu.
    """
    for attempt in range(1, _TAB_TRIES + 1):
        # Switching tabs can start connecting.
        image = panel.look_connected(vnc, [TABS[tab][1], icon_box(icon)])
        if tab_active(image, tab, panel.buttons):
            found = find_icon(image, tab, icon, panel.buttons)
            if found is None:  # not in its usual place: look along the whole menu
                image = panel.look(vnc, [TABS[tab][1], *MENU_BOXES])
                if tab_active(image, tab, panel.buttons):
                    found = find_icon(image, tab, icon, panel.buttons)
            if found is not None:
                return found
            if attempt > 1:
                break
        if attempt < _TAB_TRIES:
            time.sleep(_WAIT_STEP)
    panel.save(vnc, f"{name}_menu")
    return None


def _tap_checked(
    panel: _Panel, vnc: BrunnerVnc, tap: Tap, tab: Tap, name: str, settle: float
) -> bool:
    """Tap a button, but only if it is there (see buttons.py).

    The check runs on the connection that then taps, so it is as fresh as can be.
    A menu icon that moved is tapped where it is now. Buttons inside a screen have
    no reference and are tapped once the panel is ready for it.

    Returns False, without tapping, if a menu icon isn't there. Raises
    UnknownLayoutError if a tab isn't.
    """
    if tap in TABS:
        _check_tab(panel, vnc, tap, name)
    elif is_icon(tap):
        found = _locate_icon(panel, vnc, tab, tap, name)
        if found is None:
            return False
        tap = found
    else:
        panel.look_connected(vnc, [])
    vnc.tap(*tap, settle=settle)
    return True


def _scroll_to_top(panel: _Panel, settle: float) -> None:
    """Scroll up to the first page, tapping the arrow only while it is showing."""
    for _ in range(_PAGE_UP_TRIES):
        with panel.connect() as vnc:
            image = panel.look_connected(vnc, [PAGE_UP_BOX])
            if not _page_up_showing(image, panel.landmarks):
                return
            vnc.tap(*PAGE_UP, settle=settle)


def _tap_path(
    panel: _Panel, taps: tuple[Tap, ...], tab: Tap, name: str, settle: float
) -> bool:
    """Tap a sequence, one connection per tap; stop at a button that isn't there."""
    for tap in taps:
        if tap == PAGE_UP:
            _scroll_to_top(panel, settle)
            continue
        with panel.connect() as vnc:
            if not _tap_checked(panel, vnc, tap, tab, name, settle):
                return False
    return True


def _navigate_and_capture(
    panel: _Panel, screen: Screen | EnumScreen, taps: tuple[Tap, ...]
) -> tuple[Image.Image | None, bool]:
    """Run a tap sequence and capture; if a check fails, retry twice.

    The first attempt watches for the screen on the connection that sent the
    last tap (still one tap per connection), so it goes as fast as the panel
    draws. The retries take the full ``screen.taps`` path with fixed waits. Two of
    them, because a live panel was seen dropping the same tap twice in a row.

    Returns ``(image, confirmed)``. ``confirmed`` is False when a menu icon wasn't
    found, or the screen's landmark never matched: the image is then
    missing or some *other* screen, and reading its regions would publish that
    screen's numbers under the wrong names.
    """
    name = screen.name
    refs = _landmark_refs(panel.landmarks, name) if screen.landmark is not None else []
    boxes = [*_value_boxes(screen), MODAL_LANDMARK_BOX]
    if refs:
        boxes.append(screen.landmark)
    tab = screen.taps[0] if screen.taps else TAB_EOS
    image = None
    for attempt, path in enumerate((taps, screen.taps, screen.taps), start=1):
        # Without a landmark there is nothing to watch for: use fixed waits.
        watch = attempt == 1 and bool(refs) and bool(path)
        lead = path[:-1] if watch else path
        if not _tap_path(panel, lead, tab, name, panel.settle):
            _LOGGER.debug("Brunner: menu icon for %s not found (attempt %d)", name, attempt)
            continue
        if watch:
            with panel.connect() as vnc:
                if not _tap_checked(panel, vnc, path[-1], tab, name, 0):
                    _LOGGER.debug("Brunner: menu icon for %s not found", name)
                    continue
                image, ok = _wait_for_screen(panel, vnc, screen, refs)
            if panel.on_capture is not None:
                panel.on_capture(name, image)
        else:
            label = name + ("", "_retry", "_retry2")[attempt - 1]
            image = panel.grab(label, boxes)
            ok = not refs or _screen_showing(panel, image, screen, refs)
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
    attempt (retries are labelled ``<screen>_retry`` and ``<screen>_retry2``). If
    a button isn't where we expect it, the frame showing that is added as ``<screen>_tabs`` or
    ``<screen>_menu``. It runs while the panel is occupied, so it
    should return quickly. Without it only the parts of a screen that get read
    are fetched, which is much faster.
    """
    panel = _Panel(host, port, settle, on_capture)
    # Only take over the panel while its screensaver is showing (nobody is using
    # it). Otherwise leave it alone; the coordinator retries shortly.
    if require_screensaver:
        image = panel.grab("screensaver")
        if not is_screensaver(image):
            raise PanelInUseError("Brunner panel is in use (no screensaver); not scanning")
        tap_once(host, port, *_WAKE_TAP, settle=1.0)
    # Before navigating, make sure the panel isn't showing a blocking dialog. Its
    # keypad eats our taps, so navigation would silently read a frozen frame.
    # Try once to dismiss it with "esc"; if it's still up, skip this poll so the
    # coordinator marks entities unavailable instead of publishing garbage.
    for attempt in (1, 2):
        image = panel.grab(f"dialog_check_{attempt}")
        if not _modal_present(image, panel.landmarks):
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
    panel.blank = (0, 0, 0) if is_dark(image) else (255, 255, 255)
    # Nothing has been tapped in the UI so far. From here on, every tab and menu
    # icon is checked before it is tapped (see buttons.py).
    _tap_path(panel, _HOME_TAPS, TAB_EOS, "home", 0.5)
    captures: list[Capture] = []
    for screen in screens:
        taps = screen.taps
        if captures and captures[-1].confirmed:
            taps = _taps_from(captures[-1].screen, screen)
        image, ok = _navigate_and_capture(panel, screen, taps)
        captures.append(Capture(screen, image, ok))
    # Return the panel to a neutral Home screen for the local user.
    try:
        _tap_path(panel, _HOME_TAPS, TAB_EOS, "home", 0.3)
    except (UnknownLayoutError, PanelInUseError) as err:
        # E.g. a dialog or the BRUNNER app just opened; the frames are fine.
        _LOGGER.debug("Brunner: not going Home after the poll: %s", err)
    return captures


def _read_region(
    ocr: GlyphOcr, image: Image.Image, dark: bool, region: Region
) -> float | None:
    invert = region.invert or (dark and not region.inset)
    if region.not_celsius and ocr.has_degree_sign(image, _celsius_box(region), invert):
        return None
    num = ocr.read_number(image, region.box, invert, region.thousands)
    return round(num * region.scale, 2) if num is not None else None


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
        dark, view = (is_dark(image), as_light(image)) if ok else (False, None)
        for region in regions:
            values[region.key] = _read_region(ocr, image, dark, region) if ok else None
        for er in enum_regions:
            values[er.key] = enum_matcher.match(view, er.box, er.field) if ok else None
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
