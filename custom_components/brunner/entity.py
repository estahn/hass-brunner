"""Shared entity helpers for Brunner Heating."""

from __future__ import annotations

from homeassistant.helpers.entity import DeviceInfo

from .const import DOMAIN


def brunner_device_info(entry_id: str) -> DeviceInfo:
    """Device for one configured touchdisplay.

    The model is the display itself: the integration talks to the Touchdisplay,
    and which BRUNNER units sit behind it (BWP, EOS, BHZ, ...) varies by system.
    """
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name="Brunner Heating",
        manufacturer="Ulrich Brunner GmbH",
        model="Touchdisplay",
    )
