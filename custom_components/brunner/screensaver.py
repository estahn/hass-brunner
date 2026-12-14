"""Detect the touchdisplay's clock screensaver.

The panel blanks to a white digital clock on black after ~1 minute without a
touch. Scanning only while it shows means nobody is using the display, so the
poller's taps never fight a person. The normal UI is light grey/white, so
"almost all pixels near-black, a few bright" separates the two cleanly and
doesn't depend on where (or in which style) the clock is drawn.

No package-relative imports, so tests can load it standalone.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

SCREENSAVER_DARK_FRACTION = 0.85  # measured: clock 0.99, normal UI < 0.01
_DARK_LEVEL = 40  # max(R,G,B) below this counts as black
_BRIGHT_LEVEL = 200


def is_screensaver(image: Image.Image) -> bool:
    """True when the frame is the clock screensaver (near-black + some ink)."""
    arr = np.asarray(image.convert("RGB"), dtype=np.uint8)
    peak = arr.max(axis=2)
    dark = float((peak < _DARK_LEVEL).mean())
    bright = float((peak > _BRIGHT_LEVEL).mean())
    return dark >= SCREENSAVER_DARK_FRACTION and bright > 0.001
