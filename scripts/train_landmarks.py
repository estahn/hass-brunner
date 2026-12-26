#!/usr/bin/env python3
"""Seed screen landmark references into landmarks.npz.

Dev-only. Navigates to each screen that declares a landmark, captures it, and
stores the normalised landmark region keyed by screen name. The reader uses
these to confirm navigation landed on the right screen (taps are occasionally
dropped).

Landmarks are text labels, so they depend on the panel's UI language. Seed each
language under its own suffix; the reader accepts a match against any of them.
New references are MERGED into the existing file (other keys are kept).

Run from the repo root:
    python scripts/train_landmarks.py <host> [port] [--lang de] [--only a,b]

--lang de   store as "<screen>@de" (omit for the original, unsuffixed English set)
--only ...  comma-separated screen names to (re)seed; default all
--save DIR  also save each captured screen as DIR/<screen>.png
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
import regions as _regions  # noqa: E402
import theme as _theme  # noqa: E402
import vnc as _vnc  # noqa: E402

OUT = "custom_components/brunner/landmarks.npz"


def _nav_capture(host, port, taps):
    for tap in taps:
        _vnc.tap_once(host, port, *tap, settle=1.0)
    fr = _vnc.capture_once(host, port)
    return Image.frombytes("RGB", (fr.width, fr.height), fr.rgb)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("port", nargs="?", type=int, default=5900)
    ap.add_argument("--lang")
    ap.add_argument("--only")
    ap.add_argument("--save")
    a = ap.parse_args()
    only = set(a.only.split(",")) if a.only else None
    suffix = f"@{a.lang}" if a.lang else ""

    refs: dict[str, np.ndarray] = {}
    if os.path.exists(OUT):
        data = np.load(OUT)
        refs = {k: data[k] for k in data.files}
    for tap in ((230, 465), (40, 45)):
        _vnc.tap_once(a.host, a.port, *tap, settle=0.5)
    screens = list(_regions.SCREENS) + list(_regions.ENUM_SCREENS)
    for screen in screens:
        if screen.landmark is None or (only and screen.name not in only):
            continue
        image = _nav_capture(a.host, a.port, screen.taps)
        if a.save:
            os.makedirs(a.save, exist_ok=True)
            image.save(os.path.join(a.save, f"{screen.name}.png"))
        refs[screen.name + suffix] = _enums.normalise_region(_theme.as_light(image), screen.landmark)
        print(f"seeded landmark {screen.name}{suffix}")
    np.savez_compressed(OUT, **refs)
    print(f"wrote {OUT} ({len(refs)} landmarks)")


if __name__ == "__main__":
    main()
