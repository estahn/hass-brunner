"""Data update coordinator for Brunner Heating.

Strategy (see docs/sensor-map.md): the touchdisplay exposes only pixels over
VNC, so each poll navigates to the relevant screens, captures the framebuffer,
and OCRs fixed regions into values.

A poll only runs while the panel shows its clock screensaver, i.e. nobody is
using it. If someone is, the poll is skipped (entities keep their last values)
and retried every RETRY_INTERVAL until the screensaver is back (~1 min after the
last touch), then the normal scan interval resumes.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
from .counters import guard_counters
from .enums import EnumMatcher
from .ocr import GlyphOcr
from .reader import ModalPresentError, PanelInUseError, read_all
from .vnc import BrunnerVncError

_LOGGER = logging.getLogger(__name__)

# How soon to look again when the panel was in use (screensaver not showing).
RETRY_INTERVAL = timedelta(seconds=60)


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
        super().__init__(
            hass,
            _LOGGER,
            name="Brunner Heating",
            update_interval=self._scan_interval,
        )

    async def _async_update_data(self) -> dict[str, object]:
        try:
            values = await self.hass.async_add_executor_job(self._poll)
        except PanelInUseError:
            self.update_interval = RETRY_INTERVAL
            if self.data is None:
                # First refresh: nothing to keep yet. UpdateFailed here makes
                # HA retry the setup, which is what we want.
                raise UpdateFailed("Brunner panel in use; waiting for its screensaver")
            _LOGGER.debug("Brunner: panel in use, keeping last values; retrying soon")
            return self.data
        self.update_interval = self._scan_interval
        now = dt_util.now()
        rejected = guard_counters(values, self.data, self._last_scan, now)
        if rejected:
            _LOGGER.warning(
                "Brunner: implausible energy reading for %s; keeping previous value",
                ", ".join(rejected),
            )
        self._last_scan = now
        return values

    def _poll(self) -> dict[str, object]:
        """Blocking poll: navigate each screen, capture and OCR its regions.

        One tap per VNC connection (the display drops taps batched over a single
        session). Takes over the local panel for the duration, so poll gently.
        """
        if self._ocr is None:
            self._ocr = GlyphOcr.load()
        if self._enums is None:
            self._enums = EnumMatcher.load()
        try:
            return read_all(self._host, self._port, self._ocr, self._enums)
        except ModalPresentError as err:
            # A dialog is open on the panel: keep the last values and mark the
            # entities unavailable rather than publishing frozen-frame garbage.
            raise UpdateFailed(str(err)) from err
        except BrunnerVncError as err:
            raise UpdateFailed(f"Brunner display unreachable: {err}") from err
