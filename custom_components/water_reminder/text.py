"""Excluded times as an editable text, so they can be seen and changed on the device page."""

from __future__ import annotations

import re

from homeassistant.components.text import TextEntity
from homeassistant.const import MAX_LENGTH_STATE_STATE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import WaterReminderConfigEntry
from .const import DOMAIN, TIME_PATTERN
from .entity import WaterReminderEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WaterReminderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([ExcludedTimesText(entry.runtime_data, "excluded_times")])


class ExcludedTimesText(WaterReminderEntity, TextEntity):
    """Comma-separated list of the excluded times; the same setting as in the options."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_max = MAX_LENGTH_STATE_STATE  # the default of 100 only fits 14 times

    @property
    def native_value(self) -> str | None:
        value = ", ".join(self.reminder.excluded_times)
        # The options accept more times than a state can hold; unknown is better than an error.
        return value if len(value) <= self.native_max else None

    async def async_set_value(self, value: str) -> None:
        times = sorted({time for time in re.split(r"[,;\s]+", value) if time})
        if not all(TIME_PATTERN.fullmatch(time) for time in times):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="invalid_time")
        self.reminder.set_excluded_times(times)
