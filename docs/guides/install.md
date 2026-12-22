# Installing

This guide covers what you need, the three ways to install, the setup in Home Assistant, updating and removing.

## What you need

- Home Assistant **2024.12** or newer
- An active [IntesisHome](https://www.intesishome.com) account with at least one AC unit linked to it
- [`pyintesishome`](https://pypi.org/project/pyintesishome/) **2.5.0**. Home Assistant installs it by itself.

> [!NOTE]
> This integration uses the `intesishome` domain, the same as the IntesisHome integration built into Home Assistant, so it
> replaces the built-in one. Home Assistant asks you to confirm this when you install it.

## Home Assistant Marketplace (recommended)

On Home Assistant 2026.11 or newer, the Marketplace is built in. It replaces HACS.

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Fahed-Alhammadi&repository=IntesisHome&category=integration)

1. Click the badge above, or open **Settings → Marketplace** and add `https://github.com/Fahed-Alhammadi/IntesisHome` as a
   custom repository with the type **Integration**.
2. Click **Install** and confirm that it replaces the built-in integration.
3. Restart Home Assistant if it asks you to.

The integration is not in the public Marketplace catalog, because the catalog does not accept integrations that replace a
built-in one. Adding it by link works the same way.

## HACS (Home Assistant 2026.10 or older)

1. Open **HACS** in Home Assistant.
2. Open the three-dot menu → **Custom repositories**.
3. Add `https://github.com/Fahed-Alhammadi/IntesisHome` with the type **Integration**.
4. Search for **IntesisHome** and click **Download**.
5. Restart Home Assistant.

## Manual

1. Download the latest release from the [Releases](https://github.com/Fahed-Alhammadi/IntesisHome/releases) page.
2. Copy the `custom_components/intesishome/` folder into your Home Assistant `config/custom_components/` folder.
3. Restart Home Assistant.

## Set it up

1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **IntesisHome**.
3. Enter your IntesisHome **username** and **password**.

Each AC unit linked to the account appears as its own device, with all its entities under it. You can give the device an area.

If your password changes, Home Assistant shows a re-authentication prompt once the cloud rejects the old one. The integration
checks for that every minute. Re-authentication asks only for the new password; the device and its entities stay.

## Update

- **Marketplace or HACS:** Home Assistant shows an update when a new release is out. Install it and restart Home Assistant.
- **Manual:** replace `config/custom_components/intesishome/` with the folder from the new release and restart.

Read the [changelog](../../CHANGELOG.md) first: a release that needs you to do something has a **Before you update** note. Your
setup and entities are kept.

## Remove

1. Go to **Settings → Devices & Services → IntesisHome**, open the menu and choose **Delete**.
2. If you installed it from the Marketplace or HACS, remove it there as well. If you installed it by hand, delete
   `config/custom_components/intesishome/`.
3. Restart Home Assistant.
