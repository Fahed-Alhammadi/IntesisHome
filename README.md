<h1 align="center">
  <a href="https://github.com/Fahed-Alhammadi/IntesisHome"><img src="docs/assets/header.png" alt="IntesisHome for Home Assistant: cool, watch, recover. An AC unit and Home Assistant connected through the IntesisHome cloud." width="100%"></a>
</h1>

<p align="center">
  <b>Your IntesisHome air conditioner, in Home Assistant.</b><br>
  A custom integration for AC units on the IntesisHome cloud service, set up in the UI.
</p>

<p align="center">
  <a href="https://github.com/Fahed-Alhammadi/IntesisHome/releases/latest"><img src="https://img.shields.io/github/v/release/Fahed-Alhammadi/IntesisHome?label=release&color=41bdf5" alt="Latest release"></a>
  <a href="https://github.com/Fahed-Alhammadi/IntesisHome/actions/workflows/tests.yml"><img src="https://github.com/Fahed-Alhammadi/IntesisHome/actions/workflows/tests.yml/badge.svg?branch=main" alt="Result of the tests on the main branch"></a>
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=Fahed-Alhammadi&repository=IntesisHome&category=integration"><img src="https://img.shields.io/badge/Marketplace-custom-41bdf5" alt="Install from the Home Assistant Marketplace"></a>
  <a href="https://www.home-assistant.io"><img src="https://img.shields.io/badge/Home%20Assistant-2024.12%2B-41bdf5?logo=homeassistant&logoColor=white" alt="Home Assistant 2024.12 or newer"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0e2236" alt="MIT License"></a>
</p>

<p align="center">
  <a href="#quick-start"><b>Quick start</b></a> ·
  <a href="docs/README.md">Documentation</a> ·
  <a href="CHANGELOG.md">What's new</a> ·
  <a href="SUPPORT.md">Get help</a>
</p>

---

Your air conditioner has an IntesisHome Wi-Fi adapter, and you want it in Home Assistant next to everything else: in
automations, on your dashboard, by voice. This integration signs in to the IntesisHome cloud with your account, gives each AC
unit a climate entity and the sensors it reports, and keeps working through cloud hiccups without you having to step in.

## Contents

