"""China Calendar sensor: human-readable day type for UI and Markdown cards."""

from __future__ import annotations

from datetime import datetime
import logging

from homeassistant.components.sensor import SensorEntity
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
    SUFFIX_DAY_TYPE,
)
from .coordinator import ChinaCalendarCoordinator, day_status

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the day type sensor."""
    coordinator: ChinaCalendarCoordinator = hass.data[DOMAIN][entry.entry_id]
    name = entry.data.get(CONF_NAME) or DEFAULT_NAME
    device_info = DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=name,
        manufacturer="China Calendar",
    )
    async_add_entities([TodayDayTypeSensor(coordinator, entry, device_info)])


class TodayDayTypeSensor(CoordinatorEntity, SensorEntity):
    """State is one of: 工作日 / 节假日 / 调休工作日 / 周末."""

    _attr_has_entity_name = False

    def __init__(
        self,
        coordinator: ChinaCalendarCoordinator,
        entry: ConfigEntry,
        device_info: DeviceInfo,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_name = "今天日期类型"
        self._attr_unique_id = f"{entry.entry_id}_{SUFFIX_DAY_TYPE}"
        self._attr_device_info = device_info
        self._attr_icon = "mdi:calendar-clock"

    @property
    def native_value(self) -> str:
        """Return the day type."""
        _, day_type = day_status(self.coordinator.data, dt_util.now().date())
        return day_type

    async def async_added_to_hass(self) -> None:
        """Register extra update triggers."""
        await super().async_added_to_hass()

        self.async_on_remove(
            async_track_time_change(
                self.hass,
                self._async_recompute,
                hour=0,
                minute=0,
                second=1,
            )
        )
        self.async_on_remove(
            self.hass.bus.async_listen_once(
                EVENT_HOMEASSISTANT_STARTED, self._async_recompute
            )
        )

    @callback
    def _async_recompute(self, _: datetime | Event | None = None) -> None:
        """Force a state write using the latest data."""
        self.async_write_ha_state()
