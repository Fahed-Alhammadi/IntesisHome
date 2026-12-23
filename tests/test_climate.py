"""The climate entity: what it shows and what it sends."""
from __future__ import annotations

import asyncio

import pytest

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .fake_cloud import (
    FAN,
    MODE,
    MODE_COOL,
    MODE_FAN,
    MODE_HEAT,
    MODES,
    POWER,
    PRESET,
    SETPOINT,
    SETPOINT_MIN,
    VANE_HORIZONTAL,
    VANE_VERTICAL,
)

CLIMATE = "climate.living_room"


@pytest.fixture
def call(hass):
    """Return a function that calls a climate action on the unit."""

    async def _call(action: str, **data) -> None:
        await hass.services.async_call(
            "climate", action, {"entity_id": CLIMATE, **data}, blocking=True
        )

    return _call


async def test_state(hass, setup) -> None:
    """Everything the unit reports is shown, and only what it can do."""
    state = hass.states.get(CLIMATE)
    assert state.state == "cool"
    shown = state.attributes
    assert set(shown["hvac_modes"]) == {
        "off",
        "auto",
        "heat",
        "dry",
        "fan_only",
        "cool",
    }
    assert shown["current_temperature"] == 26.5
    assert shown["temperature"] == 24
    assert shown["max_temp"] == 30
    assert shown["fan_mode"] == "medium"
    assert shown["fan_modes"] == ["auto", "low", "medium", "high"]
    assert shown["swing_mode"] == "Swing"
    assert shown["swing_modes"] == ["off", "Position1", "Swing"]
    assert shown["swing_horizontal_mode"] == "Position1"
    assert shown["swing_horizontal_modes"] == ["off", "Position1", "Position2"]
    assert shown["preset_mode"] == "comfort"
    assert shown["icon"] == "mdi:snowflake"
    assert shown["rssi"] == -58
    assert shown["run_hours"] == 1200


@pytest.mark.parametrize(("reported", "offered"), [(200, 18), (160, 16)])
async def test_lowest_temperature(hass, cloud, entry, reported, offered) -> None:
    """18 °C is always offered, and less when the unit allows it."""
    cloud.state[SETPOINT_MIN] = reported

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(CLIMATE).attributes["min_temp"] == offered


async def test_modes_reported_late(hass, cloud, entry, pass_time) -> None:
    """Modes appear once the unit reports them, without a reload."""
    modes = cloud.state.pop(MODES)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).attributes["hvac_modes"] == ["off"]

    cloud.state[MODES] = modes
    await pass_time()

    assert "cool" in hass.states.get(CLIMATE).attributes["hvac_modes"]


async def test_preset_reported_late(hass, cloud, entry, pass_time) -> None:
    """The same goes for presets."""
    preset = cloud.state.pop(PRESET)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert "preset_mode" not in hass.states.get(CLIMATE).attributes

    cloud.state[PRESET] = preset
    await pass_time(2)

    assert hass.states.get(CLIMATE).attributes["preset_mode"] == "comfort"


async def test_turn_off_shows_at_once(hass, cloud, setup, call) -> None:
    """The card does not stay on "cool" until the next poll."""
    polls = cloud.polls

    await call("turn_off")

    assert cloud.commands == [(POWER, 0)]
    assert hass.states.get(CLIMATE).state == "off"
    assert cloud.polls == polls


async def test_turn_on_and_toggle(hass, cloud, setup, call) -> None:
    """Both follow the state that was just set, not the last poll."""
    await call("turn_off")
    await call("toggle")
    assert hass.states.get(CLIMATE).state == "cool"

    await call("toggle")
    assert hass.states.get(CLIMATE).state == "off"

    await call("turn_on")
    assert hass.states.get(CLIMATE).state == "cool"
    assert cloud.commands == [(POWER, 0), (POWER, 1), (POWER, 0), (POWER, 1)]


async def test_mode_always_powers_on_first(hass, cloud, setup, call) -> None:
    """Someone may have used the remote since the last poll.

    Home Assistant still thinks the unit is on here, but it is off.
    """
    cloud.state[POWER] = 0

    await call("set_hvac_mode", hvac_mode="heat")

    assert cloud.commands == [(POWER, 1), (MODE, MODE_HEAT), (SETPOINT, 240)]
    assert hass.states.get(CLIMATE).state == "heat"


async def test_mode_off(hass, cloud, setup, call) -> None:
    """Off is a power command, not a mode."""
    await call("set_hvac_mode", hvac_mode="off")

    assert cloud.commands == [(POWER, 0)]
    assert hass.states.get(CLIMATE).state == "off"


async def test_temperature(hass, cloud, setup, call) -> None:
    """The cloud counts in tenths of a degree."""
    await call("set_temperature", temperature=22)

    assert cloud.commands == [(SETPOINT, 220)]
    assert hass.states.get(CLIMATE).attributes["temperature"] == 22


async def test_temperature_with_mode(hass, cloud, setup, call) -> None:
    """The example automation in the README does this."""
    cloud.state[POWER] = 0

    await call("set_temperature", temperature=23, hvac_mode="cool")

    assert cloud.commands == [(POWER, 1), (MODE, MODE_COOL), (SETPOINT, 230)]
    state = hass.states.get(CLIMATE)
    assert state.state == "cool"
    assert state.attributes["temperature"] == 23


async def test_temperature_with_mode_off(hass, cloud, setup, call) -> None:
    """The unit goes off and remembers the temperature."""
    await call("set_temperature", temperature=23, hvac_mode="off")

    assert cloud.commands == [(POWER, 0), (SETPOINT, 230)]
    assert hass.states.get(CLIMATE).state == "off"


