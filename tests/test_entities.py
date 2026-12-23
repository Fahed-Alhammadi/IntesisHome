"""Sensors, binary sensors and the reset filter button."""
from __future__ import annotations

import pytest

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .fake_cloud import (
    ALARM,
    ERROR_CODE,
    FILTER_CLEAN,
    FILTER_DUE,
    NO_VALUE,
    OUTDOOR_TEMPERATURE,
    RSSI,
)

BUTTON = "button.living_room_reset_filter"


async def test_values(hass, setup) -> None:
    """Each entity shows what the unit reports."""
    for entity_id, value in {
        "sensor.living_room_outdoor_temperature": 38.5,
        "sensor.living_room_wi_fi_signal_strength": -58,
        "sensor.living_room_filter_due": 300,
    }.items():
        assert float(hass.states.get(entity_id).state) == value, entity_id
    assert hass.states.get("binary_sensor.living_room_problem").state == "off"
    assert hass.states.get("binary_sensor.living_room_filter").state == "off"
    assert hass.states.get("binary_sensor.living_room_connectivity").state == "on"


async def test_error_code_is_off_by_default(hass, setup) -> None:
    """The error code exists, but the user has to turn it on."""
    entity = er.async_get(hass).async_get("sensor.living_room_error_code")
    assert entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION


async def test_error_code(hass, cloud, setup, entity_registry) -> None:
    """The code is a whole number, as in the manual of the unit."""
    entity_id = "sensor.living_room_error_code"
    cloud.state[ERROR_CODE] = 36
    entity_registry.async_update_entity(entity_id, disabled_by=None)

    assert await hass.config_entries.async_reload(setup.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == "36"


async def test_below_zero_outside(hass, cloud, setup, pass_time) -> None:
    """The cloud sends negative temperatures as large numbers."""
    cloud.state[OUTDOOR_TEMPERATURE] = 65536 - 55

    await pass_time()

    state = hass.states.get("sensor.living_room_outdoor_temperature")
    assert float(state.state) == -5.5


async def test_alarm_and_filter(hass, cloud, setup, pass_time) -> None:
    """Both turn on when the unit reports them."""
    cloud.state[ALARM] = 1
    cloud.state[FILTER_CLEAN] = 1

    await pass_time()

    assert hass.states.get("binary_sensor.living_room_problem").state == "on"
    assert hass.states.get("binary_sensor.living_room_filter").state == "on"


async def test_no_value_is_not_ok(hass, cloud, setup, pass_time) -> None:
    """Without a value nobody knows whether there is a problem."""
    cloud.state[ALARM] = NO_VALUE
    cloud.state[FILTER_CLEAN] = NO_VALUE

    await pass_time()

    assert hass.states.get("binary_sensor.living_room_problem").state == "unknown"
    assert hass.states.get("binary_sensor.living_room_filter").state == "unknown"


async def test_only_what_the_unit_reports(hass, cloud, entry) -> None:
    """A simple unit gets no empty entities."""
    for uid in (
        ALARM,
        ERROR_CODE,
        FILTER_CLEAN,
        FILTER_DUE,
        OUTDOOR_TEMPERATURE,
        RSSI,
    ):
        del cloud.state[uid]

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert {entity.entity_id for entity in entities} == {
        "climate.living_room",
        "binary_sensor.living_room_connectivity",
    }


async def test_reset_filter(hass, cloud, setup) -> None:
    """The button clears the reminder on the unit."""
    await hass.services.async_call(
        "button", "press", {"entity_id": BUTTON}, blocking=True
    )

    assert cloud.commands == [(FILTER_DUE, 0)]


async def test_reset_filter_refused(hass, cloud, setup) -> None:
    """A refused reset is an error, like any other command."""
    cloud.refuse_commands = 2

    with pytest.raises(HomeAssistantError, match="did not acknowledge filter reset"):
        await hass.services.async_call(
            "button", "press", {"entity_id": BUTTON}, blocking=True
        )
