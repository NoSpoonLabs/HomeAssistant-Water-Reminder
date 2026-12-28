"""Behaviour tests: schedule, quiet rules, pause, clear."""

from __future__ import annotations

from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.water_reminder.const import (
    ACTION_OK,
    ACTION_PAUSE_1H,
    ACTION_PAUSE_TODAY,
    CONF_EXCLUDED_TIMES,
    CONF_NOTIFY_SERVICE,
    CONF_NOTIFY_SERVICES,
    DOMAIN,
)

from .conftest import ALARM, NOTIFY, setup_entry

SWITCH = "switch.water_reminder"
FOCUS = "switch.water_reminder_quiet_focus"
INTERVAL = "number.water_reminder_interval"
STATUS = "sensor.water_reminder_status"
NEXT = "sensor.water_reminder_next_reminder"
PAUSED = "sensor.water_reminder_paused_until"


async def _advance(hass: HomeAssistant, freezer: FrozenDateTimeFactory, **delta) -> None:
    freezer.tick(timedelta(**delta))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def _pushes(sent):
    return [c for c in sent if c["message"] != "clear_notification"]


def _clears(sent):
    return [c for c in sent if c["message"] == "clear_notification"]


async def test_entities_created(hass: HomeAssistant, entry) -> None:
    for entity_id in (SWITCH, FOCUS, INTERVAL, STATUS, NEXT, PAUSED):
        assert hass.states.get(entity_id), entity_id
    assert hass.states.get(SWITCH).state == "on"
    assert hass.states.get(INTERVAL).state == "30"
    assert hass.states.get(STATUS).state == "active"
    buttons = {s.entity_id for s in hass.states.async_all("button")}
    assert buttons == {
        "button.water_reminder_send_test",
        "button.water_reminder_pause_1_h",
        "button.water_reminder_pause_3_h",
        "button.water_reminder_pause_today",
        "button.water_reminder_resume",
    }


async def test_push_and_clear(hass: HomeAssistant, entry, sent, freezer) -> None:
    await _advance(hass, freezer, minutes=29)
    assert sent == []
    await _advance(hass, freezer, minutes=1, seconds=1)
    assert len(_pushes(sent)) == 1
    push = _pushes(sent)[0]
    assert push["data"]["tag"] == "water_reminder"
    assert push["data"]["image"] == "/water_reminder/notification.png"
    actions = push["data"]["actions"]
    assert [a["action"] for a in actions[:2]] == [
        f"{ACTION_OK}_{entry.entry_id}",
        f"{ACTION_PAUSE_1H}_{entry.entry_id}",
    ]
    assert [a["title"] for a in actions] == [
        "OK",
        "Pause for 1 h",
        "Pause for 3 h",
        "Pause for today",
    ]
    assert _clears(sent) == []
    await _advance(hass, freezer, seconds=61)
    assert len(_clears(sent)) == 1
    # Next cycle.
    await _advance(hass, freezer, minutes=30)
    assert len(_pushes(sent)) == 2


async def test_interval_change_reschedules(hass: HomeAssistant, entry, sent, freezer) -> None:
    await hass.services.async_call(
        "number", "set_value", {"entity_id": INTERVAL, "value": 10}, blocking=True
    )
    await _advance(hass, freezer, minutes=10, seconds=1)
    assert len(_pushes(sent)) == 1


async def test_alarm_quiet(hass: HomeAssistant, entry, sent, freezer) -> None:
    hass.states.async_set(ALARM, "armed_night")
    await hass.async_block_till_done()
    assert hass.states.get(STATUS).state == "quiet_alarm"
    await _advance(hass, freezer, minutes=31)
    assert _pushes(sent) == []
    hass.states.async_set(ALARM, "armed_home")  # not quiet by default
    await _advance(hass, freezer, minutes=30)
    assert len(_pushes(sent)) == 1


