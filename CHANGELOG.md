# Changelog

All notable changes to the IntesisHome integration. Newest first.

## Unreleased

## 2.0.8 (2026-12-24)

**The AC no longer goes unavailable for minutes because of one request the cloud does not answer.**

**Before you update:** the Error code sensor (off by default) now shows `36` instead of `36.0`. Change automations that compare its text.

- A request for the state is given up after 30 seconds instead of 5 minutes. The same goes for the login form.
- When no unit is online while Home Assistant starts, setup is tried again until one reports. Before, all sensors were missing until a reload.
- The climate card shows what the unit does when a mode change fails halfway, instead of the state from before.
- Setting a temperature together with a mode the unit does not have is refused. Before, it turned the unit on first.
- Setting a temperature together with a mode sends only the new temperature, not the old one first.
- A temperature chosen while a mode change is still being sent is no longer replaced by the old one.
- A mode chosen just after the unit dropped off the cloud is sent correctly.
- A command no longer looks undone when an update was already on its way.
- Presets appear without a reload when the unit reports them late.
- The Problem and Filter sensors show "unknown" when the unit sends no value, instead of "OK".
- Connection errors in the log and on the integration page say what went wrong.
- A command that is still being retried stops when the integration is reloaded.

- Docs: added this changelog, brought the README and `SECURITY.md` in line with the project's standard layout.
- Docs: new README with a header picture and a short quick start. The details moved to guides in `docs/` (installing, all features, how it works, troubleshooting).
- Added `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SUPPORT.md`, issue forms and a pull request template.
- Docs: the README has an example automation, and says which services it does not work with.
- Added tests with a fake cloud. GitHub runs them for every change and once a week, on Home Assistant 2024.12 and on the newest release.

## 2.0.7 (2026-12-15)

**Changes made with the remote or the app now show in Home Assistant within about a minute.**

- The integration now polls the IntesisHome cloud every 60 seconds instead of every 120 seconds. 60 seconds is the lowest interval `pyintesishome` allows.
- Entities now go unavailable after about 3 minutes without fresh data (was about 5).

## 2.0.6 (2026-12-06)

**Ready for the Home Assistant Marketplace (HA 2026.11 and later).**

- The README now explains installing from the Marketplace first, with HACS steps kept for HA 2026.10 and older.
- `manifest.json` now lists `categories` and `connectivity`, like the built-in integration.
- Removed `strings.json` and the `render_readme` key from `hacs.json`. No change in behaviour.

## 2.0.5 (2026-11-16)

**The integration now supports the IntesisHome cloud service only.**

- Removed the airconwithme / anywAiR service choice from setup and reauthentication.
- Commands always go through the IntesisHome web portal; the old command socket path is gone.
- Removed the Aquarea heat and cool power sensors.

**Before you update:** if you used airconwithme or anywAiR, stay on 2.0.4. Existing IntesisHome entries load unchanged.

## 2.0.4 (2026-11-16)

**The integration now recovers from cloud outages on its own.**

- A timeout or an error page from the cloud no longer stops background updates for good. Reloading the integration also works again after such an error.
- An outage during setup now shows "cannot connect" and retries, instead of failing setup.
- Entities and the Connectivity sensor now go unavailable during an outage, and come back when the cloud does.
- The connection health check now runs every minute (was 5 minutes).
- Heat and cool power sensors now show 0 for an idle unit instead of "unknown".
- Unknown HVAC modes and swing positions are logged once instead of on every update.

## 2.0.3 (2026-11-10)

**Commands survive short portal outages.**

- A command that fails is sent once more after 2 seconds, with a fresh portal login.
- Removed a misleading warning about outbound access to the command socket.

## 2.0.2 (2026-11-07)

**No more deprecation warnings on Home Assistant 2026.11.**

- The climate entity uses the new `native_*` temperature properties on HA 2026.11 and later, and the old names on older versions.

## 2.0.1 (2026-11-03)

**Fixed the climate card showing "on" after the AC was turned off.**

- Accepted commands now update the cached state at once.
- Turning the AC on or off from a power button, voice assistant or automation now updates the card at once.
- Choosing an HVAC mode now always powers the unit on first, even if Home Assistant thought it was already on.

## 2.0.0 (2026-09-23)

**Commands no longer use the command socket for the IntesisHome service.**

- Every command goes through the web portal. This removes a 5-second delay and a warning on every command, and avoids socket connections that Intesis may block.
- Entities update right after a command and are checked against the cloud on the next poll.

## 1.1.15 (2026-09-23)

- When the cloud does not acknowledge a command over the socket, the integration resends it through the web portal. Works around an IntesisHome server change in September 2026.

## 1.1.14 (2026-09-23)

- Retried a command once after a half-open socket connection. (Replaced in 1.1.15.)

## 1.1.13 (2026-09-13)

- Fixed quick repeated commands (such as tapping temperature up twice) failing with "did not acknowledge". Commands are now sent one at a time, in order.

## 1.1.12 (2026-09-13)

- Internal clean-up: shared entity code moved into one base class.
- Setting an unknown swing mode now raises an error instead of doing nothing.

## 1.1.11 (2026-09-06)

**Updated to `pyintesishome` 2.5.0, which polls the cloud instead of keeping a push connection.**

- Availability now follows the library's new `is_available` flag.
- The health check now watches for rejected credentials and starts reauthentication.
- `iot_class` changed from `cloud_push` to `cloud_polling`.

## 1.1.10 (2026-08-15)

- Back on `pyintesishome` 2.2.0 after the 2.0.3 pin in 1.1.8. No behaviour change for the cloud service.

## 1.1.9 (2026-08-15)

- Cloud connections now time out after 30 seconds, so retries happen sooner when the cloud is unreachable.

## 1.1.8 (2026-08-15)

- New entities: problem, filter clean and connectivity binary sensors, a reset filter button, and error code (disabled by default) and filter due hours sensors.
- Pinned `pyintesishome` to 2.0.3 (same cloud code as 2.2.0).

## 1.1.7 (2026-08-15)

- Added a choice of cloud service (IntesisHome, airconwithme or anywAiR) to setup and reauthentication. (Removed again in 2.0.5.)

## 1.1.6 (2026-08-15)

- Updated `pyintesishome` to 2.2.0.

## 1.1.5 (2026-08-06)

- Fixed the HVAC mode list sometimes staying at "off" only. Modes, fan speeds, swing positions and presets are now refreshed on every update.

## 1.1.4 (2026-07-19)

- Connection health check with reauthentication when the password is rejected.
- New Wi-Fi signal diagnostic sensor; run hours and signal shown as climate attributes.
- Minimum setpoint capped at 18 °C until the unit reports its own minimum.
- Fixed a target temperature of 0 being ignored, and unknown preset modes are now refused.

## 1.0.0 to 1.1.3 (2026-05-30 to 2026-07-19)

- First releases: UI setup, climate and sensor entities, reauthentication and icons that follow the HVAC mode. These releases have no detailed notes.
