# Contributing to IntesisHome for Home Assistant

Thank you for wanting to help. You do not have to write code for that: a clear bug report, or a word that confused you, is just as
useful.

| You want to | Do this |
| --- | --- |
| report a bug | [Open a bug report](https://github.com/Fahed-Alhammadi/IntesisHome/issues/new?template=bug_report.yml) |
| suggest something | [Open a suggestion](https://github.com/Fahed-Alhammadi/IntesisHome/issues/new?template=feature_request.yml) |
| report a security problem | [Report it privately](https://github.com/Fahed-Alhammadi/IntesisHome/security/advisories/new), never in an issue |
| fix a text or a guide | Send a pull request right away |
| change how the integration works | Open an issue first, so that we agree on the way before you spend an evening on it |

This is a personal project for one setup: a regular air conditioner on the IntesisHome cloud service. Support for other
services (airconwithme, anywAiR), Aquarea heat pumps or hot water tanks is out of scope.

## Set up

You need:

- Python 3.12 or newer (Home Assistant 2024.12 and later need it, and the code uses its syntax)
- A Home Assistant instance to try the change in, 2024.12 or newer
- An IntesisHome account with an AC unit, for a real test

Then:

1. Fork the repository and clone your fork.
2. Copy `custom_components/intesishome/` into `config/custom_components/` of your test Home Assistant.
3. Restart Home Assistant and add the integration under **Settings → Devices & Services**.
4. Turn on debug logging (see [Troubleshooting](docs/guides/troubleshooting.md#debug-logging)) to see what the cloud answers.

## Check your change

The tests run the integration and the real `pyintesishome` inside Home Assistant, on top of a fake cloud
(`tests/fake_cloud.py`). They need no account and never contact the real cloud. With [uv](https://docs.astral.sh/uv/), on Linux
or macOS:

```bash
uv venv --python 3.14
```

```bash
uv pip install "pytest-homeassistant[bluetooth]" pyintesishome==2.5.0
```

```bash
uv run --no-project python -m pytest
```

[pytest-homeassistant](https://pypi.org/project/pytest-homeassistant/) brings the Home Assistant release with the same version
number.

[Ruff](https://docs.astral.sh/ruff/) looks for mistakes such as unused imports, and keeps the imports in Home Assistant's order.
Its settings are in `ruff.toml`; `--fix` repairs most of what it finds:

```bash
uvx ruff@0.17.8 check
```

GitHub runs Ruff and the same tests for every pull request and every push to `main` that changes more than texts, and once a week, on
Home Assistant 2024.12 and on the newest release (`.github/workflows/tests.yml`). A fix or a new feature comes with a test for it.

Every pull request gets the check `CI passed`, and can be merged only when it is green: the tests passed, or
only texts changed and no test was needed.

The fake cloud only knows what the real one was seen doing. So also try the change in Home Assistant: set it up, send a few
commands, and look at the log.

## What a good pull request looks like

- **One thing at a time.** Two small pull requests are easier than one big one.
- **Say how you tried it**: which Home Assistant version, which commands, what you saw.
- **UI strings only in `translations/en.json`**, written out in full. Custom integrations do not use `strings.json`, and
  `[%key:...%]` references do not work there.
- **A line in [CHANGELOG.md](CHANGELOG.md)** under "Unreleased" when users notice the change.
- **No secrets**, real account names, device IDs or IP addresses in code, logs or pictures.

## How the integration is made

- **Home Assistant never polls the entities.** `pyintesishome` polls the cloud every 60 seconds and calls back when new data
  arrives. Entities have `should_poll = False` and write their state from that callback.
- **One controller per account**, shared by all entities through `entry.runtime_data`. Only unloading the entry stops it.
- **Every command goes through `async_send_command()`** in `__init__.py`. It holds a lock, so commands reach the cloud in the
  order they were given, and it checks the cloud's answer. A command that is not accepted raises an error in Home Assistant.
- **Commands go through the IntesisHome web portal**, never the command socket, which stopped acknowledging commands in
  September 2026. A failed command is tried once more after 2 seconds.
- **Availability follows `controller.is_available`**, never `is_connected`. A watchdog in `__init__.py` checks every minute,
  marks entities unavailable when data is too old, restarts the poller if it stopped, and starts re-authentication when the
  password is rejected.
- **`pyintesishome` is pinned exactly** (`==2.5.0` in `manifest.json`). The integration overrides private methods of the
  library, so a new version is reviewed before the pin moves. Every Monday GitHub looks which version Home Assistant
  itself uses, and opens an issue when it is not ours.

## Where things are

```
custom_components/intesishome/
├── __init__.py            # Setup and teardown, commands, watchdog and re-authentication
├── entity.py              # Base class for sensors, binary sensors and buttons
├── climate.py             # Climate entity: modes, fan, swing, presets, icons
├── sensor.py              # Outdoor temperature, Wi-Fi, error code and filter sensors
├── binary_sensor.py       # Problem, filter and connectivity binary sensors
├── button.py              # Reset filter button
├── config_flow.py         # UI setup and re-authentication
├── manifest.json          # Version, requirements, Marketplace metadata
└── translations/
    └── en.json            # All UI strings
hacs.json                  # Marketplace and HACS metadata
ruff.toml                  # Settings of the code check
tests/
├── fake_cloud.py          # The IntesisHome cloud and its web portal, faked
├── conftest.py            # Sets the integration up on the fake cloud, and lets time pass
└── test_*.py              # Setup and outages, climate, other entities, UI setup
```

## Releasing

Bump the version in `manifest.json`, move "Unreleased" in [CHANGELOG.md](CHANGELOG.md) into
the new version, and update the supported version in [SECURITY.md](SECURITY.md). Then tag the commit and publish a GitHub
release: the Marketplace and HACS pick it up from there.

## License

What you contribute is released under the [MIT License](LICENSE), like the rest of the integration.