async def test_focus_quiet(hass: HomeAssistant, entry, sent, freezer) -> None:
    await hass.services.async_call("switch", "turn_on", {"entity_id": FOCUS}, blocking=True)
    assert hass.states.get(STATUS).state == "quiet_focus"
    await _advance(hass, freezer, minutes=31)
    assert _pushes(sent) == []


async def test_disabled(hass: HomeAssistant, entry, sent, freezer) -> None:
    await hass.services.async_call("switch", "turn_off", {"entity_id": SWITCH}, blocking=True)
    assert hass.states.get(STATUS).state == "off"
    assert hass.states.get(NEXT).state == "unknown"
    await _advance(hass, freezer, minutes=90)
    assert sent == []


async def test_pause_button_and_expiry(hass: HomeAssistant, entry, sent, freezer) -> None:
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.water_reminder_pause_1_h"}, blocking=True
    )
    assert hass.states.get(STATUS).state == "paused"
    await _advance(hass, freezer, minutes=31)
    assert _pushes(sent) == []
    await _advance(hass, freezer, minutes=30)  # pause ends at 60 min, same as 2nd tick
    assert hass.states.get(STATUS).state == "active"
    assert hass.states.get(PAUSED).state == "unknown"
    assert len(_pushes(sent)) == 1


async def test_resume_button(hass: HomeAssistant, entry, sent, freezer) -> None:
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.water_reminder_pause_today"}, blocking=True
    )
    assert hass.states.get(STATUS).state == "paused"
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.water_reminder_resume"}, blocking=True
    )
    assert hass.states.get(STATUS).state == "active"


async def test_notification_actions(hass: HomeAssistant, entry, sent) -> None:
    # Foreign actions and taps meant for another entry are ignored.
    for action in ("OTHER", ACTION_PAUSE_TODAY, f"{ACTION_PAUSE_TODAY}_other_entry"):
        hass.bus.async_fire("mobile_app_notification_action", {"action": action})
        await hass.async_block_till_done()
    assert entry.runtime_data.paused_until is None
    assert _clears(sent) == []

    hass.bus.async_fire(
        "mobile_app_notification_action", {"action": f"{ACTION_PAUSE_TODAY}_{entry.entry_id}"}
    )
    await hass.async_block_till_done()
    paused = entry.runtime_data.paused_until
    assert paused == dt_util.start_of_local_day() + timedelta(days=1)
    assert len(_clears(sent)) == 1

    # OK only removes the notification.
    entry.runtime_data.resume()
    hass.bus.async_fire(
        "mobile_app_notification_action", {"action": f"{ACTION_OK}_{entry.entry_id}"}
    )
    await hass.async_block_till_done()
    assert entry.runtime_data.paused_until is None
    assert len(_clears(sent)) == 2


async def test_state_persists(hass: HomeAssistant, entry, sent, freezer) -> None:
    await hass.services.async_call(
        "number", "set_value", {"entity_id": INTERVAL, "value": 45}, blocking=True
    )
    await hass.services.async_call("switch", "turn_on", {"entity_id": FOCUS}, blocking=True)
    await _advance(hass, freezer, seconds=2)  # delayed save
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(INTERVAL).state == "45"
    assert hass.states.get(FOCUS).state == "on"


async def test_reload_keeps_unsaved_state(hass: HomeAssistant, entry, sent) -> None:
    """A reload right after a change must not load stale state from disk."""
    await hass.services.async_call("switch", "turn_on", {"entity_id": FOCUS}, blocking=True)
    assert await hass.config_entries.async_reload(entry.entry_id)  # within the save delay
    await hass.async_block_till_done()
    assert hass.states.get(FOCUS).state == "on"


async def test_unload(hass: HomeAssistant, entry, sent, freezer) -> None:
    assert await hass.config_entries.async_unload(entry.entry_id)
    await _advance(hass, freezer, minutes=31)
    assert sent == []


async def test_migrate_v1_without_alarm(hass: HomeAssistant, sent, freezer) -> None:
    """A v1 entry (single notify service) is migrated to a target list."""
    e = MockConfigEntry(domain=DOMAIN, unique_id=NOTIFY, data={CONF_NOTIFY_SERVICE: NOTIFY})
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    assert e.version == 2
    assert e.data == {CONF_NOTIFY_SERVICES: [NOTIFY]}
    await _advance(hass, freezer, minutes=31)
    assert len(_pushes(sent)) == 1


