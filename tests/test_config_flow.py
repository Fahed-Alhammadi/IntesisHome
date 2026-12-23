"""Setup in the UI, and entering a new password."""
from __future__ import annotations

from unittest.mock import patch

import aiohttp
import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from .fake_cloud import PASSWORD, USERNAME

LOGIN = {"username": USERNAME, "password": PASSWORD}


@pytest.fixture(autouse=True)
def _do_not_set_up():
    """These tests stop at the config entry; test_init.py sets it up."""
    with (
        patch("custom_components.intesishome.async_setup_entry", return_value=True),
        patch("custom_components.intesishome.async_unload_entry", return_value=True),
    ):
        yield


async def submit_login(hass):
    """Open the setup form and send the login."""
    form = await hass.config_entries.flow.async_init(
        "intesishome", context={"source": SOURCE_USER}
    )
    assert form["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(form["flow_id"], LOGIN)


async def test_setup(hass, cloud) -> None:
    """The right login creates the entry."""
    result = await submit_login(hass)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == LOGIN
    assert result["result"].unique_id == f"intesishome_{USERNAME}"


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"password": "changed"}, "invalid_auth"),
        ({"trouble": aiohttp.ServerDisconnectedError()}, "cannot_connect"),
        ({"trouble": TimeoutError()}, "cannot_connect"),
        ({"trouble": "html"}, "cannot_connect"),
        ({"has_devices": False}, "no_devices"),
        ({"trouble": RuntimeError()}, "unknown"),
    ],
)
async def test_error_then_success(hass, cloud, change, error) -> None:
    """The form names the problem, and works once it is gone."""
    before = {name: getattr(cloud, name) for name in change}
    for name, value in change.items():
        setattr(cloud, name, value)
    result = await submit_login(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    for name, value in before.items():
        setattr(cloud, name, value)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], LOGIN)

    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_same_account_twice(hass, cloud, entry) -> None:
    """An account can be added once."""
    result = await submit_login(hass)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_new_password(hass, cloud, entry) -> None:
    """The prompt refuses a wrong password and stores the right one."""
    cloud.password = "changed"
    form = await entry.start_reauth_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"password": "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"password": "changed"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data == {"username": USERNAME, "password": "changed"}
