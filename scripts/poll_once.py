#!/usr/bin/env python3
"""Run one full navigation+OCR poll against a live Brunner touchdisplay.

Usage: python scripts/poll_once.py <host> [port] [--dump]

Standalone (no Home Assistant). Runs the integration's own reader, so it
stops if the panel is in use or its layout isn't known.
--dump saves every captured frame to scratch/.
"""

from __future__ import annotations

import importlib
import os
import sys
import types

BRUNNER = os.path.join(os.path.dirname(__file__), "..", "custom_components", "brunner")


def _load(name: str):
    """Import a module of the integration without its __init__.py (needs HA)."""
    if "brunner" not in sys.modules:
        pkg = types.ModuleType("brunner")
        pkg.__path__ = [BRUNNER]
        sys.modules["brunner"] = pkg
    return importlib.import_module(f"brunner.{name}")


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--dump"]
    if not args:
        print("usage: poll_once.py <host> [port] [--dump]")
        sys.exit(2)
    host = args[0]
    port = int(args[1]) if len(args) > 1 else 5900
    reader = _load("reader")

    def save(label, image):
        os.makedirs("scratch", exist_ok=True)
        image.save(f"scratch/poll_{label}.png")

    try:
        values = reader.read_all(
            host,
            port,
            _load("ocr").GlyphOcr.load(),
            _load("enums").EnumMatcher.load(),
            on_capture=save if "--dump" in sys.argv else None,
        )
    except (
        reader.ModalPresentError,
        reader.PanelInUseError,
        reader.UnknownLayoutError,
        _load("vnc").BrunnerVncError,
    ) as err:
        sys.exit(f"not read: {err}")
    width = max(len(k) for k in values)
    for k, val in values.items():
        print(f"  {k:<{width}}  {val}")


if __name__ == "__main__":
    main()
