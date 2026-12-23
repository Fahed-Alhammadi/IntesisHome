"""A stand-in for the IntesisHome cloud, at the level of its web requests.

The integration and the real pyintesishome run unchanged on top of it. Only the
two web sessions are replaced: the one that asks for the state, and the one that
sends commands through the web portal.
"""
from __future__ import annotations

import asyncio
from urllib.parse import parse_qs, urlsplit

import aiohttp

USERNAME = "user@example.com"
PASSWORD = "test-password"
DEVICE_ID = "123456"

# Datapoint numbers (UIDs) of the cloud, see INTESIS_MAP in pyintesishome.
POWER = 1
MODE = 2
FAN = 4
VANE_VERTICAL = 5
VANE_HORIZONTAL = 6
SETPOINT = 9
TEMPERATURE = 10
RUN_HOURS = 13
ALARM = 14
ERROR_CODE = 15
SETPOINT_MIN = 35
SETPOINT_MAX = 36
OUTDOOR_TEMPERATURE = 37
PRESET = 42
MODES = 61
VANES_HORIZONTAL = 63
VANES_VERTICAL = 64
FAN_SPEEDS = 67
FILTER_CLEAN = 183
FILTER_DUE = 184
RSSI = 60002

NO_VALUE = 32768

MODE_HEAT = 1
MODE_FAN = 3
MODE_COOL = 4


def default_state() -> dict[int, int]:
    """Return a unit that is cooling to 24 °C and reports every value."""
    return {
        POWER: 1,
        MODE: MODE_COOL,
        FAN: 2,  # medium
        VANE_VERTICAL: 10,  # swing
        VANE_HORIZONTAL: 1,
        SETPOINT: 240,
        TEMPERATURE: 265,
        RUN_HOURS: 1200,
        ALARM: 0,
        ERROR_CODE: 0,
        SETPOINT_MIN: 200,
        SETPOINT_MAX: 300,
        OUTDOOR_TEMPERATURE: 385,
        PRESET: 0,  # comfort
        MODES: 31,  # auto, heat, dry, fan, cool
        VANES_HORIZONTAL: 1 + 2 + 4,
        VANES_VERTICAL: 1 + 2 + 1024,
        FAN_SPEEDS: 15,  # auto, low, medium, high
        FILTER_CLEAN: 0,
        FILTER_DUE: 300,
        RSSI: -58,
    }


class _Response:
    """The parts of an aiohttp response that pyintesishome uses."""

    def __init__(self, text: str = "", json=None) -> None:
        self.cookies: dict = {}
        self._text = text
        self._json = json

    async def text(self) -> str:
        return self._text

    async def json(self, content_type=None):
        if self._json is None:
            raise ValueError("not JSON")  # an HTML page instead of an answer
        return self._json


class _Request:
    """What aiohttp's get() and post() return: used with "async with"."""

    def __init__(self, answer, delay: asyncio.Event | None = None) -> None:
        self._answer = answer
        self._delay = delay

    async def __aenter__(self) -> _Response:
        answer = self._answer()
        if self._delay is not None:
            await self._delay.wait()
        return answer

    async def __aexit__(self, *_exc) -> None:
        return None


class FakeCloud:
    """The cloud's state, its switches for trouble, and what it was sent."""

    def __init__(self) -> None:
        self.state = default_state()
        self.password = PASSWORD
        self.has_devices = True
        # What goes wrong with a state request: an exception to raise, or
        # "html" for an error page instead of JSON.
        self.trouble: Exception | str | None = None
        # Set to an event to hold back answers about the state until it is set.
        # The answer itself is made when the request comes in.
        self.delay: asyncio.Event | None = None
        # Set to an event to hold back the portal's answers to commands.
        self.command_delay: asyncio.Event | None = None
        # UIDs of commands the portal always refuses.
        self.refuse_uids: set[int] = set()
        # The number of commands the portal refuses before it works again.
        self.refuse_commands = 0
        self.polls = 0
        self.command_attempts = 0
        # Accepted commands, as (UID, value), in the order they arrived.
        self.commands: list[tuple[int, int]] = []
        self.api = _ApiSession(self)
        self.portal_sessions: list[_PortalSession] = []

    def open_portal_session(self, **_kwargs) -> _PortalSession:
        """Take the place of aiohttp.ClientSession in pyintesishome."""
        session = _PortalSession(self)
        self.portal_sessions.append(session)
        return session

    def answer_state(self, form: dict) -> _Response:
        """Answer one request for the state of all units."""
        self.polls += 1
        if self.trouble == "html":
            return _Response(text="<html>Bad gateway</html>")
        if self.trouble is not None:
            raise self.trouble
        if form["password"] != self.password:
            return _Response(
                json={"errorCode": 3, "errorMessage": "WRONG_USERNAME_PASSWORD"}
            )
        if not self.has_devices:
            return _Response(json={"config": {"inst": []}, "status": {"status": []}})
        device = {"id": DEVICE_ID, "name": "Living room", "widgets": [], "modelId": 1}
        return _Response(
            json={
                "config": {
                    "serverIP": "192.0.2.1",
                    "serverPort": 5210,
                    "token": 1,
                    "inst": [{"devices": [device]}],
                },
                "status": {
                    "status": [
                        {"deviceId": int(DEVICE_ID), "uid": uid, "value": value}
                        for uid, value in self.state.items()
                    ]
                },
            }
        )

    def answer_command(self, url: str) -> _Response:
        """Answer one command, and apply it the way the cloud does."""
        self.command_attempts += 1
        if self.refuse_commands:
            self.refuse_commands -= 1
            raise aiohttp.ServerDisconnectedError
        query = parse_qs(urlsplit(url).query)
        assert query["id"] == [DEVICE_ID]
        uid, value = int(query["uid"][0]), int(query["value"][0])
        if uid in self.refuse_uids:
            raise aiohttp.ServerDisconnectedError
        self.commands.append((uid, value))
        self.state[uid] = value
        return _Response(text="OK")


class _ApiSession:
    """Home Assistant's shared web session, used for the state."""

    def __init__(self, cloud: FakeCloud) -> None:
        self._cloud = cloud

    def post(self, url, data, **_kwargs) -> _Request:
        assert urlsplit(url).hostname == "user.intesishome.com"
        return _Request(lambda: self._cloud.answer_state(data), self._cloud.delay)


class _PortalSession:
    """pyintesishome's own web session for the portal."""

    def __init__(self, cloud: FakeCloud) -> None:
        self._cloud = cloud
        self.closed = False

    async def close(self) -> None:
        self.closed = True

    def get(self, url, **_kwargs) -> _Request:
        assert urlsplit(url).hostname == "accloud.intesis.com"
        pages = {
            "/login": '<input name="signin[_csrf_token]" value="token">',
            "/panel/headers": '<a href="/panel?userId=42">',
        }
        return _Request(lambda: _Response(text=pages[urlsplit(url).path]))

    def post(self, url, **_kwargs) -> _Request:
        assert urlsplit(url).hostname == "accloud.intesis.com"
        if urlsplit(url).path == "/login":
            return _Request(_Response)
        assert urlsplit(url).path == "/device/setVal"
        return _Request(
            lambda: self._cloud.answer_command(url), self._cloud.command_delay
        )
