"""Setup and retry timing against a real HA core with the display mocked.

Needs pytest-homeassistant-custom-component (requirements-test-ha.txt; run in CI):
  pytest tests/test_setup_mocked.py -o asyncio_mode=auto
"""

from __future__ import annotations

import io
import threading
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PIL import Image

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.components.image import async_get_image  # noqa: E402
from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.exceptions import HomeAssistantError  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.brunner.const import (  # noqa: E402
    CONF_HOST,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)
from custom_components.brunner.reader import PanelInUseError, UnknownLayoutError  # noqa: E402
from custom_components.brunner.vnc import BrunnerVncError  # noqa: E402

VALUES = {"bwp_flow_rate": 0.0, "bwp_heating_power": 0.0, "bwp_running": False}


def _entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.0.2.1", CONF_PORT: 5900, CONF_SCAN_INTERVAL: 300},
        unique_id="192.0.2.1:5900",
    )
    entry.add_to_hass(hass)
    return entry


async def test_setup_succeeds_while_panel_in_use(
    hass: HomeAssistant, enable_custom_integrations
) -> None:
    entry = _entry(hass)
    with (
        patch("custom_components.brunner.screensaver_showing", return_value=False),
        patch(
            "custom_components.brunner.coordinator.capture_screens",
            side_effect=PanelInUseError("busy"),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.LOADED
    coordinator = entry.runtime_data
    # First retry at the default timeout + margin, then backing off.
    assert coordinator.update_interval == timedelta(seconds=70)
    await hass.config_entries.async_unload(entry.entry_id)


async def test_unreachable_display_retries_setup(
    hass: HomeAssistant, enable_custom_integrations
) -> None:
    entry = _entry(hass)
    with patch(
        "custom_components.brunner.screensaver_showing",
        side_effect=BrunnerVncError("refused"),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unknown_layout_makes_entities_unavailable(
    hass: HomeAssistant, enable_custom_integrations, caplog
) -> None:
    entry = _entry(hass)
    with (
        patch("custom_components.brunner.screensaver_showing", return_value=True),
        patch(
            "custom_components.brunner.coordinator.capture_screens",
            side_effect=UnknownLayoutError("tabs"),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    state = hass.states.get("sensor.brunner_heating_outdoor_temperature")
    assert state is not None and state.state == "unavailable"
    assert "layout not recognised" in caplog.text
    await hass.config_entries.async_unload(entry.entry_id)


async def test_successful_poll_learns_timeout(
    hass: HomeAssistant, enable_custom_integrations
) -> None:
    entry = _entry(hass)
    captures = iter([False, False, True])
    with (
        patch("custom_components.brunner.screensaver_showing", return_value=True),
        patch("custom_components.brunner.coordinator.capture_screens", return_value=[]),
        patch("custom_components.brunner.coordinator.parse_screens", return_value=VALUES),
        patch(
            "custom_components.brunner.coordinator.screensaver_showing",
            side_effect=lambda *_: next(captures),
        ),
        # Real clock, tiny steps: accept the sub-second sample it produces.
        patch("custom_components.brunner.backoff.WATCH_STEP", 0.01),
        patch("custom_components.brunner.backoff.MIN_TIMEOUT", 0.0),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        coordinator = entry.runtime_data
        assert coordinator.data == VALUES
        assert coordinator.update_interval == timedelta(seconds=300)
        await hass.async_block_till_done(wait_background_tasks=True)
        assert coordinator._backoff.learned
        assert 0.02 <= coordinator.screensaver_timeout < 5
    await hass.config_entries.async_unload(entry.entry_id)


async def _setup_with_language(hass: HomeAssistant, language: str) -> None:
    hass.config.language = language
    entry = _entry(hass)
    with (
        patch("custom_components.brunner.screensaver_showing", return_value=False),
        patch(
            "custom_components.brunner.coordinator.capture_screens",
            side_effect=PanelInUseError("busy"),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.parametrize(
    ("language", "sensor_id", "sensor_name", "binary_id", "binary_name"),
    [
        (
            "en",
            "sensor.brunner_heating_outdoor_temperature",
            "Brunner Heating Outdoor temperature",
            "binary_sensor.brunner_heating_heat_pump_running",
            "Brunner Heating Heat pump running",
        ),
        (
            "de",
            "sensor.brunner_heating_aussentemperatur",
            "Brunner Heating Außentemperatur",
            "binary_sensor.brunner_heating_warmepumpe_lauft",
            "Brunner Heating Wärmepumpe läuft",
        ),
    ],
)
async def test_entity_names_follow_language(
    hass: HomeAssistant,
    enable_custom_integrations,
    language: str,
    sensor_id: str,
    sensor_name: str,
    binary_id: str,
    binary_name: str,
) -> None:
    # New entities take their name, and their entity ID, from the language
    # Home Assistant is set to; already registered entities keep their IDs.
    await _setup_with_language(hass, language)
    outdoor = hass.states.get(sensor_id)
    running = hass.states.get(binary_id)
    assert outdoor is not None and running is not None
    assert outdoor.attributes["friendly_name"] == sensor_name
    assert running.attributes["friendly_name"] == binary_name
    named = [
        s for s in hass.states.async_all(("sensor", "binary_sensor"))
        if s.entity_id.startswith(("sensor.brunner_heating_", "binary_sensor.brunner_heating_"))
    ]
    assert len(named) == 34


BUTTON = "button.brunner_heating_take_screenshot"
SHOT = "image.brunner_heating_screenshot"
_CAPTURE = "custom_components.brunner.coordinator.capture_once"


async def _press(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        "button", "press", {"entity_id": BUTTON}, blocking=True
    )


async def _setup_unknown_layout(hass: HomeAssistant, tmp_path: Path) -> MockConfigEntry:
    """A display the integration can't read: the one screenshots are needed from."""
    hass.config.config_dir = str(tmp_path)
    entry = _entry(hass)
    with (
        patch("custom_components.brunner.screensaver_showing", return_value=True),
        patch(
            "custom_components.brunner.coordinator.capture_screens",
            side_effect=UnknownLayoutError("tabs"),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def test_screenshot_button_works_on_unknown_layout(
    hass: HomeAssistant, enable_custom_integrations, tmp_path
) -> None:
    entry = await _setup_unknown_layout(hass, tmp_path)
    assert hass.states.get(BUTTON).state == "unknown"  # available, never pressed
    assert hass.states.get(SHOT).state == "unknown"
    frame = SimpleNamespace(width=2, height=1, rgb=bytes([255, 0, 0, 0, 0, 255]))
    with patch(_CAPTURE, return_value=frame):
        await _press(hass)
        await _press(hass)
    folder = tmp_path / "brunner_screenshots" / entry.entry_id / "manual"
    files = sorted(folder.iterdir())
    assert len(files) == 2  # the second doesn't overwrite the first
    shown = await async_get_image(hass, SHOT)
    assert shown.content_type == "image/png"
    assert shown.content == files[0].read_bytes()
    image = Image.open(io.BytesIO(shown.content))
    assert [image.getpixel((x, 0)) for x in (0, 1)] == [(255, 0, 0), (0, 0, 255)]
    assert hass.states.get(SHOT).state not in ("unknown", "unavailable")
    await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("error", [BrunnerVncError("refused"), TimeoutError("timed out")])
async def test_screenshot_button_reports_unreachable_display(
    hass: HomeAssistant, enable_custom_integrations, tmp_path, error
) -> None:
    entry = await _setup_unknown_layout(hass, tmp_path)
    with (
        patch(_CAPTURE, side_effect=error),
        pytest.raises(HomeAssistantError) as raised,
    ):
        await _press(hass)
    assert raised.value.translation_key == "screenshot_unreachable"
    assert hass.states.get(SHOT).state == "unknown"
    await hass.config_entries.async_unload(entry.entry_id)


async def test_screenshot_button_refuses_during_a_poll(
    hass: HomeAssistant, enable_custom_integrations, tmp_path
) -> None:
    entry = await _setup_unknown_layout(hass, tmp_path)
    started, finish = threading.Event(), threading.Event()

    def slow_poll(*args, **kwargs):
        started.set()
        finish.wait(5)
        raise PanelInUseError("busy")

    with (
        patch("custom_components.brunner.coordinator.capture_screens", side_effect=slow_poll),
        patch(_CAPTURE) as capture,
    ):
        poll = hass.async_create_task(entry.runtime_data.async_refresh())
        assert await hass.async_add_executor_job(started.wait, 5)
        try:
            with pytest.raises(HomeAssistantError) as raised:
                await _press(hass)
        finally:
            finish.set()
        await poll
        assert raised.value.translation_key == "poll_running"
        capture.assert_not_called()
        # Allowed again once the poll is over.
        capture.return_value = SimpleNamespace(width=1, height=1, rgb=bytes(3))
        await _press(hass)
    await hass.config_entries.async_unload(entry.entry_id)