async def test_unsupported_mode_sends_nothing(hass, cloud, setup, call) -> None:
    """Home Assistant does not check the mode that comes with a temperature."""
    await call("turn_off")
    cloud.commands.clear()

    with pytest.raises(ServiceValidationError, match="heat_cool"):
        await call("set_temperature", temperature=22, hvac_mode="heat_cool")

    assert cloud.commands == []


@pytest.mark.parametrize(
    ("refused", "shown"), [(MODE, "cool"), (SETPOINT, "heat")]
)
async def test_mode_change_that_stops_halfway(
    hass, cloud, setup, call, refused, shown
) -> None:
    """The card shows what the unit does now, not what it did before."""
    await call("turn_off")
    cloud.refuse_uids = {refused}

    with pytest.raises(HomeAssistantError):
        await call("set_hvac_mode", hvac_mode="heat")

    assert hass.states.get(CLIMATE).state == shown


async def test_mode_while_the_unit_is_missing(
    hass, cloud, setup, call, pass_time
) -> None:
    """A reply without the unit must not turn it into a heat pump."""
    cloud.state.clear()
    await pass_time()

    await call("set_hvac_mode", hvac_mode="heat")

    assert cloud.commands == [(POWER, 1), (MODE, MODE_HEAT), (SETPOINT, 240)]


async def test_no_target_temperature_in_fan_mode(hass, setup, call) -> None:
    """A fan has no temperature to aim for."""
    await call("set_hvac_mode", hvac_mode="fan_only")

    state = hass.states.get(CLIMATE)
    assert state.state == "fan_only"
    assert state.attributes["temperature"] is None


@pytest.mark.parametrize(
    ("action", "field", "value", "command"),
    [
        ("set_fan_mode", "fan_mode", "high", (FAN, 3)),
        ("set_swing_mode", "swing_mode", "Position1", (VANE_VERTICAL, 1)),
        ("set_swing_mode", "swing_mode", "off", (VANE_VERTICAL, 0)),
        (
            "set_swing_horizontal_mode",
            "swing_horizontal_mode",
            "Position2",
            (VANE_HORIZONTAL, 2),
        ),
        ("set_preset_mode", "preset_mode", "eco", (PRESET, 1)),
        ("set_preset_mode", "preset_mode", "boost", (PRESET, 2)),
    ],
)
async def test_other_settings(
    hass, cloud, setup, call, action, field, value, command
) -> None:
    """Fan, swing and presets are sent, and shown at once."""
    await call(action, **{field: value})

    assert cloud.commands == [command]
    assert hass.states.get(CLIMATE).attributes[field] == value


async def test_command_is_tried_again(hass, cloud, setup, call) -> None:
    """One hiccup of the portal goes unnoticed."""
    cloud.refuse_commands = 1

    await call("turn_off")

    assert cloud.command_attempts == 2
    assert cloud.commands == [(POWER, 0)]
    assert hass.states.get(CLIMATE).state == "off"


async def test_refused_command_is_an_error(hass, cloud, setup, call) -> None:
    """After the second try the user sees an error, and the true state."""
    cloud.refuse_commands = 2

    with pytest.raises(HomeAssistantError, match="did not acknowledge power off"):
        await call("turn_off")

    assert cloud.command_attempts == 2
    assert cloud.commands == []
    assert hass.states.get(CLIMATE).state == "cool"


async def test_quick_commands_keep_their_order(hass, cloud, setup, call) -> None:
    """A retry of the first command does not let the second one overtake it."""
    cloud.refuse_commands = 1

    await asyncio.gather(
        call("set_temperature", temperature=25),
        call("set_temperature", temperature=26),
    )

    assert cloud.commands == [(SETPOINT, 250), (SETPOINT, 260)]
    assert hass.states.get(CLIMATE).attributes["temperature"] == 26


@pytest.mark.parametrize("with_mode", [{}, {"temperature": 22}])
async def test_temperature_during_a_mode_change(
    hass, cloud, setup, call, with_mode
) -> None:
    """The temperature chosen last wins, not the one the mode change sends."""
    action = "set_temperature" if with_mode else "set_hvac_mode"
    cloud.command_delay = asyncio.Event()
    mode_change = hass.async_create_task(call(action, hvac_mode="heat", **with_mode))
    while not cloud.commands:
        await asyncio.sleep(0)
    cloud.command_delay.set()
    while len(cloud.commands) < 2:  # the mode is with the portal now
        cloud.command_delay = asyncio.Event()
        await asyncio.sleep(0)

    temperature = hass.async_create_task(call("set_temperature", temperature=25))
    for _ in range(10):
        await asyncio.sleep(0)
    cloud.command_delay.set()
    cloud.command_delay = None
    await asyncio.gather(mode_change, temperature)

    assert cloud.commands[:2] == [(POWER, 1), (MODE, MODE_HEAT)]
    assert cloud.commands[-1] == (SETPOINT, 250)
    assert hass.states.get(CLIMATE).attributes["temperature"] == 25


async def test_mode_before_the_unit_lists_its_modes(hass, cloud, entry, call) -> None:
    """An automation right after a restart must not fail over a late list."""
    del cloud.state[MODES]
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await call("set_temperature", temperature=23, hvac_mode="cool")

    assert cloud.commands == [(POWER, 1), (MODE, MODE_COOL), (SETPOINT, 230)]


async def test_mode_change_from_the_remote(hass, cloud, setup, pass_time) -> None:
    """The mode and its icon follow the unit."""
    cloud.state[MODE] = MODE_FAN

    await pass_time()

    state = hass.states.get(CLIMATE)
    assert state.state == "fan_only"
    assert state.attributes["icon"] == "mdi:fan"
