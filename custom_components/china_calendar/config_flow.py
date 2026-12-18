"""Config flow for China Calendar integration."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_NAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_PASSWORD,
    CONF_UPDATE_INTERVAL,
    CONF_URL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    DEFAULT_NAME,
    DEFAULT_UPDATE_INTERVAL_HOURS,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
)
from .ics_parser import parse_ics

_LOGGER = logging.getLogger(__name__)


class ChinaCalendarConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for China Calendar."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step — mirrors Home Assistant's Remote Calendar form."""
        errors: dict[str, str] = {}

        if user_input is not None:
            url = user_input[CONF_URL].strip()
            user_input[CONF_URL] = url

            # Validate by fetching and parsing the ICS.
            try:
                session = async_get_clientsession(
                    self.hass, verify_ssl=user_input.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)
                )
                auth = None
                if user_input.get(CONF_USERNAME) and user_input.get(CONF_PASSWORD):
                    auth = aiohttp.BasicAuth(
                        user_input[CONF_USERNAME], user_input[CONF_PASSWORD]
                    )
                async with session.get(url, auth=auth) as response:
                    response.raise_for_status()
                    text = await response.text(encoding="utf-8", errors="replace")
                events = parse_ics(text)
                if not events:
                    errors["base"] = "no_events"
            except (aiohttp.ClientError, TimeoutError, OSError):
                _LOGGER.exception("Error validating China Calendar URL %s", url)
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error validating China Calendar")
                errors["base"] = "unknown"

            if not errors:
                name = user_input.get(CONF_NAME) or DEFAULT_NAME
                await self.async_set_unique_id(url)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=name, data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_URL): str,
                    vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
                    vol.Optional(
                        CONF_VERIFY_SSL, default=DEFAULT_VERIFY_SSL
                    ): bool,
                    vol.Optional(CONF_USERNAME): str,
                    vol.Optional(CONF_PASSWORD): str,
                    vol.Optional(
                        CONF_UPDATE_INTERVAL,
                        default=DEFAULT_UPDATE_INTERVAL_HOURS,
                    ): vol.All(vol.Coerce(int), vol.Range(min=1)),
                }
            ),
            errors=errors,
        )
