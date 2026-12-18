"""DataUpdateCoordinator for China Calendar."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_PASSWORD,
    CONF_UPDATE_INTERVAL,
    CONF_URL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    DEFAULT_UPDATE_INTERVAL_HOURS,
    DOMAIN,
    KEYWORD_HOLIDAY,
    KEYWORD_WORKDAY,
)
from .ics_parser import CalendarEvent, parse_ics

_LOGGER = logging.getLogger(__name__)


class ChinaCalendarCoordinator(DataUpdateCoordinator[list[CalendarEvent]]):
    """Fetch and parse the remote ICS calendar.

    Data is a flat list of CalendarEvent. Splitting into workday/holiday
    calendars and judging "today" is done by the entities, always against the
    latest parsed data.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        hours = entry.data.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_HOURS)
        try:
            hours = int(hours)
        except (TypeError, ValueError):
            hours = DEFAULT_UPDATE_INTERVAL_HOURS
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} ({entry.title})",
            update_interval=timedelta(hours=max(hours, 1)),
        )
        self.url: str = entry.data[CONF_URL]
        self.verify_ssl: bool = entry.data.get(CONF_VERIFY_SSL, True)
        self.username: str | None = entry.data.get(CONF_USERNAME) or None
        self.password: str | None = entry.data.get(CONF_PASSWORD) or None

    async def _async_fetch(self) -> str:
        """Fetch raw ICS text from the configured URL."""
        session = async_get_clientsession(self.hass, verify_ssl=self.verify_ssl)
        auth = None
        if self.username and self.password:
            auth = aiohttp.BasicAuth(self.username, self.password)
        async with session.get(self.url, auth=auth) as response:
            response.raise_for_status()
            return await response.text(encoding="utf-8", errors="replace")

    async def _async_update_data(self) -> list[CalendarEvent]:
        """Fetch and parse the calendar. Keep previous data on failure."""
        try:
            text = await self._async_fetch()
        except Exception as err:  # noqa: BLE001 - surface as UpdateFailed
            if self.data:
                _LOGGER.warning(
                    "Failed to refresh China Calendar (%s), keeping %d cached events: %s",
                    self.url,
                    len(self.data),
                    err,
                )
                return self.data
            raise UpdateFailed(f"Cannot fetch calendar {self.url}: {err}") from err

        events = parse_ics(text)
        if not events:
            if self.data:
                _LOGGER.warning("No events parsed from %s, keeping cached data", self.url)
                return self.data
            raise UpdateFailed(f"No calendar events found in {self.url}")
        return events


def classify_summary(summary: str) -> str:
    """Classify an event summary into 'workday' or 'holiday'.

    '上班' marks a makeup workday (weekend that becomes a working day).
    Everything else is treated as a holiday/rest day.
    """
    if KEYWORD_WORKDAY in summary:
        return "workday"
    return "holiday"


def day_status(events: list[CalendarEvent] | None, day: date) -> tuple[bool, str]:
    """Return (is_workday, day_type) for a given day.

    Logic:
      1. An event containing '上班' covering the day => makeup workday.
      2. Any other event covering the day => holiday / rest day.
      3. No event => weekday (Mon-Fri) is workday, weekend is rest day.

    Workday events take priority so a day that is both the tail of a holiday
    range and a makeup workday is correctly treated as a working day.
    """
    if events is None:
        # No data yet: fall back to weekday rule.
        return day.weekday() < 5, "工作日" if day.weekday() < 5 else "周末"

    covering = [evt for evt in events if evt.covers(day)]
    makeup = [evt for evt in covering if KEYWORD_WORKDAY in evt.summary]

    if makeup:
        return True, "调休工作日"

    if covering:
        summary = covering[0].summary
        # Name the day type from the event title where possible.
        if any(k in summary for k in (KEYWORD_HOLIDAY, "节", "休")):
            return False, "节假日"
        return False, "节假日"

    if day.weekday() < 5:
        return True, "工作日"
    return False, "周末"
