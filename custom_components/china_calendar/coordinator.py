"""DataUpdateCoordinator for China Calendar."""

from __future__ import annotations

from datetime import date, timedelta
import logging
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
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
from .ics_parser import CalendarEvent, events_from_dict, events_to_dict, parse_ics

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
STORAGE_KEY_PREFIX = f"{DOMAIN}."


class ChinaCalendarCoordinator(DataUpdateCoordinator[list[CalendarEvent]]):
    """Fetch and parse the remote ICS calendar.

    Data is a flat list of CalendarEvent. Splitting into workday/holiday
    calendars and judging "today" is done by the entities, always against the
    latest parsed data.

    Parsed events are persisted to HA's storage so that a network failure —
    including one during startup — falls back to the last good data instead of
    leaving the calendar empty or the entities unavailable. Holiday and makeup
    workday schedules change only once a year, so cached data stays valid.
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
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{STORAGE_KEY_PREFIX}{entry.entry_id}"
        )

    async def _async_fetch(self) -> str:
        """Fetch raw ICS text from the configured URL."""
        session = async_get_clientsession(self.hass, verify_ssl=self.verify_ssl)
        auth = None
        if self.username and self.password:
            auth = aiohttp.BasicAuth(self.username, self.password)
        async with session.get(self.url, auth=auth) as response:
            response.raise_for_status()
            return await response.text(encoding="utf-8", errors="replace")

    async def _async_load_cache(self) -> list[CalendarEvent] | None:
        """Read persisted events from disk, ignoring stale data from another URL."""
        try:
            cached = await self._store.async_load()
        except Exception as err:  # noqa: BLE001 - cache is best-effort
            _LOGGER.warning("Failed to load China Calendar cache: %s", err)
            return None
        if not isinstance(cached, dict) or cached.get("url") != self.url:
            return None
        events = events_from_dict(cached.get("events"))
        if not events:
            return None
        _LOGGER.info("Loaded %d cached China Calendar events", len(events))
        return events

    async def _async_save_cache(self, events: list[CalendarEvent]) -> None:
        """Persist successfully parsed events to disk (best-effort)."""
        try:
            await self._store.async_save(
                {"url": self.url, "events": events_to_dict(events)}
            )
        except Exception as err:  # noqa: BLE001 - cache is best-effort
            _LOGGER.warning("Failed to save China Calendar cache: %s", err)

    async def _async_update_data(self) -> list[CalendarEvent]:
        """Fetch and parse the calendar, falling back to cached data on failure.

        Returns cached data on any fetch/parse failure so the coordinator keeps
        last_update_success=True and the entities stay available. Only when no
        cache exists at all (e.g. first setup with an unreachable URL) does it
        raise UpdateFailed, which makes HA retry the setup.
        """
        try:
            text = await self._async_fetch()
            events = parse_ics(text)
            if not events:
                raise ValueError("no calendar events parsed")
        except Exception as err:  # noqa: BLE001 - surface as UpdateFailed if no cache
            cached = self.data
            source = "memory"
            if not cached:
                cached = await self._async_load_cache()
                source = "disk"
            if cached:
                _LOGGER.warning(
                    "Failed to refresh China Calendar (%s), using %d cached events "
                    "from %s: %s",
                    self.url,
                    len(cached),
                    source,
                    err,
                )
                self.data = cached
                return cached
            raise UpdateFailed(f"Cannot fetch calendar {self.url}: {err}") from err

        await self._async_save_cache(events)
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
