"""Config flow for Brunner Heating."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback

from .const import (
    CONF_HOST,
    CONF_PORT,
    CONF_SAVE_SCREENSHOTS,
    CONF_SCAN_INTERVAL,
    CONF_SCREENSHOT_RETENTION,
    DEFAULT_PORT,
    DEFAULT_SAVE_SCREENSHOTS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SCREENSHOT_RETENTION,
    DOMAIN,
)
from .vnc import BrunnerVnc, BrunnerVncError


class BrunnerConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Brunner Heating."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return BrunnerOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST]
            port = user_input[CONF_PORT]
            try:
                await self.hass.async_add_executor_job(_probe, host, port)
            except BrunnerVncError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"{host}:{port}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=f"Brunner ({host})", data=user_input)

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
                vol.Required(
                    CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL
                ): int,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)


class BrunnerOptionsFlow(OptionsFlow):
    """Poll interval and screenshot saving, changeable after setup."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        # Looked up by handler (the entry id) rather than self.config_entry,
        # which only exists on newer Home Assistant versions.
        entry = self.hass.config_entries.async_get_entry(self.handler)
        opts = entry.options if entry else {}
        data = entry.data if entry else {}
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=opts.get(
                        CONF_SCAN_INTERVAL,
                        data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ),
                ): vol.All(int, vol.Range(min=30)),
                vol.Required(
                    CONF_SAVE_SCREENSHOTS,
                    default=opts.get(CONF_SAVE_SCREENSHOTS, DEFAULT_SAVE_SCREENSHOTS),
                ): bool,
                vol.Required(
                    CONF_SCREENSHOT_RETENTION,
                    default=opts.get(
                        CONF_SCREENSHOT_RETENTION, DEFAULT_SCREENSHOT_RETENTION
                    ),
                ): vol.All(int, vol.Range(min=1)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)


def _probe(host: str, port: int) -> None:
    """Open and close a VNC session to verify reachability (blocking)."""
    with BrunnerVnc(host, port):
        pass
