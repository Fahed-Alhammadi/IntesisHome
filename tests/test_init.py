"""Setup, outages, the watchdog and unloading."""
from __future__ import annotations

import aiohttp
import pytest

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState

from .fake_cloud import TEMPERATURE

CLIMATE = "climate.living_room"
CONNECTIVITY = "binary_sensor.living_room_connectivity"

TROUBLE = [
    pytest.param(aiohttp.ServerDisconnectedError(), id="disconnected"),
    pytest.param(TimeoutError(), id="timeout"),
    pytest.param("html", id="html-error-page"),
]


def reauth_flows(hass):
    """Return the open "enter your new password" prompts."""
    return [
        flow
        for flow in hass.config_entries.flow.async_progress()
        if flow["context"]["source"] == SOURCE_REAUTH
    ]


async def test_setup_and_unload(hass, cloud, setup) -> None:
    """Unloading stops the updates and closes the portal session."""
    assert setup.state is ConfigEntryState.LOADED
    controller = setup.runtime_data
    await hass.services.async_call(
        "climate", "turn_off", {"entity_id": CLIMATE}, blocking=True
    )

    assert await hass.config_entries.async_unload(setup.entry_id)

    assert setup.state is ConfigEntryState.NOT_LOADED
    assert controller._poll_task is None
    assert cloud.portal_sessions
    assert all(session.closed for session in cloud.portal_sessions)


@pytest.mark.parametrize("trouble", TROUBLE)
async def test_setup_is_retried_when_the_cloud_is_down(
    hass, cloud, entry, trouble
) -> None:
    """An outage at setup is retried, whatever the cloud answers."""
    cloud.trouble = trouble

    await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_is_retried_without_devices(hass, cloud, entry) -> None:
    """An account that lists no units is tried again later."""
    cloud.has_devices = False

    await hass.config_entries.async_setup(entry.entry_id)

    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_asks_for_a_new_password(hass, cloud, entry) -> None:
    """A rejected password at setup brings up the prompt."""
    cloud.password = "changed"

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert len(reauth_flows(hass)) == 1


async def test_change_from_the_remote_shows_within_a_minute(
    hass, cloud, setup, pass_time
) -> None:
    """The next poll brings in what changed outside Home Assistant."""
    cloud.state[TEMPERATURE] = 251

    await pass_time()

    assert hass.states.get(CLIMATE).attributes["current_temperature"] == 25.1


@pytest.mark.parametrize("trouble", TROUBLE)
async def test_outage_and_recovery(hass, cloud, setup, pass_time, trouble) -> None:
    """Entities go unavailable during an outage and come back by themselves."""
    cloud.trouble = trouble
    await pass_time()
    assert hass.states.get(CLIMATE).state == "cool", "one missed poll is no outage"

    await pass_time(3)
    assert hass.states.get(CLIMATE).state == "unavailable"
    assert hass.states.get("sensor.living_room_outdoor_temperature").state == (
        "unavailable"
    )
    assert hass.states.get(CONNECTIVITY).state == "off"

    cloud.trouble = None
    await pass_time(2)
    assert hass.states.get(CLIMATE).state == "cool"
    assert hass.states.get(CONNECTIVITY).state == "on"


async def test_watchdog_restarts_a_crashed_poller(
    hass, cloud, setup, pass_time
) -> None:
    """Updates go on after an error nobody expected."""
    cloud.trouble = RuntimeError("unexpected")
    await pass_time()
    cloud.trouble = None
    cloud.state[TEMPERATURE] = 251

    await pass_time(3)

    assert hass.states.get(CLIMATE).attributes["current_temperature"] == 25.1


async def test_reload_after_a_crashed_poller(hass, cloud, setup, pass_time) -> None:
    """A poller that died does not get in the way of a reload."""
    cloud.trouble = RuntimeError("unexpected")
    await pass_time()
    cloud.trouble = None

    assert await hass.config_entries.async_reload(setup.entry_id)
    await hass.async_block_till_done()

    assert setup.state is ConfigEntryState.LOADED


async def test_password_changed_later(hass, cloud, setup, pass_time) -> None:
    """A password rejected while running brings up one prompt, not many."""
    cloud.password = "changed"

    await pass_time(4)

    assert len(reauth_flows(hass)) == 1
    assert hass.states.get(CLIMATE).state == "unavailable"
