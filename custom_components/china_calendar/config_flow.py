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


def _build_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    """Build the config form schema, optionally pre-filled with current values."""
    defaults = defaults or {}
    url_key = (
        vol.Required(CONF_URL, default=defaults[CONF_URL])
        if CONF_URL in defaults
        else vol.Required(CONF_URL)
    )
    return vol.Schema(
        {
            url_key: str,
            vol.Optional(
                CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)
            ): str,
            vol.Optional(
                CONF_VERIFY_SSL,
                default=defaults.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
            ): bool,
            vol.Optional(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "")): str,
            vol.Optional(CONF_PASSWORD, default=defaults.get(CONF_PASSWORD, "")): str,
            vol.Optional(
                CONF_UPDATE_INTERVAL,
                default=defaults.get(
                    CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_HOURS
                ),
            ): vol.All(vol.Coerce(int), vol.Range(min=1)),
        }
    )


class ChinaCalendarConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for China Calendar."""

    VERSION = 1

    async def _async_validate_input(self, user_input: dict[str, Any]) -> dict[str, str]:
        """Fetch and parse the ICS URL; return an errors dict (empty when valid)."""
        errors: dict[str, str] = {}
        url = user_input[CONF_URL].strip()
        user_input[CONF_URL] = url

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
        return errors

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step — mirrors Home Assistant's Remote Calendar form."""
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await self._async_validate_input(user_input)
            if not errors:
                name = user_input.get(CONF_NAME) or DEFAULT_NAME
                await self.async_set_unique_id(user_input[CONF_URL])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=name, data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=_build_schema(),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguring an existing entry (e.g. a wrong ICS URL).

        Updating and reloading the entry clears the old coordinator data and
        re-creates the entities with the same entity IDs, so dashboards and
        automations keep working.
        """
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            errors = await self._async_validate_input(user_input)
            if not errors:
                # Do not let two entries point at the same ICS URL.
                for other in self._async_current_entries():
                    if other.entry_id == entry.entry_id:
                        continue
                    if user_input[CONF_URL] in (
                        other.unique_id,
                        other.data.get(CONF_URL),
                    ):
                        errors["base"] = "already_configured"
                        break

            if not errors:
                name = user_input.get(CONF_NAME) or DEFAULT_NAME
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=user_input[CONF_URL],
                    title=name,
                    data=user_input,
                    reason="reconfigure_successful",
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_build_schema(dict(entry.data)),
            errors=errors,
        )
