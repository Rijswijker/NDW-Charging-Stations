# NDW Charging Stations

![NDW logo](custom_components/ndw_charging/brand/logo.png)

Monitor public EV charging stations in the Netherlands directly in Home Assistant using NDW open data.

[![Open in Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Rijswijker&repository=NDW-Charging-Stations&category=integration)
[![HACS validation](https://github.com/Rijswijker/NDW-Charging-Stations/actions/workflows/hacs.yaml/badge.svg)](https://github.com/Rijswijker/NDW-Charging-Stations/actions/workflows/hacs.yaml)
[![Hassfest](https://github.com/Rijswijker/NDW-Charging-Stations/actions/workflows/hassfest.yaml/badge.svg)](https://github.com/Rijswijker/NDW-Charging-Stations/actions/workflows/hassfest.yaml)
[![Tests](https://github.com/Rijswijker/NDW-Charging-Stations/actions/workflows/tests.yaml/badge.svg)](https://github.com/Rijswijker/NDW-Charging-Stations/actions/workflows/tests.yaml)

## Features

- Live availability and connector counts for selected charging stations.
- Configurable search area and polling interval, with optional automatic discovery.
- Dedicated station devices and persistent identifiers across operator changes.
- Operator information, geographic coordinates and source timestamps.
- Shared polling and manual refresh for each search area.

## Installation

**Marketplace:** Settings → Marketplace → Add from link → enter `https://github.com/Rijswijker/NDW-Charging-Stations` → Install.

**HACS:** Custom repositories → add the same URL with category Integration → Download.

**Manual:** Copy `custom_components/ndw_charging` into your Home Assistant `custom_components` directory.

Restart Home Assistant if requested. Open Settings → Devices & services → Add integration → NDW Charging Stations.

## Configuration

| Setting | Default |
| --- | --- |
| Search center | Home Assistant home location |
| Search radius | 500 m |
| Polling interval | 300 s |
| Automatic discovery | Off |

Select the stations to monitor. Coordinates distinguish stations sharing an address. Use Configure to adjust the radius, interval, discovery and selection. Add a separate hub for another search center. Automatic discovery adds newly discovered locations, not previously excluded stations.

## Entities

Each hub provides a station catalog (count and `features` attribute), a last successful refresh timestamp and a refresh button. Each selected station has one availability sensor with the `mdi:ev-plug-type2` icon.

| State | Meaning |
| --- | --- |
| `Available` | At least one connector is free |
| `Occupied` | No connectors are free |
| `unknown` | Availability data is missing or invalid |
| `unavailable` | Station cannot be matched or the API update failed |

Station attributes include `available`, `total`, `address`, `operator`, `cpo_id`, `ndw_id`, `previous_ndw_ids`, `last_updated`, `latitude`, `longitude`, `coordinates` and `availabilities` when supplied or applicable. The source timestamp is normalized to UTC ISO 8601. The refresh button records its last press; the refresh sensor reports successful scheduled or manual updates.

## Examples

The examples use five addresses in Amsterdam for illustration. Replace entity IDs with those in your own installation.

| Example | Description |
| --- | --- |
| [Notifications](examples/README.md#notifications) | One-shot mobile alert when a station becomes free |
| [Dashboard](examples/README.md#dashboard) | Mushroom cards with connector counts, relative timestamps and notification controls |
| [Map](examples/README.md#map) | Plug icons with green, red and gray markers |
| [CarPlay](examples/README.md#carplay) | Notification switches and manual refresh shortcuts |

## Data and behavior

Stations are matched by known IDs with location validation, then address and coordinates, then a unique nearby match within 10 meters. Ambiguous matches are left unavailable. Temporary disappearance does not delete a station. Explicit deselection removes its entity on reload; reselecting may change a customized entity ID. Stale source timestamps do not independently mark a station offline. Incomplete paginated responses are rejected; reduce the search radius if necessary. Large catalog attributes can be excluded from Recorder to reduce database growth.

## Support and development

Report issues through [GitHub Issues](https://github.com/Rijswijker/NDW-Charging-Stations/issues). Remove personal locations and credentials from logs before sharing.

Run regression tests with `python -m unittest discover -s tests -v`. See [CHANGELOG.md](CHANGELOG.md) for release history.

## License

MIT. This independent community project is not affiliated with NDW or Home Assistant. NDW branding belongs to its respective rights holder and is not included in the software license.
