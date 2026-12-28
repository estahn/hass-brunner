"""Optionally save every frame a poll captures, one folder per run.

Turned on with the "Save screenshots" option. Each poll gets its own folder
named after its start time (``YYYYmmdd-HHMMSS``) under the base directory,
holding one PNG per capture, numbered in capture order, and a ``run.json`` with
the outcome and the values read. Only the newest ``retention`` run folders are
kept. Runs that stop at once because someone is using the panel only record a
single screensaver frame and come every minute, so they are not saved.

Screenshots taken with the button go to the ``manual`` folder next to the runs and
are never pruned.

No package-relative imports, so tests can load it standalone.
"""

from __future__ import annotations

import io
import json
import logging
import os
import re
import shutil
from dataclasses import dataclass
from datetime import datetime

from PIL import Image

_LOGGER = logging.getLogger(__name__)

# Run folders look like 20261214-153000 or 20261214-153000-2 (same second).
_RUN_DIR_RE = re.compile(r"^\d{8}-\d{6}(-\d+)?$")
_SAFE_LABEL_RE = re.compile(r"[^A-Za-z0-9_.@-]+")

OUTCOME_OK = "ok"
OUTCOME_PANEL_IN_USE = "panel_in_use"


MANUAL_DIR = "manual"


@dataclass(frozen=True)
class Screenshot:
    """One screenshot taken by hand."""

    png: bytes
    taken: datetime


def save_manual(base_dir: str, image: Image.Image, taken: datetime) -> Screenshot:
    """Save a screenshot taken by hand as ``manual/<time>.png``. Raises OSError."""
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    folder = os.path.join(base_dir, MANUAL_DIR)
    os.makedirs(folder, exist_ok=True)
    stamp = taken.strftime("%Y%m%d-%H%M%S")
    path, n = os.path.join(folder, f"{stamp}.png"), 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{stamp}-{n}.png")
        n += 1
    with open(path, "wb") as fh:
        fh.write(buffer.getvalue())
    return Screenshot(buffer.getvalue(), taken)


class RunRecorder:
    """Saves one poll's captures into its own folder.

    Call the recorder with ``(label, image)`` for each capture, then
    :meth:`finish`. Frames are only kept in memory until then, so encoding and
    writing PNGs doesn't prolong the time a poll occupies the panel. Saving never raises: a full disk or a permissions problem
    is logged and the poll carries on.
    """

    def __init__(self, base_dir: str, retention: int, now: datetime | None = None) -> None:
        self.base_dir = base_dir
        self.retention = max(1, int(retention))
        self.started = now or datetime.now()
        self.run_dir: str | None = None
        self._frames: list[tuple[str, Image.Image]] = []
        self._files: list[str] = []
        self._broken = False

    def _ensure_dir(self) -> str | None:
        if self.run_dir is not None or self._broken:
            return self.run_dir
        stamp = self.started.strftime("%Y%m%d-%H%M%S")
        try:
            os.makedirs(self.base_dir, exist_ok=True)
            path = os.path.join(self.base_dir, stamp)
            n = 2
            while os.path.exists(path):
                path = os.path.join(self.base_dir, f"{stamp}-{n}")
                n += 1
            os.makedirs(path)
        except OSError as err:
            _LOGGER.warning("Brunner: cannot create screenshot folder: %s", err)
            self._broken = True
            return None
        self.run_dir = path
        return path

    def __call__(self, label: str, image: Image.Image) -> None:
        self._frames.append((label, image))

    def _write_frames(self, run_dir: str) -> None:
        for seq, (label, image) in enumerate(self._frames, start=1):
            name = f"{seq:02d}_{_SAFE_LABEL_RE.sub('_', label)}.png"
            try:
                image.save(os.path.join(run_dir, name))
            except OSError as err:
                _LOGGER.warning("Brunner: cannot save screenshot %s: %s", name, err)
                continue
            self._files.append(name)
        self._frames.clear()

    def finish(
        self,
        outcome: str,
        values: dict[str, object] | None = None,
        error: str | None = None,
        now: datetime | None = None,
    ) -> None:
        """Write the PNGs and run.json (nothing if panel-in-use), then prune."""
        if outcome == OUTCOME_PANEL_IN_USE:
            self._frames.clear()
            return
        run_dir = self._ensure_dir()
        if run_dir is None:
            return
        self._write_frames(run_dir)
        summary = {
            "started": self.started.isoformat(timespec="seconds"),
            "finished": (now or datetime.now()).isoformat(timespec="seconds"),
            "outcome": outcome,
            "error": error,
            "screenshots": self._files,
            "values": values,
        }
        try:
            with open(os.path.join(run_dir, "run.json"), "w", encoding="utf-8") as fh:
                json.dump(summary, fh, indent=2, default=str)
        except OSError as err:
            _LOGGER.warning("Brunner: cannot write run.json: %s", err)
        self.prune()

    def prune(self) -> None:
        """Delete the oldest run folders beyond ``retention``."""
        try:
            runs = sorted(
                d
                for d in os.listdir(self.base_dir)
                if _RUN_DIR_RE.match(d) and os.path.isdir(os.path.join(self.base_dir, d))
            )
        except OSError:
            return
        for old in runs[: max(0, len(runs) - self.retention)]:
            shutil.rmtree(os.path.join(self.base_dir, old), ignore_errors=True)
