"""Offline tests for the screensaver-aware retry timing (backoff.py).

Loads the module standalone, so it needs neither Home Assistant nor hardware.
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(__file__))
_PATH = os.path.join(ROOT, "custom_components", "brunner", "backoff.py")

_spec = importlib.util.spec_from_file_location("brunner_backoff_test", _PATH)
backoff = importlib.util.module_from_spec(_spec)
sys.modules["brunner_backoff_test"] = backoff
_spec.loader.exec_module(backoff)

ScreensaverBackoff = backoff.ScreensaverBackoff


def test_first_retry_waits_timeout_plus_margin():
    b = ScreensaverBackoff(scan_interval=300)
    assert b.timeout == backoff.DEFAULT_SCREENSAVER_TIMEOUT
    assert b.panel_in_use() == 60 + backoff.RETRY_MARGIN


def test_retries_double_and_cap_at_scan_interval():
    b = ScreensaverBackoff(scan_interval=300)
    assert [b.panel_in_use() for _ in range(5)] == [70, 140, 280, 300, 300]


def test_success_resets_the_streak():
    b = ScreensaverBackoff(scan_interval=300)
    b.panel_in_use()
    b.panel_in_use()
    b.poll_succeeded()
    assert b.busy_streak == 0
    assert b.panel_in_use() == 70


def test_learned_timeout_drives_the_delay():
    b = ScreensaverBackoff(scan_interval=600)
    assert b.learn(120)
    assert b.learned
    assert [b.panel_in_use() for _ in range(4)] == [130, 260, 520, 600]


def test_timeout_is_smallest_recent_sample():
    b = ScreensaverBackoff(scan_interval=300)
    for s in (75, 64, 90):  # someone touched the panel during the 90 s watch
        b.learn(s)
    assert b.timeout == 64


def test_old_samples_age_out_so_a_longer_setting_is_learned():
    b = ScreensaverBackoff(scan_interval=900)
    b.learn(30)
    for _ in range(backoff.SAMPLES_KEPT):
        b.learn(300)
    assert b.timeout == 300


def test_implausible_samples_are_ignored():
    b = ScreensaverBackoff(scan_interval=300)
    assert not b.learn(1)
    assert not b.learn(backoff.MAX_TIMEOUT + 1)
    assert not b.learned
    assert b.timeout == backoff.DEFAULT_SCREENSAVER_TIMEOUT


def test_short_timeout_never_retries_faster_than_minimum():
    b = ScreensaverBackoff(scan_interval=300)
    b.learn(10)
    assert b.panel_in_use() == backoff.MIN_RETRY


def test_scan_interval_shorter_than_timeout_uses_timeout():
    b = ScreensaverBackoff(scan_interval=30)
    assert b.panel_in_use() == 70
    assert b.panel_in_use() == 70


def test_watch_window_stops_before_next_poll():
    assert ScreensaverBackoff(scan_interval=300).watch_window() == 290
    assert ScreensaverBackoff(scan_interval=3600).watch_window() == backoff.WATCH_MAX
    assert ScreensaverBackoff(scan_interval=5).watch_window() == 0


class _FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


def _measure(clear_at: float | None, window: float = 290):
    clock = _FakeClock()
    captures = []

    async def showing() -> bool:
        captures.append(clock.now)
        return clear_at is not None and clock.now >= clear_at

    # A private loop: asyncio.run() would clear the current loop for other tests.
    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(
            backoff.measure_screensaver_timeout(
                showing, last_touch=0.0, window=window, step=5, clock=clock,
                sleep=clock.sleep,
            )
        )
    finally:
        loop.close()
    return result, captures


def test_measure_returns_time_until_clock_shows():
    result, captures = _measure(clear_at=58)
    assert result == 60  # first look after the clock came back
    assert captures == [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60]


def test_measure_gives_up_after_window():
    result, captures = _measure(clear_at=None, window=20)
    assert result is None
    assert captures == [5, 10, 15, 20]
