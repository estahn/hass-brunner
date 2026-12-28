"""The Brunner Heating integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_HOST, CONF_PORT, DEFAULT_PORT
from .coordinator import BrunnerCoordinator
from .reader import screensaver_showing
from .vnc import BrunnerVncError

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.IMAGE,
]

BrunnerConfigEntry = ConfigEntry[BrunnerCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: BrunnerConfigEntry) -> bool:
    """Set up Brunner Heating from a config entry."""
    # Only check the display is reachable: a passive capture, which doesn't wake
    # the panel. The first full poll may have to wait for the screensaver, so it
    # runs after setup instead of holding it up (or failing it) meanwhile.
    try:
        await hass.async_add_executor_job(
            screensaver_showing,
            entry.data[CONF_HOST],
            entry.data.get(CONF_PORT, DEFAULT_PORT),
        )
    except BrunnerVncError as err:
        raise ConfigEntryNotReady(f"Brunner display unreachable: {err}") from err
    coordinator = BrunnerCoordinator(hass, entry)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(
        hass, coordinator.async_refresh(), "brunner first poll"
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BrunnerConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: BrunnerConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
