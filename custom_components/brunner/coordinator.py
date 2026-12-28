"""Data update coordinator for Brunner Heating.

Strategy (see docs/sensor-map.md): the touchdisplay exposes only pixels over
VNC, so each poll navigates to the relevant screens and captures them all, then
releases the panel and OCRs fixed regions of the frames into values.

A poll only runs while the panel shows its clock screensaver, i.e. nobody is
using it. If someone is, or opens the BRUNNER app during the poll, it is dropped
(entities keep their last values) and retried after the screensaver timeout T,
then 2T, 4T, ... up to the scan interval (backoff.py). T is measured after each
successful poll by watching, without touching the panel, for the clock to come
back after our last tap.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from PIL import Image

from .backoff import ScreensaverBackoff, measure_screensaver_timeout
from .const import (
    CONF_HOST,
    CONF_PORT,
    CONF_SAVE_SCREENSHOTS,
    CONF_SCAN_INTERVAL,
    CONF_SCREENSHOT_RETENTION,
    DEFAULT_SAVE_SCREENSHOTS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SCREENSHOT_RETENTION,
    DOMAIN,
    SCREENSHOT_DIR,
)
from .counters import guard_counters
from .enums import EnumMatcher
from .ocr import GlyphOcr
from .reader import (
    ModalPresentError,
    PanelInUseError,
    UnknownLayoutError,
    capture_screens,
    parse_screens,
    screensaver_showing,
)
from .screenshots import (
    OUTCOME_OK,
    OUTCOME_PANEL_IN_USE,
    RunRecorder,
    Screenshot,
    save_manual,
)
from .vnc import BrunnerVncError, capture_once

_LOGGER = logging.getLogger(__name__)

class BrunnerCoordinator(DataUpdateCoordinator[dict[str, object]]):
    """Polls the Brunner touchdisplay over VNC and exposes parsed values."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._host: str = entry.data[CONF_HOST]
        self._port: int = entry.data.get(CONF_PORT, 5900)
        interval = entry.options.get(
            CONF_SCAN_INTERVAL, entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        self._ocr: GlyphOcr | None = None
        self._enums: EnumMatcher | None = None
        self._scan_interval = timedelta(seconds=interval)
        self._last_scan = None
        self._entry = entry
        self._backoff = ScreensaverBackoff(interval)
        # monotonic time of our last tap, set by a successful poll
        self._last_touch: float | None = None
        self._watch_task: asyncio.Task | None = None
        self._polling = False
        # The last screenshot taken with the button
        self.screenshot: Screenshot | None = None
        # Optional per-run screenshot folders (off by default).
        self._save_screenshots: bool = entry.options.get(
            CONF_SAVE_SCREENSHOTS, DEFAULT_SAVE_SCREENSHOTS
        )
        self._screenshot_retention: int = entry.options.get(
            CONF_SCREENSHOT_RETENTION, DEFAULT_SCREENSHOT_RETENTION
        )
        self._screenshot_dir = hass.config.path(SCREENSHOT_DIR, entry.entry_id)
        super().__init__(
            hass,
            _LOGGER,
            name="Brunner Heating",
            update_interval=self._scan_interval,
        )

    @property
    def screensaver_timeout(self) -> float:
        """Current estimate of the panel's screensaver timeout, in seconds."""
        return self._backoff.timeout

    async def _async_update_data(self) -> dict[str, object]:
        # Our own taps would end a running timeout measurement early.
        self._stop_watch()
        self._polling = True
        try:
            values = await self.hass.async_add_executor_job(self._poll)
        except PanelInUseError:
            delay = self._backoff.panel_in_use()
            self.update_interval = timedelta(seconds=delay)
            _LOGGER.debug(
                "Brunner: panel in use (%d in a row); next look in %.0f s "
                "(screensaver timeout %.0f s%s)",
                self._backoff.busy_streak,
                delay,
                self._backoff.timeout,
                "" if self._backoff.learned else ", default",
            )
            if self.data is None:
                # Nothing read yet: entities stay unknown until the first poll.
                return {}
            return self.data
        finally:
            self._polling = False
        self._backoff.poll_succeeded()
        self.update_interval = self._scan_interval
        self._start_watch()
        now = dt_util.now()
        rejected = guard_counters(values, self.data, self._last_scan, now)
        if rejected:
            _LOGGER.warning(
                "Brunner: implausible energy reading for %s; keeping previous value",
                ", ".join(rejected),
            )
        self._last_scan = now
        return values

    async def async_take_screenshot(self) -> None:
        """Save what the panel is showing right now, without tapping anything."""
        if self._polling:
            # The poll is switching screens: this isn't the page the user opened.
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="poll_running"
            )
        try:
            self.screenshot = await self.hass.async_add_executor_job(
                self._take_screenshot
            )
        except BrunnerVncError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="screenshot_unreachable",
                translation_placeholders={"error": str(err)},
            ) from err
        except OSError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="screenshot_not_saved",
                translation_placeholders={"error": str(err)},
            ) from err
        self.async_update_listeners()

    def _take_screenshot(self) -> Screenshot:
        try:
            frame = capture_once(self._host, self._port)
        except OSError as err:  # connection lost halfway; not a disk problem
            raise BrunnerVncError(str(err)) from err
        image = Image.frombytes("RGB", (frame.width, frame.height), frame.rgb)
        return save_manual(self._screenshot_dir, image, dt_util.now())

    def _poll(self) -> dict[str, object]:
        """Blocking poll: capture every screen, then OCR the frames.

        One tap per VNC connection (the display drops taps batched over a single
        session). Takes over the local panel while capturing, so poll gently.
        """
        if self._ocr is None:
            self._ocr = GlyphOcr.load()
        if self._enums is None:
            self._enums = EnumMatcher.load()
        recorder = (
            RunRecorder(self._screenshot_dir, self._screenshot_retention)
            if self._save_screenshots
            else None
        )
        outcome, error, values = "error", None, None
        try:
            captures = capture_screens(self._host, self._port, on_capture=recorder)
            # The panel is free from here on; the rest works on the frames.
            self._last_touch = time.monotonic()
            values = parse_screens(captures, self._ocr, self._enums)
            outcome = OUTCOME_OK
            return values
        except PanelInUseError:
            outcome = OUTCOME_PANEL_IN_USE
            raise
        except ModalPresentError as err:
            outcome, error = "dialog_open", str(err)
            # A dialog is open on the panel: keep the last values and mark the
            # entities unavailable rather than publishing frozen-frame garbage.
            raise UpdateFailed(str(err)) from err
        except UnknownLayoutError as err:
            outcome, error = "unknown_layout", str(err)
            raise UpdateFailed(f"Brunner display layout not recognised: {err}") from err
        except BrunnerVncError as err:
            outcome, error = "vnc_error", str(err)
            raise UpdateFailed(f"Brunner display unreachable: {err}") from err
        except Exception as err:
            error = repr(err)
            raise
        finally:
            if recorder is not None:
                try:
                    recorder.finish(outcome, values, error)
                except Exception:  # never let debugging output break a poll
                    _LOGGER.exception("Brunner: saving screenshots failed")

    def _start_watch(self) -> None:
        """Measure the screensaver timeout from the poll that just ended."""
        if self._last_touch is None:
            return
        self._watch_task = self._entry.async_create_background_task(
            self.hass,
            self._watch_screensaver(self._last_touch),
            "brunner screensaver timeout",
        )

    def _stop_watch(self) -> None:
        if self._watch_task is not None and not self._watch_task.done():
            self._watch_task.cancel()
        self._watch_task = None

    async def _watch_screensaver(self, last_touch: float) -> None:
        async def showing() -> bool:
            return await self.hass.async_add_executor_job(
                screensaver_showing, self._host, self._port
            )

        try:
            seconds = await measure_screensaver_timeout(
                showing, last_touch, self._backoff.watch_window()
            )
        except (BrunnerVncError, PanelInUseError) as err:
            _LOGGER.debug("Brunner: screensaver timeout not measured: %s", err)
            return
        if seconds is None:
            _LOGGER.debug("Brunner: screensaver didn't return; panel probably in use")
        elif self._backoff.learn(seconds):
            _LOGGER.debug(
                "Brunner: screensaver back %.0f s after last tap; timeout now %.0f s",
                seconds,
                self._backoff.timeout,
            )
