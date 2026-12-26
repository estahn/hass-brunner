"""Setup and retry timing against a real HA core with the display mocked.

Needs pytest-homeassistant-custom-component (requirements-test-ha.txt; run in CI):
  pytest tests/test_setup_mocked.py -o asyncio_mode=auto
"""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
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
