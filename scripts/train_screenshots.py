#!/usr/bin/env python3
"""Seed the landmarks that come from committed screenshots into landmarks.npz.

Dev-only, needs no display: for pages we only know from users' screenshots, and
for marks that aren't a screen of their own. Merges into the existing file.

Run from the repo root:
    python scripts/train_screenshots.py
"""

from __future__ import annotations

import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(__file__), "..")
BRUNNER = os.path.join(ROOT, "custom_components", "brunner")
sys.path.insert(0, BRUNNER)
import enums as _enums  # noqa: E402
import regions as _regions  # noqa: E402
import theme as _theme  # noqa: E402

_BOXES = {s.name: s.landmark for s in _regions.SCREENS}

# (key, screenshot, box, bring the dark design to dark-on-light first)
SEEDS = [
    ("bwp_heat_yield@de", "bwp-heat-yield-de.png", _BOXES["bwp_heat_yield"], True),
    # The title is the unit's name: "Brunner WP" instead of "BWP 13".
    ("bwp_heat_yield@de-wp", "dark-bwp-heat-yield-de.png", _BOXES["bwp_heat_yield"], True),
    ("bwp_consumption@de", "bwp-consumption-de.png", _BOXES["bwp_consumption"], True),
    ("page_up", "dark-bwp-consumption-de.png", _regions.PAGE_UP_BOX, True),
    # Keep the box in sync with REMOTE_LANDMARK_BOX in reader.py.
    ("remote_access@de", "dark-bwp-consumption-de.png", (490, 458, 580, 472), False),
]


def main() -> None:
    out = os.path.join(BRUNNER, "landmarks.npz")
    with np.load(out) as data:
        refs = {k: data[k] for k in data.files}
    for key, shot, box, light in SEEDS:
        image = Image.open(os.path.join(ROOT, "docs", "screens", shot)).convert("RGB")
        refs[key] = _enums.normalise_region(_theme.as_light(image) if light else image, box)
        print(f"seeded {key} from {shot}")
    np.savez_compressed(out, **refs)
    print(f"wrote {out} ({len(refs)} landmarks)")


if __name__ == "__main__":
    main()
