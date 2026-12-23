# Getting help

IntesisHome for Home Assistant is made by one person. A question with the right details gets a good answer much sooner.

## Look here first

| What you see | Try this |
| --- | --- |
| "Invalid username or password." during setup | Check the username and password. Try signing in to the IntesisHome app with them. |
| "No devices are linked to this account." | Link the AC unit to your account in the IntesisHome app first, then try again. |
| "Failed to connect." during setup, or all entities are unavailable | The IntesisHome cloud cannot be reached right now (entities go unavailable after about 3 minutes without fresh data). Try the setup again later; once set up, the integration keeps trying by itself. For entities, look at the **Connectivity** sensor and the log. |
| A change made with the remote does not show yet | Wait up to a minute: the cloud is asked for new data every 60 seconds. |
| A command ends in an error | The cloud did not accept it, also after a second try. Try again later; if it keeps failing, turn on debug logging and open an issue. |
| `Poll of IntesisHome failed: No answer within 30 seconds` in the log | The cloud did not answer one update in time. The next one follows a minute later, so a few a day can be ignored. |
| Home Assistant asks for the password again | The cloud rejected the saved password. Enter the current one; the setup and entities stay. |
| A sensor you expected is missing | The unit did not report that value at setup. Reload the integration once the unit reports it. |

The [troubleshooting guide](docs/guides/troubleshooting.md) shows how to turn on debug logging, and the
[documentation](docs/README.md) has the rest.

## Ask

- **A question or a problem:** [open an issue](https://github.com/Fahed-Alhammadi/IntesisHome/issues/new/choose). Look through
  the [existing ones](https://github.com/Fahed-Alhammadi/IntesisHome/issues?q=is%3Aissue) first, also the closed ones. Add your
  Home Assistant version, the integration version and the debug log.
- **A security problem:** [report it privately](https://github.com/Fahed-Alhammadi/IntesisHome/security/advisories/new).

Please leave out passwords, tokens, device IDs and IP addresses.

Only the [latest release](https://github.com/Fahed-Alhammadi/IntesisHome/releases/latest) is supported. If yours is older,
update first: the problem may be gone.
