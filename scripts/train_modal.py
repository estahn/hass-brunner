#!/usr/bin/env python3
"""Seed the blocking-modal landmark into landmarks.npz.

When a PIN / setpoint keypad dialog is left open on the touchdisplay it overlays
every screen and swallows navigation taps, so the poller would otherwise capture
a frozen frame and OCR garbage. The reader detects this by template-matching the
modal's title bar; this script seeds that reference from a captured frame.

The reference lives alongside the per-screen navigation landmarks under the key
``MODAL_LANDMARK_KEY`` (see reader.py). Re-seed from the committed sample:

    python scripts/train_modal.py docs/screens/modal-pin.png
    python scripts/train_modal.py docs/screens/dark-modal-pin-de.png --lang de

or from a live display showing the modal:

    python scripts/train_modal.py <host> [port]
"""

from __future__ import annotations

import argparse
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "custom_components", "brunner")
)
import enums as _enums  # noqa: E402
import theme as _theme  # noqa: E402

# Mirror of the constants in reader.py (imported there as package-relative, so
# they can't be pulled in from a standalone script). Keep these in sync.
MODAL_LANDMARK_KEY = "modal"
MODAL_LANDMARK_BOX = (235, 58, 410, 86)

_NPZ = os.path.join(
    os.path.dirname(__file__), "..", "custom_components", "brunner", "landmarks.npz"
)


def _load_image(arg: str, port: int) -> Image.Image:
    if os.path.exists(arg):
        return Image.open(arg).convert("RGB")
    import vnc as _vnc  # noqa: E402  (only needed for the live path)

    fr = _vnc.capture_once(arg, port)
    return Image.frombytes("RGB", (fr.width, fr.height), fr.rgb)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("source", help="image.png or host")
    ap.add_argument("port", nargs="?", type=int, default=5900)
    ap.add_argument("--lang", help='store as "modal@<lang>"')
    a = ap.parse_args()
    image = _load_image(a.source, a.port)
    key = MODAL_LANDMARK_KEY + (f"@{a.lang}" if a.lang else "")

    refs: dict[str, np.ndarray] = {}
    if os.path.exists(_NPZ):
        data = np.load(_NPZ)
        refs = {k: data[k] for k in data.files}
    refs[key] = _enums.normalise_region(_theme.as_light(image), MODAL_LANDMARK_BOX)
    np.savez_compressed(_NPZ, **refs)
    print(f"seeded '{key}' landmark into {_NPZ} "
          f"({len(refs)} landmarks total)")


if __name__ == "__main__":
    main()
