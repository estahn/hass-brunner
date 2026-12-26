#!/usr/bin/env python3
"""Seed whole-region enum templates into enum_templates.npz.

Dev-only. Each entry maps a field to the label of the state currently shown in a
capture. Because the heat pump is usually idle, this seeds the common states;
capture other states as they occur and add them here. Run from the repo root.
"""

from __future__ import annotations

import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "custom_components", "brunner")
)
import enums as _enums  # noqa: E402
import regions as _regions  # noqa: E402
import theme as _theme  # noqa: E402

# (capture png, {field: label}) — the label is the state shown in that capture.
SEEDS = [
    (
        "scratch/bs.png",
        {
            "bwp_status": "standby",   # "1 STAND BY"
            "bwp_mode": "heating",     # "Heating"
            "bwp_defrost": "off",      # "Off"
        },
    ),
    (
        "scratch/eos_stove.png",
        {
            "stove_state": "lighting_up",  # "Stage 1 Light-up"
        },
    ),
    # German UI. Same state labels, "@de" suffix (the matcher strips it), so
    # the sensor value doesn't change with the panel language.
    (
        "docs/screens/bwp-status-de.png",
        {
            "bwp_status": "standby@de",  # "1 STAND BY"
            "bwp_mode": "heating@de",    # "Heizen"
            "bwp_defrost": "off@de",     # "Aus"
        },
    ),
    (
        "docs/screens/eos-stove-de.png",
        {
            "stove_state": "burn_off@de",  # "Stufe 3 - Abbrand"
        },
    ),
    (
        "docs/screens/eos-stove-ausbrand-de.png",
        {
            "stove_state": "burn_out@de",  # "Stufe 4 - Ausbrand"
        },
    ),
    (
        "docs/screens/eos-stove-glut-de.png",
        {
            "stove_state": "embers@de",  # "Stufe 5 - Glut"
        },
    ),
]

# Enum boxes come from both the dedicated enum screens and any enum_regions
# attached to a numeric screen (e.g. the stove state).
BOXES = {r.field: r.box for s in _regions.ENUM_SCREENS for r in s.regions}
BOXES.update({r.field: r.box for s in _regions.SCREENS for r in s.enum_regions})


def main() -> None:
    templates: dict[str, np.ndarray] = {}
    for png, labels in SEEDS:
        if not os.path.exists(png):
            print(f"skip (missing): {png}")
            continue
        image = Image.open(png)
        for field, label in labels.items():
            box = BOXES[field]
            templates[f"{field}::{label}"] = _enums.normalise_region(_theme.as_light(image), box)
            print(f"seeded {field}::{label} from {png}")
    out = "custom_components/brunner/enum_templates.npz"
    np.savez_compressed(out, **templates)
    print(f"wrote {out} ({len(templates)} templates)")


if __name__ == "__main__":
    main()
