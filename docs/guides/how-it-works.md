# How it works

The integration talks only to the IntesisHome cloud. Your AC's Wi-Fi adapter talks to the same cloud. Nothing connects to the AC
on your network.

```mermaid
sequenceDiagram
    participant HA as Home Assistant
    participant I as Integration
    participant C as IntesisHome cloud
    participant AC as AC unit
    loop every 60 seconds
        I->>C: ask for the state of every unit
        C-->>I: modes, temperatures, sensors
        I-->>HA: write the new state
    end
    HA->>I: set Cool, 22 °C
    I->>C: command through the web portal
    C-->>I: accepted
    I-->>HA: show the new state at once
    C->>AC: pass the command on
```

## Updates

- [`pyintesishome`](https://github.com/jnimmo/pyIntesisHome) asks the cloud for the state of every unit every **60 seconds**,
  the lowest interval the library allows. The cloud publishes no rate limit. It gets 30 seconds to answer.
- When new data arrives, the integration writes it to the entities. Home Assistant never polls the entities itself.
- Changes made with the remote control or the IntesisHome app therefore show up within about a minute.

## Commands

- Every command goes through the IntesisHome **web portal**. The cloud's command socket stopped acknowledging commands in
  September 2026, and the portal kept working.
- Commands are sent one at a time, in the order you give them.
- The integration waits for the portal's answer. If the portal fails, the command is tried once more after 2 seconds. If that
  also fails, Home Assistant shows an error.
- An accepted command updates the entity at once, so you do not have to wait for the next update.

## Watchdog

Once a minute, without contacting the cloud, the integration:

- marks the entities **unavailable** when the cloud has sent no fresh data for about 3 minutes, and available again when it does
  (the **Connectivity** binary sensor shows the same),
- **restarts** the background updates if they ever stopped,
- starts **re-authentication** when the cloud has rejected your credentials.

## What it contacts

- `user.intesishome.com`: the cloud API for the state of the units.
- `accloud.intesis.com`: the web portal for commands.

Your username and password are stored in Home Assistant's config entry storage and sent only to these two hosts.
