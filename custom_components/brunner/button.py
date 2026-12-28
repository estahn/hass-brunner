"""Button platform for Brunner Heating (buttons.py is about the display's own)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import BrunnerConfigEntry
from .coordinator import BrunnerCoordinator
from .entity import brunner_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BrunnerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Brunner button."""
    async_add_entities([BrunnerScreenshotButton(entry.runtime_data, entry.entry_id)])


class BrunnerScreenshotButton(ButtonEntity):
    """Saves what the display is showing, without tapping anything.

    Not a CoordinatorEntity: it has to work when polls fail, because screenshots
    of an unknown layout are what's needed to support it.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "take_screenshot"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: BrunnerCoordinator, entry_id: str) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry_id}_take_screenshot"
        self._attr_device_info = brunner_device_info(entry_id)

    async def async_press(self) -> None:
        await self._coordinator.async_take_screenshot()
