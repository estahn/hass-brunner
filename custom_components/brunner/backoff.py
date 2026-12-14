"""Retry timing for a panel that is in use, based on its screensaver timeout.

A poll only runs while the touchdisplay shows its clock screensaver, which comes
back T seconds after the last touch. When a poll finds the panel in use, the
earliest the clock can be back is T after that last touch, so the first retry
waits T (plus a margin). If the panel is still in use, someone is actively at
it: wait 2T, 4T, ... up to the normal scan interval, instead of checking every
minute.

T is not shown anywhere on the panel we know of, so it is measured: after each
successful poll we know exactly when our own last tap was, and passive VNC
captures don't wake the panel, so watching for the clock gives T directly. A
person touching the panel during the watch makes a sample too long and the
sampling step adds up to one step, so T is the smallest of the recent samples.

No package-relative imports, so tests can load it standalone.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable

DEFAULT_SCREENSAVER_TIMEOUT = 60.0  # seconds; measured by hand on a BWP 13 green
RETRY_MARGIN = 10.0  # seconds added to T so the retry lands after the clock is up
MIN_RETRY = 30.0  # never retry faster than this, whatever T is learned as
# Plausible screensaver timeouts; a sample outside is a glitch, not a setting.
MIN_TIMEOUT = 5.0
MAX_TIMEOUT = 1800.0
SAMPLES_KEPT = 5

WATCH_STEP = 5.0  # seconds between passive captures while measuring T
WATCH_MAX = 600.0  # give up measuring after this long (someone is at the panel)


class ScreensaverBackoff:
    """Learns the screensaver timeout and times retries while the panel is busy."""

    def __init__(
        self,
        scan_interval: float,
        default_timeout: float = DEFAULT_SCREENSAVER_TIMEOUT,
        margin: float = RETRY_MARGIN,
    ) -> None:
        self._scan_interval = float(scan_interval)
        self._default_timeout = float(default_timeout)
        self._margin = float(margin)
        self._samples: deque[float] = deque(maxlen=SAMPLES_KEPT)
        self._busy_streak = 0

    @property
    def timeout(self) -> float:
        """Best estimate of the screensaver timeout T, in seconds."""
        return min(self._samples) if self._samples else self._default_timeout

    @property
    def learned(self) -> bool:
        return bool(self._samples)

    @property
    def busy_streak(self) -> int:
        """How many polls in a row found the panel in use."""
        return self._busy_streak

    def learn(self, seconds: float) -> bool:
        """Record one measured timeout; returns False if it was implausible."""
        if not MIN_TIMEOUT <= seconds <= MAX_TIMEOUT:
            return False
        self._samples.append(float(seconds))
        return True

    def panel_in_use(self) -> float:
        """The panel was busy: return seconds until the next check.

        T + margin the first time, then doubling, capped at the scan interval
        (never longer than a normal poll would have waited anyway).
        """
        base = max(self.timeout + self._margin, MIN_RETRY)
        delay = base * (2**self._busy_streak)
        self._busy_streak += 1
        return min(delay, max(self._scan_interval, base))

    def poll_succeeded(self) -> None:
        self._busy_streak = 0

    def watch_window(self) -> float:
        """How long to watch for the clock after a poll before giving up.

        Stops well before the next scheduled poll so the two never overlap.
        """
        return max(0.0, min(WATCH_MAX, self._scan_interval - 2 * WATCH_STEP))


async def measure_screensaver_timeout(
    showing: Callable[[], Awaitable[bool]],
    last_touch: float,
    window: float,
    step: float | None = None,
    clock: Callable[[], float] | None = None,
    sleep: Callable[[float], Awaitable[object]] | None = None,
) -> float | None:
    """Seconds from ``last_touch`` until the screensaver shows, or None.

    ``showing()`` must look without touching the panel (a passive capture).
    ``last_touch`` is a ``clock()`` timestamp of our own last tap. Returns None
    if the clock doesn't appear within ``window`` seconds of that tap.
    """
    step = WATCH_STEP if step is None else step
    clock = clock or time.monotonic
    sleep = sleep or asyncio.sleep
    while True:
        await sleep(step)
        elapsed = clock() - last_touch
        if elapsed > window:
            return None
        if await showing():
            return elapsed
