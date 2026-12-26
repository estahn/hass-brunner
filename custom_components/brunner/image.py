"""Image platform for Brunner Heating: the last screenshot taken by hand."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.image import ImageEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import BrunnerConfigEntry
from .coordinator import BrunnerCoordinator
from .entity import brunner_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BrunnerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Brunner screenshot image."""
    async_add_entities([BrunnerScreenshotImage(hass, entry.runtime_data, entry.entry_id)])


class BrunnerScreenshotImage(CoordinatorEntity[BrunnerCoordinator], ImageEntity):
    """The latest screenshot from the button; empty until it is pressed."""

    _attr_has_entity_name = True
    _attr_translation_key = "screenshot"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_content_type = "image/png"

    def __init__(
        self, hass: HomeAssistant, coordinator: BrunnerCoordinator, entry_id: str
    ) -> None:
        CoordinatorEntity.__init__(self, coordinator)
        ImageEntity.__init__(self, hass)
        self._attr_unique_id = f"{entry_id}_screenshot"
        self._attr_device_info = brunner_device_info(entry_id)

    @property
    def available(self) -> bool:
        return True  # doesn't depend on polls succeeding

    @property
    def image_last_updated(self) -> datetime | None:
        shot = self.coordinator.screenshot
        return shot.taken if shot is not None else None

    async def async_image(self) -> bytes | None:
        shot = self.coordinator.screenshot
        return shot.png if shot is not None else None
