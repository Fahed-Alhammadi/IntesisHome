"""The IntesisHome integration."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta
import logging

from pyintesishome import IHAuthenticationError, IHConnectionError, IntesisHome
from pyintesishome.const import COMMAND_MAP, DEVICE_INTESISHOME, PORTAL_URL

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval

DOMAIN = "intesishome"
PLATFORMS = [Platform.CLIMATE, Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]

# How often the watchdog runs (see _async_watchdog). It makes no network
# calls, so a short interval costs nothing and lets entities go unavailable
# soon after the controller's cached state goes stale.
HEALTH_CHECK_INTERVAL = timedelta(minutes=1)

# Seconds the cloud gets to answer one request for the state: at setup, in the
# login form and for each poll. pyintesishome sets no limit of its own, so
# aiohttp's 5 minutes would apply. That is longer than cached state stays
# valid (3 minutes), so one stalled poll made every entity unavailable.
POLL_TIMEOUT = 30

# Seconds between cloud state polls: how long a change made with the remote
# or the IntesisHome app can take to reach Home Assistant. pyintesishome
# defaults to 120 and refuses anything below 60 (no published rate limit;
# the official app polls at about this rate).
POLL_INTERVAL = 60

# Pause before resending a SET the web portal failed (see
# _IntesisHome._portal_set_value_with_retry).
PORTAL_RETRY_DELAY = 2

# Seconds for which an accepted command outranks what a poll reports. The
# state endpoint can still return the old value right after the portal's OK.
COMMAND_SETTLE_TIME = 5

# State UIDs that pyintesishome's named setters write (power, mode, fan,
# vanes, setpoint, preset). Raw writes outside this set (e.g. the filter
# reset button's UID 184) are left for the next poll to report.
_STATE_UIDS = frozenset(int(entry["uid"]) for entry in COMMAND_MAP.values())

_LOGGER = logging.getLogger(__name__)

type IntesisConfigEntry = ConfigEntry[IntesisHome]


async def async_send_command(
    controller: IntesisHome, send: Callable[[], Awaitable[bool]]
) -> bool:
    """Run one controller SET under command_lock (see async_setup_entry)."""
    async with controller.command_lock:
        return await send()


def _failure_reason(exc: BaseException) -> str:
    """Return the first text in a chain of exceptions.

    pyintesishome raises its connection errors without a text of their own;
    the reason is in the exception they were raised from.
    """
    while not str(exc) and exc.__cause__ is not None:
        exc = exc.__cause__
    return str(exc) or type(exc).__name__


class _IntesisHome(IntesisHome):
    """IntesisHome that sends commands via the web portal, skipping the socket.

    Since IntesisHome's September 2026 server change the command socket
    opens and authenticates fine, but SETs sent over it are never
    acknowledged — every command logged a "not acknowledged within 5.0s"
    warning and waited out the timeout before anything else could run. The
    web portal still applies them, so every SET goes straight there: no
    wasted 5s, no warning, and no socket connects (which Intesis is known to
    blacklist IPs for).

    Only the IntesisHome cloud service is supported (the one this
    integration is built for); airconwithme/anywAiR have no web portal.
    """

    def __init__(self, *args, **kwargs) -> None:
        """Initialise the controller."""
        super().__init__(*args, **kwargs)
        # Accepted commands a poll may not know about yet:
        # (device ID, UID) -> (value, loop time of the portal's OK).
        self._recent_commands: dict[tuple[str, int], tuple[int, float]] = {}

    async def _poll_status(self, sendcallback=False):
        """Poll the cloud, reporting any unexpected failure as IHConnectionError.

        pyintesishome only turns aiohttp's ClientError into IHConnectionError.
        Other failures get through: a plain TimeoutError when aiohttp's total
        request timeout expires, a ValueError when an outage serves an HTML
        error page instead of JSON, a KeyError or AttributeError on a reply
        with an unexpected shape. Its background poller only survives
        IHConnectionError and IHAuthenticationError, so any of these stopped
        polling for good and every entity went stale until Home Assistant
        restarted. At setup they also bypassed ConfigEntryNotReady, so Home
        Assistant marked the entry failed and never retried it.

        Every failure gets a text, because the library logs it as the reason.
        """
        settled = self._event_loop.time() - COMMAND_SETTLE_TIME
        self._recent_commands = {
            key: command
            for key, command in self._recent_commands.items()
            if command[1] > settled
        }
        try:
            async with asyncio.timeout(POLL_TIMEOUT):
                return await super()._poll_status(sendcallback)
        except IHAuthenticationError:
            raise
        except IHConnectionError as exc:
            raise IHConnectionError(_failure_reason(exc)) from exc
        except TimeoutError as exc:
            raise IHConnectionError(
                f"No answer within {POLL_TIMEOUT} seconds"
            ) from exc
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            # Not the repr: that of a UnicodeDecodeError holds the whole reply.
            raise IHConnectionError(
                f"Unexpected reply ({type(exc).__name__}: {exc})"
            ) from exc

    def _apply_config(self, config) -> None:
        """Register the units, keeping what is already known about them.

        pyintesishome starts every unit from scratch on each poll and fills in
        the reported values after that. When a unit was missing from a reply
        (its Wi-Fi dropped), nothing was left of it while its entities were
        still available: a mode command then went out as one for a heat pump,
        because the "mode" value that tells the two apart was gone.
        """
        known = dict(self._devices)
        super()._apply_config(config)
        for device_id, state in known.items():
            if self._devices[device_id] is not state:
                self._devices[device_id] = {**state, **self._devices[device_id]}

    def _apply_statuses(self, status_response) -> list:
        """Apply the reported values, then the commands they do not include yet.

        A poll that was on its way while a command was accepted brings the
        value from before it, and showed the command as undone until the next
        poll. Later polls overwrite the value as usual.
        """
        updated_devices = super()._apply_statuses(status_response)
        for (device_id, uid), (value, _) in self._recent_commands.items():
            self._update_device_state(device_id, uid, value)
        return updated_devices

    async def stop(self):
        """Stop the controller, even if its poll task has already crashed.

        pyintesishome's stop() awaits the poll task and only expects it to
        be cancelled. If the task had died with an exception, stop() raised
        that exception, so unloading or reloading the entry failed too and
        only a Home Assistant restart recovered it.
        """
        task = self._poll_task
        if task is not None and task.done():
            if not task.cancelled():
                task.exception()  # mark retrieved; the watchdog logs it
            self._poll_task = None
        await super().stop()

    async def _set_value(self, device_id, uid, value) -> bool:
        """Send a SET, then record the accepted value in the state cache.

        pyintesishome only updates its cached device state from polls and
        socket pushes. A SET sent through the web portal gets neither, so
        after a successful "power off" the cache kept saying "on" until the
        next poll (up to ~60s). Anything reading it in that window —
        the climate entity's next refresh, set_hvac_mode's "is it already
        on?" check, toggle — acted on the old value: e.g. turning the AC
        off and then picking Cool skipped the power-on command, leaving
        the AC off while Home Assistant showed it running. The next poll
        still overwrites this with whatever the cloud reports.
        """
        ok = await self._portal_set_value_with_retry(device_id, uid, value)
        if ok and int(uid) in _STATE_UIDS and str(device_id) in self._devices:
            self._update_device_state(device_id, int(uid), int(value))
            self._recent_commands[(str(device_id), int(uid))] = (
                int(value),
                self._event_loop.time(),
            )
        return ok

    async def _portal_set_value_with_retry(self, device_id, uid, value) -> bool:
        """Send one SET via the web portal, retrying once after a short pause.

        The portal has brief hiccups — a dropped connection ("Server
        disconnected") or a login page served without its form ("no CSRF
        token") — that clear within seconds. pyintesishome's own retry only
        covers an expired session, not these, so without this a single
        hiccup failed the command. A failed attempt drops the cached portal
        login, so the retry logs in fresh. SETs are absolute values, so
        resending one the portal may have already applied is harmless.

        Calling the portal directly (rather than via pyintesishome's
        _set_value) also avoids its "no command socket … needs outbound
        access to <ip>:5210" warning, which is misleading here: the socket
        is skipped on purpose, and opening that port would not help.

        A command that is still under way when the entry is unloaded gives
        up: another try would log in again and open a session that nothing
        closes any more.
        """
        try:
            for is_retry in (False, True):
                if is_retry:
                    await asyncio.sleep(PORTAL_RETRY_DELAY)
                if self._stopping:
                    return False
                if await self._portal_set_value(device_id, uid, value):
                    return True
        finally:
            # stop() may have run during the try itself, which then logged in
            # once more.
            if self._stopping and self._portal_session is not None:
                await self._portal_session.close()
                self._portal_session = None
        _LOGGER.warning(
            "IntesisHome web portal (%s) did not accept SET uid=%s value=%s "
            "after a retry; usually a temporary portal outage",
            PORTAL_URL[self._device_type],
            uid,
            value,
        )
        return False


async def async_setup_entry(hass: HomeAssistant, entry: IntesisConfigEntry) -> bool:
    """Set up IntesisHome from a config entry."""
    device_type = DEVICE_INTESISHOME
    controller = _IntesisHome(
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
        hass.loop,
        websession=async_get_clientsession(hass),
        device_type=device_type,
        poll_interval=POLL_INTERVAL,
    )
    # Serialises every command on this account (via async_send_command), so
    # commands reach the portal in the order they were issued, retry
    # included: two quick +/- taps can't overtake each other, and the cache
    # update after each accepted SET can't be overwritten by an older one.
    controller.command_lock = asyncio.Lock()

    # Not logged here: pyintesishome logs these failures, and Home Assistant
    # shows the text on the integration page.
    try:
        await controller.connect()
    except IHAuthenticationError as exc:
        raise ConfigEntryAuthFailed(
            f"{device_type} rejected the username or password"
        ) from exc
    except IHConnectionError as exc:
        raise ConfigEntryNotReady(
            f"Error connecting to {device_type}: {_failure_reason(exc)}"
        ) from exc

    if not controller.get_devices():
        await controller.stop()
        raise ConfigEntryNotReady("No units are linked to this account")
    if not controller.is_available:
        # The units are listed, but none reports a value (all offline). Going
        # on would leave out every sensor, as those are created only for
        # values a unit reports at setup.
        await controller.stop()
        raise ConfigEntryNotReady("No unit is reporting to the cloud yet")

    entry.runtime_data = controller

    last_available = controller.is_available
    reauth_started = False

    async def _async_watchdog(_now) -> None:
        """Keep entities in step with the controller's health.

        - Availability: pyintesishome only calls the update callbacks after a
          successful poll, never when one fails, and is_available goes False
          purely because time passes. Without a nudge, entities (including
          the Connectivity sensor) kept showing the last state as available
          for the whole outage. Write state whenever is_available changes.
        - Poller: if the background poll task has died (any exception other
          than the two it handles), start it again rather than leaving the
          entry frozen until Home Assistant restarts.
        - Credentials: the poller retires itself once the cloud rejects the
          credentials. A retry can't fix that, so start the reauth flow
          (once, not on every run).
        """
        nonlocal last_available, reauth_started

        if controller.authentication_failed:
            if not reauth_started:
                reauth_started = True
                _LOGGER.error(
                    "IntesisHome credentials are no longer valid; starting reauth"
                )
                entry.async_start_reauth(hass)
        else:
            task = controller._poll_task  # noqa: SLF001
            if task is not None and task.done():
                exc = None if task.cancelled() else task.exception()
                _LOGGER.warning(
                    "%s poller stopped unexpectedly (%r); restarting it",
                    device_type,
                    exc,
                )
                controller._start_poller()  # noqa: SLF001

        available = controller.is_available
        if available != last_available:
            last_available = available
            await controller._send_update_callback()  # noqa: SLF001

    entry.async_on_unload(
        async_track_time_interval(hass, _async_watchdog, HEALTH_CHECK_INTERVAL)
    )

    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await controller.stop()
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: IntesisConfigEntry) -> bool:
    """Unload a config entry and stop the controller."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.stop()
    return unload_ok