async def test_aligned_to_the_hour(hass: HomeAssistant, sent, freezer) -> None:
    """Pushes land on hh:00 / hh:30, whenever the reminder was started."""
    freezer.move_to("2026-11-16T10:07:00-08:00")
    e = MockConfigEntry(domain=DOMAIN, version=2, data={CONF_NOTIFY_SERVICES: [NOTIFY]})
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    assert dt_util.as_local(e.runtime_data.next_push).strftime("%H:%M:%S") == "10:30:00"
    await _advance(hass, freezer, minutes=23, seconds=1)
    assert len(_pushes(sent)) == 1
    assert dt_util.as_local(e.runtime_data.next_push).strftime("%H:%M:%S") == "11:00:00"


async def test_interval_restarts_at_midnight(hass: HomeAssistant, entry, freezer) -> None:
    """Intervals that do not divide a day restart at 00:00."""
    reminder = entry.runtime_data
    reminder.set_interval(45)
    after = dt_util.as_utc(dt_util.parse_datetime("2026-11-16T23:40:00-08:00"))
    assert dt_util.as_local(reminder._next_slot(after)).strftime("%d %H:%M") == "17 00:00"
    after = dt_util.as_utc(dt_util.parse_datetime("2026-11-17T00:00:00-08:00"))
    assert dt_util.as_local(reminder._next_slot(after)).strftime("%d %H:%M") == "17 00:45"


async def test_repeated_hour_sends_no_burst(hass: HomeAssistant, sent, freezer) -> None:
    """A start in the repeated hour (clocks go back) waits for the next slot of that hour."""
    freezer.move_to("2026-11-01T01:10:00-08:00")  # second 01:10; the first one was at -07:00
    e = MockConfigEntry(domain=DOMAIN, version=2, data={CONF_NOTIFY_SERVICES: [NOTIFY]})
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    reminder = e.runtime_data
    assert reminder.next_push == dt_util.parse_datetime("2026-11-01T01:30:00-08:00")
    await _advance(hass, freezer, minutes=19)
    assert sent == []
    await _advance(hass, freezer, minutes=1, seconds=1)
    assert len(_pushes(sent)) == 1
    assert reminder.next_push == dt_util.parse_datetime("2026-11-01T02:00:00-08:00")


@pytest.mark.parametrize("day", ["2026-11-01", "2027-03-14"])
@pytest.mark.parametrize("interval", [5, 30, 45, 240])
async def test_next_slot_is_always_later(hass: HomeAssistant, entry, day, interval) -> None:
    """On both clock change days every slot lies in the future, whenever it is computed."""
    reminder = entry.runtime_data
    reminder.set_interval(interval)
    start = dt_util.as_utc(dt_util.parse_datetime(f"{day}T00:00:00-08:00"))
    for minute in range(24 * 60):
        after = start + timedelta(minutes=minute)
        assert reminder._next_slot(after) > after, dt_util.as_local(after)


async def test_multiple_targets(hass: HomeAssistant, sent, freezer) -> None:
    ipad: list[dict] = []

    async def _ipad(call: ServiceCall) -> None:
        ipad.append(dict(call.data))

    hass.services.async_register("notify", "mobile_app_test_ipad", _ipad)
    e = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={CONF_NOTIFY_SERVICES: [NOTIFY, "notify.mobile_app_test_ipad"]},
    )
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    await _advance(hass, freezer, minutes=30, seconds=1)
    assert len(_pushes(sent)) == len(_pushes(ipad)) == 1
    await _advance(hass, freezer, seconds=61)
    assert len(_clears(sent)) == len(_clears(ipad)) == 1


