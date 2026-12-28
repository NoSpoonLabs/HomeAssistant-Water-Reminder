"""Constants for Water Reminder."""

from __future__ import annotations

import re
from typing import Final

DOMAIN: Final = "water_reminder"

CONF_NOTIFY_SERVICE: Final = "notify_service"  # config entry v1, single target
CONF_NOTIFY_SERVICES: Final = "notify_services"
CONF_ALARM_ENTITY: Final = "alarm_entity"
CONF_QUIET_ALARM_STATES: Final = "quiet_alarm_states"
CONF_CLEAR_AFTER: Final = "clear_after"
CONF_EXCLUDED_TIMES: Final = "excluded_times"  # local times as "HH:MM"
CONF_TITLE: Final = "title"
CONF_MESSAGE: Final = "message"

# 24-hour "HH:MM", as sent by the time fields in every UI language.
TIME_PATTERN: Final = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")

DEFAULT_QUIET_ALARM_STATES: Final = ["armed_night"]
DEFAULT_CLEAR_AFTER: Final = 60  # seconds, 0 = keep notification
DEFAULT_INTERVAL: Final = 30  # minutes
MIN_INTERVAL: Final = 5
MAX_INTERVAL: Final = 240

ALARM_STATES: Final = [
    "armed_home",
    "armed_away",
    "armed_night",
    "armed_vacation",
    "armed_custom_bypass",
]

NOTIFICATION_TAG: Final = "water_reminder"
NOTIFICATION_IMAGE_URL: Final = "/water_reminder/notification.png"

# Actionable notification id prefixes (event mobile_app_notification_action);
# the entry id is appended so each entry only reacts to its own taps.
ACTION_OK: Final = "WATER_REMINDER_OK"
ACTION_PAUSE_1H: Final = "WATER_REMINDER_PAUSE_1H"
ACTION_PAUSE_3H: Final = "WATER_REMINDER_PAUSE_3H"
ACTION_PAUSE_TODAY: Final = "WATER_REMINDER_PAUSE_TODAY"

# Status sensor values.
STATUS_OFF: Final = "off"
STATUS_ACTIVE: Final = "active"
STATUS_PAUSED: Final = "paused"
STATUS_QUIET_ALARM: Final = "quiet_alarm"
STATUS_QUIET_FOCUS: Final = "quiet_focus"
STATUSES: Final = [
    STATUS_OFF,
    STATUS_ACTIVE,
    STATUS_PAUSED,
    STATUS_QUIET_ALARM,
    STATUS_QUIET_FOCUS,
]
