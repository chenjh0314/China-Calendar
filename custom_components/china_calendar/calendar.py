"""China Calendar calendar entities.

Two calendar entities are created from one ICS source:
  - Workday calendar: contains only makeup workday ('上班') events.
  - Holiday calendar: contains all rest-day (holiday) events.

Splitting them lets the user assign different colors in the HA calendar UI.
"""

from __future__ import annotations

from datetime import date, datetime
import logging
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import (
    CONF_NAME,
    DEFAULT_NAME,
    DOMAIN,
    KEYWORD_WORKDAY,
    SUFFIX_HOLIDAY_CALENDAR,
    SUFFIX_WORKDAY_CALENDAR,
)
from .coordinator import ChinaCalendarCoordinator
from .ics_parser import CalendarEvent as ParsedEvent

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the calendar entities."""
    coordinator: ChinaCalendarCoordinator = hass.data[DOMAIN][entry.entry_id]
    name = entry.data.get(CONF_NAME) or DEFAULT_NAME
    device_info = DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=name,
        manufacturer="China Calendar",
    )
    async_add_entities(
        [
            ChinaCalendarEntity(
                coordinator, entry, device_info, "workday", f"{name} 工作日"
            ),
            ChinaCalendarEntity(
                coordinator, entry, device_info, "holiday", f"{name} 节假日"
            ),
        ]
    )


class ChinaCalendarEntity(CoordinatorEntity, CalendarEntity):
    """A calendar entity backed by the shared ICS data."""

    _attr_has_entity_name = False

    def __init__(
        self,
        coordinator: ChinaCalendarCoordinator,
        entry: ConfigEntry,
        device_info: DeviceInfo,
        kind: str,
        name: str,
    ) -> None:
        """Initialize the calendar entity."""
        super().__init__(coordinator)
        self._kind = kind
        self._attr_name = name
        suffix = (
            SUFFIX_WORKDAY_CALENDAR if kind == "workday" else SUFFIX_HOLIDAY_CALENDAR
        )
        self._attr_unique_id = f"{entry.entry_id}_{suffix}"
        self._attr_device_info = device_info

    def _relevant_events(self) -> list[ParsedEvent]:
        """Return events that belong to this calendar."""
        events = self.coordinator.data or []
        if self._kind == "workday":
            return [e for e in events if KEYWORD_WORKDAY in e.summary]
        return [e for e in events if KEYWORD_WORKDAY not in e.summary]

    @property
    def event(self) -> CalendarEvent | None:
        """Return the current event, if any (used for the entity state)."""
        today = dt_util.now().date()
        for parsed in self._relevant_events():
            if parsed.covers(today):
                return CalendarEvent(
                    uid=f"{self._kind}-{parsed.start.isoformat()}-{parsed.summary}",
                    summary=parsed.summary,
                    start=parsed.start,
                    end=parsed.end,
                )
        return None

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return all events in the given time range."""
        start_day = start_date.date() if isinstance(start_date, datetime) else start_date
        end_day = end_date.date() if isinstance(end_date, datetime) else end_date
        result: list[CalendarEvent] = []
        for parsed in self._relevant_events():
            # Event overlaps [start_day, end_day)
            if parsed.start < end_day and parsed.end > start_day:
                result.append(
                    CalendarEvent(
                        uid=f"{self._kind}-{parsed.start.isoformat()}-{parsed.summary}",
                        summary=parsed.summary,
                        start=parsed.start,
                        end=parsed.end,
                    )
                )
        return result
