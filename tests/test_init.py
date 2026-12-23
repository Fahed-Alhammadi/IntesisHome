"""Setup, outages, the watchdog and unloading."""
from __future__ import annotations

import asyncio
from unittest.mock import patch

import aiohttp
import pytest

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState

from .fake_cloud import POWER, SETPOINT, TEMPERATURE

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


@pytest.mark.parametrize("trouble", TROUBLE)
async def test_setup_failure_has_a_reason(hass, cloud, entry, trouble) -> None:
    """The integration page says why the setup is being retried."""
    cloud.trouble = trouble

    await hass.config_entries.async_setup(entry.entry_id)

    before, _, reason = entry.reason.partition(": ")
    assert before == "Error connecting to IntesisHome"
    assert reason


async def test_setup_waits_for_the_unit(hass, cloud, entry) -> None:
    """A unit that is offline at setup must not end up without its sensors."""
    state = cloud.state.copy()
    cloud.state.clear()
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY

    cloud.state.update(state)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.living_room_outdoor_temperature") is not None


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


async def test_stalled_poll_is_given_up(hass, cloud, setup, pass_time) -> None:
    """A request the cloud never answers does not block the next ones."""
    cloud.delay = asyncio.Event()
    await pass_time()
    cloud.delay = None
    cloud.state[TEMPERATURE] = 251

    await pass_time(3)

    state = hass.states.get(CLIMATE)
    assert state.attributes["current_temperature"] == 25.1


@pytest.mark.parametrize(
    ("trouble", "text"),
    [
        (aiohttp.ServerDisconnectedError(), "Server disconnected"),
        (TimeoutError(), "No answer within 30 seconds"),
        ("html", "Unexpected reply"),
    ],
)
async def test_failed_poll_logs_the_reason(
    hass, cloud, setup, pass_time, caplog, trouble, text
) -> None:
    """The log says what went wrong, as the troubleshooting guide promises."""
    cloud.trouble = trouble

    await pass_time()

    assert f"Poll of IntesisHome failed: {text}" in caplog.text


async def test_error_page_is_not_logged(
    hass, cloud, setup, pass_time, caplog
) -> None:
    """An unreadable reply does not end up in the log as a whole."""
    page = b"\xff<html>the whole page</html>"
    cloud.trouble = UnicodeDecodeError("utf-8", page, 0, 1, "invalid start byte")

    await pass_time()

    assert "Poll of IntesisHome failed: Unexpected reply" in caplog.text
    assert "the whole page" not in caplog.text


async def test_poll_does_not_undo_a_command(hass, cloud, setup, pass_time) -> None:
    """An answer from before the command arrives after it."""
    cloud.delay = asyncio.Event()
    await pass_time()

    await hass.services.async_call(
        "climate", "turn_off", {"entity_id": CLIMATE}, blocking=True
    )
    cloud.delay.set()
    for _ in range(20):
        await asyncio.sleep(0)
    await hass.async_block_till_done()
    assert hass.states.get(CLIMATE).state == "off"

    # Later polls count again: somebody uses the remote.
    cloud.delay = None
    cloud.state[POWER] = 1
    await pass_time(2)
    assert hass.states.get(CLIMATE).state == "cool"


async def test_unload_while_a_command_is_retried(hass, cloud, setup) -> None:
    """The command gives up, and no portal session stays open."""
    controller = setup.runtime_data
    retry = asyncio.Event()

    async def wait_for_retry(_delay) -> None:
        await retry.wait()

    cloud.refuse_uids = {SETPOINT}
    with patch("custom_components.intesishome.asyncio.sleep", wait_for_retry):
        command = hass.async_create_task(controller.set_temperature("123456", 22))
        while cloud.command_attempts < 1:
            await asyncio.wait([command], timeout=0.01)
        assert await hass.config_entries.async_unload(setup.entry_id)
        retry.set()
        assert await command is False

    assert cloud.command_attempts == 1
    assert all(session.closed for session in cloud.portal_sessions)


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
