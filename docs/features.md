# All features

Each AC unit gets one device in Home Assistant with the entities below. Climate and Connectivity are always
there; the other entities are only created when the unit reports that value.

## Climate

| Feature | Values |
| --- | --- |
| HVAC modes | Off, Heat, Cool, Dry, Fan only, Auto *(what the unit supports)* |
| Fan modes | Auto, Quiet, Low, Medium, High, Max, or Speed 1 to 6 *(what the unit supports)* |
| Swing | Vertical and horizontal vane positions *(where supported)* |
| Presets | Eco, Comfort, Boost (Powerful) *(where supported)* |
| Target temperature | From the unit's minimum (at most 18 °C) to its maximum |
| Extra attributes | `rssi` (Wi-Fi signal), `run_hours` |

Modes, fan speeds and swing positions are read from the unit and checked again on every update, so Home Assistant never offers
one your AC cannot do. The three presets are offered together when the unit reports a preset; the cloud does not say which of
them it supports.

The icon follows the mode:

| Mode | Icon |
| --- | --- |
| Cool | `mdi:snowflake` |
| Heat | `mdi:white-balance-sunny` |
| Dry | `mdi:water-off` |
| Fan only | `mdi:fan` |
| Auto | `mdi:cached` |
| Off | the default thermostat icon |

## Sensors

| Entity | Unit | Category | On by default |
| --- | --- | --- | --- |
| Outdoor temperature | °C | none | yes |
| Wi-Fi signal strength | dBm | Diagnostic | yes |
| Filter due | h | Diagnostic | yes |
| Error code | none | Diagnostic | no |

## Binary sensors

| Entity | On means | Category |
| --- | --- | --- |
| Problem | The unit reports an alarm | Diagnostic |
| Filter | The filter needs cleaning | Diagnostic |
| Connectivity | The cloud has fresh data for the unit | Diagnostic |

## Buttons

| Entity | Action | Category |
| --- | --- | --- |
| Reset filter | Clears the filter-clean reminder on the unit | Configuration |

## Setup and recovery

- **Set up in the UI** with your IntesisHome username and password. No YAML.
- **Re-authentication** when the cloud rejects the password: Home Assistant asks for the new one, and nothing has to be removed.
- **Commands are checked.** If the cloud does not accept a command, even after a second try, Home Assistant shows an error
  instead of failing silently.
- **Outages heal by themselves.** Timeouts and cloud errors are retried in the background. Entities go unavailable after about
  3 minutes without fresh data and come back when data arrives.

## Known limitations

- **Cloud only.** There is no local control. If the IntesisHome cloud is down, the units cannot be controlled from Home Assistant.
- **Up to about a minute** before changes made with the remote or the IntesisHome app show in Home Assistant. Changes made in
  Home Assistant show right away.
- **Lowest setpoint:** the lowest target temperature offered is 18 °C, or the unit's own minimum if that is lower.
- **Values reported late:** if a unit starts reporting a sensor value after setup, reload the integration to create that entity.
- **One service:** only the IntesisHome cloud service. airconwithme, anywAiR and Aquarea heat pumps are not supported.
