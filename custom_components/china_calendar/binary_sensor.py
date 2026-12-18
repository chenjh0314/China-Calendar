"""China Calendar binary sensor: today is a workday or a rest day."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import (
    CONF_NAME,
    DEFAULT_NAME,
    DOMAIN,
    SUFFIX_WORKDAY_BINARY,
)
from .coordinator import ChinaCalendarCoordinator, day_status

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the workday binary sensor."""
    coordinator: ChinaCalendarCoordinator = hass.data[DOMAIN][entry.entry_id]
    name = entry.data.get(CONF_NAME) or DEFAULT_NAME
    device_info = DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=name,
        manufacturer="China Calendar",
    )
    async_add_entities([TodayWorkdayBinarySensor(coordinator, entry, device_info)])


class TodayWorkdayBinarySensor(CoordinatorEntity, BinarySensorEntity):
    """on = workday, off = rest day.

    Judgement is made directly from parsed ICS event data for today (no reliance
    on a calendar entity's message attribute). Recomputed at:
      - coordinator refresh (every 24h)
      - 00:00:01 every day (day rollover)
      - Home Assistant start
    """

    _attr_has_entity_name = False

    def __init__(
        self,
        coordinator: ChinaCalendarCoordinator,
        entry: ConfigEntry,
        device_info: DeviceInfo,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator)
        self._attr_name = "今天是否工作日"
        self._attr_unique_id = f"{entry.entry_id}_{SUFFIX_WORKDAY_BINARY}"
        self._attr_device_info = device_info

    @property
    def is_on(self) -> bool:
        """Return True if today is a workday."""
        workday, _ = day_status(self.coordinator.data, dt_util.now().date())
        return workday

    @property
    def extra_state_attributes(self) -> dict:
        """Expose the human-readable day type."""
        _, day_type = day_status(self.coordinator.data, dt_util.now().date())
        return {"day_type": day_type}

    async def async_added_to_hass(self) -> None:
        """Register extra update triggers."""
        await super().async_added_to_hass()

        # Recompute just after midnight so the state reflects the new day.
        self.async_on_remove(
            async_track_time_change(
                self.hass,
                self._async_recompute,
                hour=0,
                minute=0,
                second=1,
            )
        )

        # Recompute when HA starts (trigger-based data would otherwise be unknown).
        self.async_on_remove(
            self.hass.bus.async_listen_once(
                EVENT_HOMEASSISTANT_STARTED, self._async_recompute
            )
        )

    @callback
    def _async_recompute(self, _: datetime | Event | None = None) -> None:
        """Force a state write using the latest data."""
        self.async_write_ha_state()
