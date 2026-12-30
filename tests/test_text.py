"""Tests for the excluded times on the device page."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.water_reminder.const import CONF_CLEAR_AFTER, CONF_EXCLUDED_TIMES

from .conftest import setup_entry

TEXT = "text.water_reminder_excluded_times"
NEXT = "sensor.water_reminder_next_reminder"


async def _set(hass: HomeAssistant, value: str) -> None:
    await hass.services.async_call(
        "text", "set_value", {"entity_id": TEXT, "value": value}, blocking=True
    )
    await hass.async_block_till_done()


async def test_shows_configured_times(hass: HomeAssistant, sent) -> None:
    await setup_entry(hass, **{CONF_EXCLUDED_TIMES: ["17:00", "18:30"]})
    assert hass.states.get(TEXT).state == "17:00, 18:30"


async def test_edit_and_clear(hass: HomeAssistant, sent) -> None:
    """Input is sorted and de-duplicated, applied at once, and keeps the other settings."""
    entry = await setup_entry(hass, **{CONF_CLEAR_AFTER: 120})
    before = hass.states.get(NEXT).state

    await _set(hass, "18:30,10:30; 17:00 17:00")
    assert hass.states.get(TEXT).state == "10:30, 17:00, 18:30"
    assert entry.options[CONF_EXCLUDED_TIMES] == ["10:30", "17:00", "18:30"]
    assert entry.runtime_data.clear_after == 120
    next_push = dt_util.as_local(dt_util.parse_datetime(hass.states.get(NEXT).state))
    assert next_push.strftime("%H:%M") == "11:00"

    await _set(hass, "")
    assert hass.states.get(TEXT).state == ""
    assert hass.states.get(NEXT).state == before


@pytest.mark.parametrize("value", ["25:99", "1830", "17:00, 5 pm"])
async def test_invalid_time_changes_nothing(hass: HomeAssistant, sent, value: str) -> None:
    entry = await setup_entry(hass, **{CONF_EXCLUDED_TIMES: ["17:00"]})
    with pytest.raises(ServiceValidationError) as err:
        await _set(hass, value)
    assert err.value.translation_key == "invalid_time"
    assert entry.runtime_data.excluded_times == ["17:00"]


@pytest.mark.parametrize(("count", "shown"), [(36, True), (37, False)])
async def test_many_times(hass: HomeAssistant, sent, count: int, shown: bool) -> None:
    """More times than fit into a state still work, only the field shows unknown."""
    times = [f"{i // 2:02}:{i % 2 * 30:02}" for i in range(count)]
    entry = await setup_entry(hass, **{CONF_EXCLUDED_TIMES: times})
    assert hass.states.get(TEXT).state == (", ".join(times) if shown else "unknown")
    assert entry.runtime_data.excluded_times == times
