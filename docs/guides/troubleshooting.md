# Troubleshooting

## Usual problems

| What you see | What to try |
| --- | --- |
| "Invalid username or password." during setup | Check the username and password. Try signing in to the IntesisHome app with them. |
| "No devices are linked to this account." | Link the unit to your account in the IntesisHome app first. |
| "Failed to connect." during setup | The cloud cannot be reached right now. Try again later. |
| "No unit is reporting to the cloud yet" on the integration page | The AC is offline. Check its power and Wi-Fi. Home Assistant keeps trying and sets everything up once the AC reports. |
| Entities are unavailable | The cloud has sent no fresh data for about 3 minutes. The integration keeps retrying; look at the **Connectivity** binary sensor and the log. |
| A command fails with an error | The cloud did not accept the command, also after a second try. Try again; if it keeps failing, turn on debug logging (below) and open an issue. |
| `Poll of IntesisHome failed: No answer within 30 seconds` in the log | The cloud did not answer one update in time. The next update follows a minute later, so a few of these a day can be ignored. |
| A change made with the remote is not shown yet | Wait up to a minute for the next cloud update. |
| A sensor you expected is missing | The unit did not report that value at setup. Reload the integration once it does. |

## Debug logging

Add this to `configuration.yaml` and restart Home Assistant:

```yaml
logger:
  default: warning
  logs:
    custom_components.intesishome: debug
    pyintesishome: debug
```

Make the problem happen again, then download the log from **Settings → System → Logs**.

> [!IMPORTANT]
> Remove usernames, passwords, tokens, user IDs, device IDs and IP addresses before you share a log in an issue. The log holds a
> new cloud token (`token`) for every update.

Turn debug logging off again afterwards: it writes a few lines every minute.

## Still stuck

[Open an issue](https://github.com/Fahed-Alhammadi/IntesisHome/issues/new/choose) with your Home Assistant version, the
integration version and the log. [SUPPORT.md](../../SUPPORT.md) has more on getting help.