async def test_test_button(hass: HomeAssistant, entry, sent) -> None:
    test = {"entity_id": "button.water_reminder_send_test"}
    await hass.services.async_call("button", "press", test, blocking=True)
    assert len(_pushes(sent)) == 1

    await hass.services.async_call("switch", "turn_on", {"entity_id": FOCUS}, blocking=True)
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call("button", "press", test, blocking=True)
    assert err.value.translation_key == "test_quiet_focus"

    hass.states.async_set(ALARM, "armed_night")
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call("button", "press", test, blocking=True)
    assert err.value.translation_key == "test_quiet_alarm"
    assert len(_pushes(sent)) == 1


async def test_notification_image_served(hass: HomeAssistant, entry, hass_client) -> None:
    client = await hass_client()
    resp = await client.get("/water_reminder/notification.png")
    assert resp.status == 200
    assert (await resp.read()).startswith(b"\x89PNG")


async def _setup_excluding(hass: HomeAssistant, times: list[str]) -> MockConfigEntry:
    """Set up a reminder with excluded times."""
    return await setup_entry(hass, **{CONF_EXCLUDED_TIMES: times})


def _local(value: str):
    """Local (US/Pacific) wall time as UTC."""
    return dt_util.as_utc(dt_util.parse_datetime(value))


async def test_excluded_times_over_a_day(hass: HomeAssistant, sent, freezer) -> None:
    """Over 24 h exactly the excluded slots are missing, on every day."""
    excluded = ["17:00", "18:30", "23:30"]
    await _setup_excluding(hass, excluded)
    slots, pushed = [], []
    for _ in range(48):  # 10:30 today until 10:00 tomorrow
        before = len(_pushes(sent))
        await _advance(hass, freezer, minutes=30)
        slots.append(dt_util.now().strftime("%H:%M"))
        pushed += slots[-1:] * (len(_pushes(sent)) - before)
    assert pushed == [slot for slot in slots if slot not in excluded]


async def test_excluded_time_not_shown_as_next(hass: HomeAssistant, sent) -> None:
    """The sensor skips an excluded slot, also several in a row and over midnight."""
    e = await _setup_excluding(hass, ["10:30", "11:00", "23:30", "00:00"])
    shown = dt_util.parse_datetime(hass.states.get(NEXT).state)
    assert shown == _local("2026-11-16T11:30:00")
    assert e.runtime_data._next_push(_local("2026-11-16T23:00:00")) == _local("2026-11-17T00:30:00")


async def test_excluded_time_matches_exactly(hass: HomeAssistant, sent) -> None:
    """A time that is not a regular slot changes nothing."""
    e = await _setup_excluding(hass, ["10:29", "10:31"])
    assert e.runtime_data.next_push == _local("2026-11-16T10:30:00")


async def test_all_slots_excluded(hass: HomeAssistant, sent, freezer) -> None:
    """With every slot excluded nothing is scheduled; a shorter interval brings it back."""
    e = await _setup_excluding(hass, ["00:00", "04:00", "08:00", "12:00", "16:00", "20:00"])
    e.runtime_data.set_interval(240)
    await hass.async_block_till_done()
    assert hass.states.get(NEXT).state == "unknown"
    await _advance(hass, freezer, hours=6)
    assert sent == []
    e.runtime_data.set_interval(30)
    assert e.runtime_data.next_push == _local("2026-11-16T16:30:00")


async def test_excluded_time_keeps_test_button(hass: HomeAssistant, sent, freezer) -> None:
    """Excluded times only affect the schedule, not a reminder requested by hand."""
    freezer.move_to("2026-11-16T17:00:00-08:00")
    await _setup_excluding(hass, ["17:00"])
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.water_reminder_send_test"}, blocking=True
    )
    assert len(_pushes(sent)) == 1


async def test_excluded_time_on_clock_change(hass: HomeAssistant, sent) -> None:
    """02:00 does not exist on 2027-03-14; the push due then is a 03:00 push."""
    e = await _setup_excluding(hass, ["03:00"])
    assert e.runtime_data._next_push(_local("2027-03-14T01:30:00")) == _local("2027-03-14T03:30:00")
