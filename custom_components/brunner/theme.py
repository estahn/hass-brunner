"""Light and dark display design.

Both designs draw the same text at the same pixels and only swap the colours, so
an inverted dark frame matches the references seeded from the light design. That
covers text (landmarks and states); the menu icons are drawn differently and have
their own dark references (see buttons.py).

No package-relative imports, so tests can load it standalone.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageOps

# Median brightness. Measured: light screens >= 241 (127 dimmed behind a dialog),
# dark screens <= 52.
_DARK_MEDIAN = 90

# The clock in the bottom bar is replaced by an orange "Verbindungsaufbau"
# (connecting) bar while the display loads a unit. It ignores tab taps meanwhile.
_CONNECTING_BOX = (410, 458, 480, 470)


def is_dark(image: Image.Image) -> bool:
    return float(np.median(np.asarray(image.convert("L")))) < _DARK_MEDIAN


def as_light(image: Image.Image) -> Image.Image:
    """The frame with dark text on a light background, whatever the design."""
    return ImageOps.invert(image.convert("RGB")) if is_dark(image) else image


def is_connecting(image: Image.Image) -> bool:
    """True while the display shows its orange "connecting" bar."""
    crop = np.asarray(image.crop(_CONNECTING_BOX).convert("RGB"), dtype=np.uint8)
    red, green, blue = np.median(crop.reshape(-1, 3), axis=0)
    return bool(red > 180 and 90 < green < 190 and blue < 70)
