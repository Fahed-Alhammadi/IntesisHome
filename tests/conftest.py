"""Shared fixtures: a fake cloud, and the integration set up on top of it."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from types import SimpleNamespace
from unittest.mock import patch

import aiohttp
import pytest

try:
    from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
except ImportError:  # Home Assistant 2026.10 and older use this package instead.
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_fire_time_changed,
    )

from homeassistant.config_entries import ConfigEntryState

from .fake_cloud import PASSWORD, USERNAME, FakeCloud


class _DeprecationWatcher(logging.Handler):
    """Keep what Home Assistant logs about outdated code in this integration.

    These warnings announce that something stops working in a later version. Some
    are logged while the code is imported, so this starts before the import below.
    """

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.found: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if "intesishome" in message and (
            "deprecated" in message or "will stop working" in message
        ):
            self.found.append(message)


_deprecations = _DeprecationWatcher()
logging.getLogger().addHandler(_deprecations)

# Imported here, before the test package puts its own custom_components first.
from custom_components.intesishome import (  # noqa: E402, F401
    binary_sensor as _binary_sensor,
    button as _button,
    climate as _climate,
    config_flow as _config_flow,
    sensor as _sensor,
)


@pytest.fixture(autouse=True)
def _use_this_integration(enable_custom_integrations):
    """Load custom_components/, which replaces the built-in integration."""


@pytest.fixture(autouse=True)
def _no_deprecated_code():
    """Fail when Home Assistant warned about this integration."""
    yield
    found = _deprecations.found.copy()
    _deprecations.found.clear()
    assert not found, "\n".join(found)


@pytest.fixture
def cloud():
    """Put the fake cloud in place of the real one."""
    fake = FakeCloud()
    # Replaced only inside pyintesishome, not in aiohttp for everybody.
    library_aiohttp = SimpleNamespace(
        **{**vars(aiohttp), "ClientSession": fake.open_portal_session}
    )
    integration = "custom_components.intesishome"
    with (
        patch(f"{integration}.async_get_clientsession", return_value=fake.api),
        patch(
            f"{integration}.config_flow.async_get_clientsession",
            return_value=fake.api,
        ),
        patch(f"{integration}.PORTAL_RETRY_DELAY", 0),
        patch("pyintesishome.intesishome.aiohttp", library_aiohttp),
        # The integration must never open the cloud's command socket.
        patch(
            "pyintesishome.intesishome.asyncio.open_connection",
            side_effect=AssertionError("the command socket was used"),
        ),
    ):
        yield fake


@pytest.fixture
async def entry(hass):
    """Return a config entry that is not set up yet, and unload it afterwards."""
    config_entry = MockConfigEntry(
        domain="intesishome",
        unique_id=f"intesishome_{USERNAME}",
        data={"username": USERNAME, "password": PASSWORD},
    )
    config_entry.add_to_hass(hass)
    yield config_entry
    if config_entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(config_entry.entry_id)
        await hass.async_block_till_done()


@pytest.fixture
async def setup(hass, cloud, entry):
    """Set the integration up."""
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
def pass_time(hass, freezer):
    """Return a function that lets time pass, a minute at a time."""

    async def _pass_time(minutes: int = 1) -> None:
        for _ in range(minutes):
            # A little over a minute, so that a poll and the watchdog both run.
            freezer.tick(timedelta(seconds=61))
            async_fire_time_changed(hass)
            # The library's poller is not a Home Assistant task, so
            # async_block_till_done() does not wait for it.
            for _ in range(20):
                await asyncio.sleep(0)
            await hass.async_block_till_done()

    return _pass_time
