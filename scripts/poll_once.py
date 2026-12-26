#!/usr/bin/env python3
"""Run one full poll against a live Brunner touchdisplay and time it.

Usage: python scripts/poll_once.py <host> [port] [--dump] [--force]
Standalone (no Home Assistant), using the integration's own reader. Like the
integration, it only runs while the panel shows its screensaver; --force takes
over regardless. It stops if the panel's layout isn't known. --dump saves each frame to scratch/; that fetches complete
frames, so the run takes longer than a normal poll.
"""

from __future__ import annotations

import importlib
import logging
import os
import sys
import time
import types

# Import the package's modules without its __init__.py, which needs Home Assistant.
_pkg = types.ModuleType("brunner")
_pkg.__path__ = [
    os.path.join(os.path.dirname(__file__), "..", "custom_components", "brunner")
]
sys.modules["brunner"] = _pkg
reader = importlib.import_module("brunner.reader")
ocr = importlib.import_module("brunner.ocr")
enums = importlib.import_module("brunner.enums")
vnc = importlib.import_module("brunner.vnc")


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print("usage: poll_once.py <host> [port] [--dump] [--force]")
        sys.exit(2)
    host = args[0]
    port = int(args[1]) if len(args) > 1 else 5900
    logging.basicConfig(level=logging.DEBUG, format="%(message)s")
    logging.getLogger("PIL").setLevel(logging.INFO)

    start = time.monotonic()
    frames = []

    def on_capture(label, image):
        frames.append((label, image))
        print(f"  {time.monotonic() - start:5.1f} s  {label}")

    try:
        captures = reader.capture_screens(
            host, port, require_screensaver="--force" not in sys.argv,
            on_capture=on_capture if "--dump" in sys.argv else None,
        )
    except (
        reader.ModalPresentError,
        reader.PanelInUseError,
        reader.UnknownLayoutError,
        vnc.BrunnerVncError,
    ) as err:
        sys.exit(f"not read: {err}")
    print(f"panel occupied for {time.monotonic() - start:.1f} s")
    if "--dump" in sys.argv:
        os.makedirs("scratch", exist_ok=True)
        for label, image in frames:
            image.save(f"scratch/poll_{label}.png")

    values = reader.parse_screens(
        captures, ocr.GlyphOcr.load(), enums.EnumMatcher.load()
    )
    width = max(len(k) for k in values)
    for k, val in values.items():
        print(f"  {k:<{width}}  {val}")


if __name__ == "__main__":
    main()
