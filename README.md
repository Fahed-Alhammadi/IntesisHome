<div align="center">

# IntesisHome for Home Assistant

**Control IntesisHome air conditioners from Home Assistant.**

[![Marketplace](https://img.shields.io/badge/Marketplace-Custom-orange.svg?style=for-the-badge)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Fahed-Alhammadi&repository=IntesisHome&category=integration)
[![Version](https://img.shields.io/badge/version-2.0.7-blue.svg?style=for-the-badge)](CHANGELOG.md)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.12%2B-41BDF5.svg?style=for-the-badge&logo=homeassistant&logoColor=white)](https://www.home-assistant.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)

[Install](#installation) · [Features](#features) · [What's new](CHANGELOG.md) · [Security](SECURITY.md) · [Support](#support)

</div>

---

A Home Assistant custom integration for air conditioners connected through the **IntesisHome** cloud service.

Set it up from the UI, control each AC unit as a climate entity, and get sensors, binary sensors and a filter-reset button for whatever your unit reports. Built on [`pyintesishome`](https://github.com/jnimmo/pyIntesisHome).

## Why IntesisHome for Home Assistant

- **Commands that arrive.** Commands go through the IntesisHome web portal, which kept working when the cloud's command socket stopped acknowledging them in September 2026.
- **Recovers by itself.** Cloud timeouts and outages are retried in the background, and entities show unavailable while the cloud is down.
- **Up to date within a minute.** Changes made with the remote or the vendor app show in Home Assistant within about a minute.
- **Only what your unit can do.** Modes, fan speeds, swing positions and presets come from the unit itself.
- **No YAML.** Setup and password changes happen in the UI.

---

## Contents

- [Features](#features)
- [Entities](#entities)
- [Requirements](#requirements)
- [Installation](#installation)
- [Setup](#setup)
- [How it works](#how-it-works)
- [Updating](#updating)
- [Known limitations](#known-limitations)
- [Troubleshooting](#troubleshooting)
- [Removal](#removal)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Security](#security)
- [Support](#support)
- [Contributing](#contributing)
- [Credits](#credits)
- [License](#license)

---

## Features

- **UI setup**: sign in with your IntesisHome account. No YAML needed.
- **Full climate control**: HVAC mode, target temperature, fan speed, vertical and horizontal swing (vane positions) and presets.
- **Only what your unit supports**: HVAC modes, fan speeds, swing positions and presets are read from the device and kept up to date, so HA never offers options your AC can't do.
- **Icons that follow the mode**: the climate entity's icon changes with the active HVAC mode.
- **Diagnostics**: outdoor temperature, Wi-Fi signal, error code, filter status and a connectivity sensor.
- **One device per AC unit**: all entities for a unit are grouped under one device in the device registry, so you can assign it to an area.
- **Recovers on its own**: connection errors are retried in the background. If your password is rejected, Home Assistant asks you to re-enter it, and you don't need to remove the integration.
- **Reliable commands**: every command is checked against the cloud's reply. If the cloud rejects it, you get an error in HA rather than a silent failure.

---

## Entities

Each AC unit creates the entities below. Entities other than the climate entity are only created if the unit reports that value.

### Climate

| Feature | Values |
|---|---|
| HVAC modes | Off, Heat, Cool, Dry, Fan only, Auto *(device-dependent)* |
| Fan modes | Quiet, Low, Medium, High, Auto *(device-dependent)* |
| Swing | Vertical and horizontal vane positions *(where supported)* |
| Presets | Eco, Comfort, Boost (Powerful) *(where supported)* |
| Extra attributes | `rssi` (Wi-Fi signal), `run_hours` |

Mode-based icons:

| Mode | Icon |
|---|---|
| Cool | `mdi:snowflake` |
| Heat | `mdi:white-balance-sunny` |
| Dry | `mdi:water-off` |
| Fan only | `mdi:fan` |
| Auto | `mdi:cached` |
| Off | default thermostat icon |

### Sensors

| Entity | Unit | Category | Enabled by default |
|---|---|---|---|
| Outdoor temperature | °C | None | ✅ |
| Wi-Fi signal strength | dBm | Diagnostic | ✅ |
| Filter due | h | Diagnostic | ✅ |
| Error code | None | Diagnostic | ❌ |

### Binary sensors

| Entity | Meaning | Category |
|---|---|---|
| Problem | The unit is reporting an alarm | Diagnostic |
| Filter | The filter needs cleaning | Diagnostic |
| Connectivity | The cloud has fresh data for the unit | Diagnostic |

### Buttons

| Entity | Action | Category |
|---|---|---|
| Reset filter | Clears the filter-clean reminder on the unit | Configuration |

---

## Requirements

- Home Assistant **2024.12** or newer
- An active [IntesisHome](https://www.intesishome.com) account with at least one AC unit linked to it
- [`pyintesishome`](https://pypi.org/project/pyintesishome/) **2.5.0** (Home Assistant installs it automatically)

---

<!-- ha-marketplace:exclude-start -->
## Installation

> **Note:** this integration uses the `intesishome` domain, the same as the IntesisHome integration built into Home Assistant, so it replaces the built-in one. Home Assistant asks you to confirm this when you install it.

### Home Assistant Marketplace (recommended)

On Home Assistant 2026.11 or newer, the Marketplace is built in (it replaces HACS).

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Fahed-Alhammadi&repository=IntesisHome&category=integration)

1. Click the badge above, or open **Settings → Marketplace** and add `https://github.com/Fahed-Alhammadi/IntesisHome` as a custom repository with the type **Integration**.
2. Click **Install** and confirm that it replaces the built-in integration.
3. Restart Home Assistant if it asks you to.

### HACS (Home Assistant 2026.10 or older)

1. Open **HACS** in Home Assistant.
2. Open the three-dot menu → **Custom repositories**.
3. Add `https://github.com/Fahed-Alhammadi/IntesisHome` with the type **Integration**.
4. Search for **IntesisHome** and click **Download**.
5. Restart Home Assistant.

### Manual

1. Download the latest release from the [Releases](https://github.com/Fahed-Alhammadi/IntesisHome/releases) page.
2. Copy the `custom_components/intesishome/` folder into your Home Assistant `config/custom_components/` folder.
3. Restart Home Assistant.

---
<!-- ha-marketplace:exclude-end -->

## Setup

1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **IntesisHome**.
3. Enter your IntesisHome **username** and **password**.

Each AC unit linked to the account appears as its own device.

If your password changes, Home Assistant shows a re-authentication prompt once the cloud rejects the old one (checked every minute).

---

## How it works

- **Updates**: the integration fetches device state from the cloud about every **minute**. Entities update as soon as new data arrives, and Home Assistant never polls them itself.
- **Commands**: changes made in Home Assistant show up right away. Changes made with the remote control or the vendor app show up on the next update, within about a minute.
- **Commands go through the web portal**: commands are sent through the IntesisHome web portal. This avoids the command socket, which stopped acknowledging commands in September 2026. If the portal fails a command, it is retried once after 2 seconds.
- **Health check**: every minute the integration marks entities unavailable if the cloud has had no fresh data for about 3 minutes (and available again when it does), restarts background updates if they ever stop, and starts the re-authentication flow if the cloud has rejected your credentials.

---

## Updating

- **Marketplace or HACS**: Home Assistant shows an update when a new release is out. Install it and restart Home Assistant.
- **Manual**: replace `config/custom_components/intesishome/` with the folder from the new release and restart.

Read [CHANGELOG.md](CHANGELOG.md) first: a release that needs you to do something has a **Before you update** note. Your setup and entities are kept.

---

## Known limitations

- **Cloud only**: no local control. If the vendor's cloud is down, the units can't be controlled from Home Assistant.
- **Up to ~1 minute delay** before changes made outside Home Assistant appear.
- **Minimum setpoint**: the lowest target temperature offered is **18 °C**, or the unit's own minimum if that is lower.
- **Capabilities reported late**: if a unit starts reporting a sensor value after setup, reload the integration to create that entity.

---

## Troubleshooting

| Symptom | What to try |
|---|---|
| `invalid_auth` during setup | Check the username and password. |
| `no_devices` during setup | Link the unit to your account in the vendor app first. |
| Entities are unavailable | The cloud may be unreachable. The integration keeps retrying; check the **Connectivity** binary sensor and the logs. |
| A command fails with an error | The cloud didn't accept the command. Try again; if it keeps failing, enable debug logging (below) and open an issue. |
| `Poll of IntesisHome failed: Connection timeout` in the logs | The cloud didn't answer one update in time. The next update is tried about a minute later, so a few of these a day can be ignored. |
| State changed with the remote isn't shown yet | Wait up to ~1 minute for the next cloud update. |

### Debug logging

Add this to `configuration.yaml` and restart Home Assistant:

```yaml
logger:
  default: warning
  logs:
    custom_components.intesishome: debug
    pyintesishome: debug
```

Reproduce the issue, then download the logs from **Settings → System → Logs**. Remove usernames, passwords and device IDs before sharing logs in an issue.

---

## Removal

1. Go to **Settings → Devices & Services → IntesisHome**, open the menu and choose **Delete**.
2. If you installed it from the Marketplace (or HACS), remove it there as well. If you installed it manually, delete `config/custom_components/intesishome/`.
3. Restart Home Assistant.

---

## Tech stack

- Python 3.12+, running inside Home Assistant 2024.12 or newer
- [`pyintesishome`](https://pypi.org/project/pyintesishome/) 2.5.0 for the IntesisHome cloud API
- Home Assistant's config flow, entity and device registry APIs

---

## Project structure

```
custom_components/intesishome/
├── __init__.py            # Setup/teardown, command handling, health check
├── entity.py              # Shared base class for sensors, binary sensors and buttons
├── climate.py             # Climate entity (modes, fan, swing, presets, icons)
├── sensor.py              # Temperature, Wi-Fi, error code and filter sensors
├── binary_sensor.py       # Problem, filter and connectivity binary sensors
├── button.py              # Reset filter button
├── config_flow.py         # UI setup and re-authentication
├── manifest.json          # Integration metadata (version, requirements)
└── translations/
    └── en.json            # English translations
```

---

## Security

Please report security problems privately, not in a public issue. [SECURITY.md](SECURITY.md) explains how, and what is in scope.

---

## Support

- **Questions and bugs**: open an [issue](https://github.com/Fahed-Alhammadi/IntesisHome/issues) with your Home Assistant version, the integration version and debug logs (see [Debug logging](#debug-logging)).
- **What changed**: see [CHANGELOG.md](CHANGELOG.md).

This is a personal project maintained in spare time, so answers are best effort.

---

## Contributing

Pull requests are welcome:

1. Fork the repository and create a branch.
2. Put UI strings in `translations/en.json`, written out in full.
3. Check syntax with `python3 -m py_compile custom_components/intesishome/*.py` (Python 3.12+).
4. Test the change in a real Home Assistant instance. The project has no automated test suite yet.
5. When releasing, bump the version in `manifest.json` and in the README badge together, and add an entry to [CHANGELOG.md](CHANGELOG.md).

---

## Credits

- Based on the work of [@jnimmo](https://github.com/jnimmo) in [hass-intesishome](https://github.com/jnimmo/hass-intesishome) and [pyIntesisHome](https://github.com/jnimmo/pyIntesisHome).
- Maintained by [@Fahed-Alhammadi](https://github.com/Fahed-Alhammadi).

This project is not affiliated with or endorsed by Intesis or HMS Networks.

---

## License

Released under the MIT License. See [LICENSE](LICENSE) for details.

This repository bundles no third-party code. Home Assistant installs [`pyintesishome`](https://github.com/jnimmo/pyIntesisHome) separately, under its own license.

© 2026 Fahed Alhammadi. All rights reserved.