- [Why this integration](#why-this-integration)
- [Quick start](#quick-start)
- [Features](#features)
- [Example automation](#example-automation)
- [How it works](#how-it-works)
- [Updating](#updating)
- [Documentation](#documentation)
- [Development](#development)
- [Security](#security), [support](#support), [contributing](#contributing) and [license](#license)

## Why this integration

- **Commands that arrive.** Commands go through the IntesisHome web portal, which kept working when the cloud's command socket
  stopped acknowledging commands in September 2026.
- **Recovers by itself.** Timeouts and outages are retried in the background, entities show unavailable while the cloud is
  down, and a rejected password brings up a prompt instead of a broken setup.
- **Up to date within a minute.** Changes made with the remote or the IntesisHome app show in Home Assistant within about a
  minute. Changes made in Home Assistant show at once.
- **Only what your unit can do.** Modes, fan speeds and swing positions come from the unit itself.
- **No YAML.** Setup and password changes happen in the UI.

## Quick start

You need Home Assistant 2024.12 or newer and an IntesisHome account with your AC unit linked to it.

It works with air conditioners on the IntesisHome cloud only: not with airconwithme, anywAiR or Aquarea heat pumps, and not
without the cloud.

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Fahed-Alhammadi&repository=IntesisHome&category=integration)

1. Click the badge, or open **Settings → Marketplace** (HACS on Home Assistant 2026.10 and older) and add
   `https://github.com/Fahed-Alhammadi/IntesisHome` as a custom repository of the type **Integration**.
2. Click **Install**, confirm that it replaces the built-in IntesisHome integration, and restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

Then go to **Settings → Devices & Services → Add Integration**, search for **IntesisHome** and sign in with your IntesisHome
username and password.

Each AC unit appears as its own device. Turn it to Cool from the climate card to see it work.

> [!IMPORTANT]
> This integration uses the `intesishome` domain, so it replaces the IntesisHome integration built into Home Assistant. Remove
> it again to go back to the built-in one.

The [installation guide](docs/guides/install.md) also covers HACS, a manual install and removing the integration.

## Features

### Control the AC

- HVAC mode (off, heat, cool, dry, fan only, auto) and target temperature
- Fan speed, and vertical and horizontal swing by vane position
- Presets: Eco, Comfort and Boost, where the unit has them
- An icon that follows the mode, and a clear error when the cloud does not accept a command

### Keep an eye on it

- Outdoor temperature and Wi-Fi signal strength
- Filter: a "needs cleaning" sensor, the hours left, and a button to reset the reminder
- Problem sensor for unit alarms, and the error code (off by default)
- Connectivity sensor that shows whether the cloud has fresh data

### Leave it running

- Polls the cloud every 60 seconds; Home Assistant never polls the entities
- Retries outages by itself and marks entities unavailable after about 3 minutes without data
- Asks for the new password when the cloud rejects the old one
- One device per AC unit, ready to put in an area

[**See the full list of features**](docs/features.md), with every entity, its category and the known limitations.

## Example automation

Cool the living room when it gets hot outside. In a new automation, choose **Edit in YAML** from the menu and paste this:

```yaml
alias: Cool the living room when it is hot outside
triggers:
  - trigger: numeric_state
    entity_id: sensor.living_room_outdoor_temperature
    above: 35
actions:
  - action: climate.set_temperature
    target:
      entity_id: climate.living_room
    data:
      hvac_mode: cool
      temperature: 24
```

Replace `living_room` with the name of your unit. The outdoor temperature sensor is there only if your unit reports it; any
other temperature sensor in Home Assistant works too.

## How it works

```mermaid
flowchart LR
    ac["AC unit with<br>Wi-Fi adapter"] <--> cloud["IntesisHome<br>cloud"]
    cloud <--> int["<b>This integration</b><br>state every 60 s,<br>commands via the portal"]
    int --> ha(["Climate, sensors<br>and a button"])
```

The integration never talks to the AC on your network. It asks the IntesisHome cloud for the state of every unit once a minute
with [`pyintesishome`](https://github.com/jnimmo/pyIntesisHome), and sends your commands through the IntesisHome web portal,
one at a time, trying a failed one once more after 2 seconds.

A watchdog checks every minute, without contacting the cloud, that data is still fresh, that background updates are still
running, and that the password was not rejected. The integration contacts only the IntesisHome cloud.
[How it works](docs/guides/how-it-works.md) has the details.

## Updating

The Marketplace (or HACS) shows an update when a new release is out: install it and restart Home Assistant. Read the
[changelog](CHANGELOG.md) first; a release that needs you to do something has a **Before you update** note. Your setup and
entities are kept.

## Documentation

| | |
| --- | --- |
| [Installing](docs/guides/install.md) | Requirements, Marketplace, HACS and manual install, setup, updating, removing |
| [All features](docs/features.md) | Every entity with its unit and category, mode icons, known limitations |
| [How it works](docs/guides/how-it-works.md) | Updates, commands, the watchdog, and which hosts it contacts |
| [Troubleshooting](docs/guides/troubleshooting.md) | Usual problems, debug logging, what to put in an issue |

## Development

Python 3.12 or newer, inside Home Assistant, on top of [`pyintesishome`](https://github.com/jnimmo/pyIntesisHome) 2.5.0. Run
the tests with `python -m pytest`: they use the real library and a fake cloud, so they need no account and no AC. GitHub runs
them for every code change and once a week, on Home Assistant 2024.12 and on the newest release, together with
[Ruff](https://docs.astral.sh/ruff/), which looks for mistakes in the code. Once a week it also checks whether Home Assistant
itself has moved to another `pyintesishome`, so that a new version of the library is reviewed in time.
[CONTRIBUTING.md](CONTRIBUTING.md) has the setup, the main decisions and a map of the code.

Thanks to [@jnimmo](https://github.com/jnimmo) for [hass-intesishome](https://github.com/jnimmo/hass-intesishome) and
[pyIntesisHome](https://github.com/jnimmo/pyIntesisHome), which this integration builds on. It is not affiliated with or
endorsed by Intesis or HMS Networks.

## Security

Found a weak spot? Please [report it privately](https://github.com/Fahed-Alhammadi/IntesisHome/security/advisories/new), not
in an issue. [SECURITY.md](SECURITY.md) says what happens then. GitHub's CodeQL scans the code for
weak spots with every change and once a week.

## Support

Questions and problems go to [GitHub Issues](https://github.com/Fahed-Alhammadi/IntesisHome/issues). [SUPPORT.md](SUPPORT.md)
has a few things to look at first, which often solve it. This is a personal project, so answers are best effort.

## Contributing

Bug reports, ideas and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), and please keep to the
[code of conduct](CODE_OF_CONDUCT.md).

## License

The integration is free and open source under the [MIT License](LICENSE), and comes without warranty of any kind. It bundles no
third-party code; Home Assistant installs [`pyintesishome`](https://github.com/jnimmo/pyIntesisHome) separately, under its own
license.

---

© 2026 Fahed Alhammadi. All rights reserved.
