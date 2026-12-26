#!/usr/bin/env python3
"""Build buttons.npz, the reference images of the tabs and menu icons we tap.

Dev-only, needs no display: crops them from the screenshots in docs/screens/.

Run from the repo root:
    python scripts/train_buttons.py
"""

from __future__ import annotations

import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(__file__), "..")
BRUNNER = os.path.join(ROOT, "custom_components", "brunner")
sys.path.insert(0, BRUNNER)
import buttons as _buttons  # noqa: E402
import regions as _regions  # noqa: E402

# One screenshot with each tab active.
SHOTS = {
    _regions.TAB_EOS: "eos-stove.png",
    _regions.TAB_HEIZUNG: "system-overview.png",
    _regions.TAB_BWP: "bwp-sensors.png",
}
# The same in the dark design, stored as "<name>@dark".
DARK_SHOTS = {
    _regions.TAB_EOS: "dark-eos-stove-de.png",
    _regions.TAB_HEIZUNG: "dark-system-overview-de.png",
    _regions.TAB_BWP: "dark-bwp-sensors-de.png",
}
HOME_ICON = (40, 45)


def references(shots: dict) -> dict[str, np.ndarray]:
    images = {
        tab: Image.open(os.path.join(ROOT, "docs", "screens", shot)).convert("RGB")
        for tab, shot in shots.items()
    }
    refs: dict[str, np.ndarray] = {}
    for tab, (_, box) in _buttons.TABS.items():
        active, inactive = _buttons.tab_keys(tab)
        other = next(t for t in shots if t != tab)
        refs[active] = _buttons.crop(images[tab], box)
        refs[inactive] = _buttons.crop(images[other], box)
    for tab in shots:
        taps = {HOME_ICON}
        for screen in _regions.SCREENS + _regions.ENUM_SCREENS:
            if screen.taps[0] == tab:
                taps.update(t for t in screen.taps if _buttons.is_icon(t))
        for tap in sorted(taps):
            refs[_buttons.icon_key(tab, tap)] = _buttons.crop(
                images[tab], _buttons.icon_box(tap)
            )
    return refs


def main() -> None:
    refs = references(SHOTS)
    refs |= {f"{key}@dark": ref for key, ref in references(DARK_SHOTS).items()}
    out = os.path.join(BRUNNER, "buttons.npz")
    np.savez_compressed(out, **refs)
    print(f"wrote {out} ({len(refs)} buttons)")


if __name__ == "__main__":
    main()
