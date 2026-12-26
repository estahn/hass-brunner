"""Check that a button is where we expect it before tapping it.

On a panel with other units, a menu icon can sit in another place, and the usual
position can hold a different button (e.g. Settings instead of hot water, on a
system without Solar-PV). So every tab and menu icon is compared with a reference
image first, and only tapped if it matches. An icon is looked for along the whole
menu bar; the tabs have to be where we expect them.

References come from the screenshots in docs/screens/ (scripts/train_buttons.py).
Icons are cropped without their caption, so they don't depend on the language.
The dark design has its own references ("<name>@dark"). The comparison uses raw
brightness, without contrast stretching: a panel dimmed behind a dialog must not
match.

No package-relative imports, so tests can load it standalone.
"""

from __future__ import annotations

import os

import numpy as np
from PIL import Image

Tap = tuple[int, int]
Box = tuple[int, int, int, int]

# Tabs along the bottom: tap position -> (name, label box).
TABS: dict[Tap, tuple[str, Box]] = {
    (230, 465): ("eos", (204, 455, 258, 476)),
    (300, 465): ("heizung", (268, 455, 334, 476)),
    (370, 465): ("bwp", (344, 455, 396, 476)),
}

# Icons along the top: eight 80 px wide cells, all tapped at this height.
ICON_TAP_Y = 45
_ICON_WIDTH = 80
_ICON_CELLS = 8

# Max mean-squared brightness difference ([0,1]). The right button scores
# 0.0000 in every reference screenshot, the closest wrong icon 0.0056.
BUTTON_THRESHOLD = 0.002


def is_icon(tap: Tap) -> bool:
    return tap[1] == ICON_TAP_Y


def icon_box(tap: Tap) -> Box:
    left = tap[0] // _ICON_WIDTH * _ICON_WIDTH
    return (left + 8, 8, left + 72, 70)


# Where find_icon looks: every cell of the menu bar.
MENU_BOXES = [
    icon_box((i * _ICON_WIDTH + _ICON_WIDTH // 2, ICON_TAP_Y)) for i in range(_ICON_CELLS)
]


def icon_key(tab: Tap, tap: Tap) -> str:
    """Reference name of a menu icon; each tab has its own menu."""
    return f"icon:{TABS[tab][0]}:{tap[0] // _ICON_WIDTH}"


def tab_keys(tab: Tap) -> tuple[str, str]:
    """Reference names of a tab: it is shaded while it is the active one."""
    name = TABS[tab][0]
    return f"tab:{name}:active", f"tab:{name}:inactive"


def crop(image: Image.Image, box: Box) -> np.ndarray:
    return np.asarray(image.crop(box).convert("L"), dtype=np.uint8)


def load_buttons(path: str | None = None) -> dict[str, np.ndarray]:
    if path is None:
        path = os.path.join(os.path.dirname(__file__), "buttons.npz")
    with np.load(path) as data:
        return {k: data[k] for k in data.files}


def _score(
    image: Image.Image, box: Box, refs: dict[str, np.ndarray], key: str
) -> float:
    """Difference to the closest design's reference; inf (never tap) if none."""
    live = crop(image, box).astype(np.float32)
    best = float("inf")
    for name in (key, f"{key}@dark"):
        ref = refs.get(name)
        if ref is not None and ref.shape == live.shape:
            diff = (live - ref.astype(np.float32)) / 255.0
            best = min(best, float(np.mean(diff**2)))
    return best


def tab_visible(image: Image.Image, tab: Tap, refs: dict[str, np.ndarray]) -> bool:
    box = TABS[tab][1]
    return any(_score(image, box, refs, key) <= BUTTON_THRESHOLD for key in tab_keys(tab))


def tab_active(image: Image.Image, tab: Tap, refs: dict[str, np.ndarray]) -> bool:
    """True if ``tab`` is the one being shown."""
    active, inactive = (_score(image, TABS[tab][1], refs, key) for key in tab_keys(tab))
    return active <= BUTTON_THRESHOLD and active < inactive


def find_icon(
    image: Image.Image, tab: Tap, tap: Tap, refs: dict[str, np.ndarray]
) -> Tap | None:
    """Where the menu icon usually at ``tap`` is on this panel; None if nowhere.

    A panel leaves out the icons of units it doesn't have, which moves the others.
    """
    key = icon_key(tab, tap)
    cells = [((i * _ICON_WIDTH) + _ICON_WIDTH // 2, ICON_TAP_Y) for i in range(_ICON_CELLS)]
    for pos in (tap, *cells):  # usual place first
        if _score(image, icon_box(pos), refs, key) <= BUTTON_THRESHOLD:
            return pos
    return None
