"""Constants for China Calendar integration."""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "china_calendar"

PLATFORMS: list[str] = ["calendar", "binary_sensor", "sensor"]

# Configuration keys
CONF_URL = "url"
CONF_VERIFY_SSL = "verify_ssl"
CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_UPDATE_INTERVAL = "update_interval"
CONF_NAME = "name"

# Defaults
DEFAULT_NAME = "中国日历"
DEFAULT_VERIFY_SSL = True
DEFAULT_UPDATE_INTERVAL_HOURS = 24

# Update schedule
UPDATE_INTERVAL = timedelta(hours=DEFAULT_UPDATE_INTERVAL_HOURS)

# Event classification keywords
KEYWORD_WORKDAY = "上班"          # 调休补班：周末但要上班
KEYWORD_HOLIDAY = "假"            # 放假类事件（假期/节/休）

# Entity id suffixes
SUFFIX_WORKDAY_CALENDAR = "workday"
SUFFIX_HOLIDAY_CALENDAR = "holiday"
SUFFIX_WORKDAY_BINARY = "is_workday"
SUFFIX_DAY_TYPE = "day_type"
