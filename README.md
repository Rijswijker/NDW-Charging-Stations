# Public EV Charging NL

![Public EV Charging NL](custom_components/public_ev_charging_nl/brand/logo.png)

Monitor public EV charging stations in the Netherlands directly in Home Assistant, using open data from NDW. Follow fixed charging stations near home or discover nearby stations around a moving vehicle.

[![Open in Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Rijswijker&repository=Public-EV-Charging-NL&category=integration)
[![HACS validation](https://github.com/Rijswijker/Public-EV-Charging-NL/actions/workflows/hacs.yaml/badge.svg)](https://github.com/Rijswijker/Public-EV-Charging-NL/actions/workflows/hacs.yaml)
[![Hassfest](https://github.com/Rijswijker/Public-EV-Charging-NL/actions/workflows/hassfest.yaml/badge.svg)](https://github.com/Rijswijker/Public-EV-Charging-NL/actions/workflows/hassfest.yaml)
[![Tests](https://github.com/Rijswijker/Public-EV-Charging-NL/actions/workflows/tests.yaml/badge.svg)](https://github.com/Rijswijker/Public-EV-Charging-NL/actions/workflows/tests.yaml)

## Features

- Fixed charging station monitoring using a Home Assistant zone or coordinates.
- Dynamic nearby discovery using a GPS device tracker, with distance-based selection.
- Configurable radius, polling interval and automatic station limit.
- Manual selection of fixed stations, or automatic discovery.
- Individual fixed-station devices with persistent identities across operator changes.
- Connector availability, maximum charging power, distance, operator information and source timestamps.
- Optional OCPI tariffs, VAT-inclusive energy prices and indicative charging costs.
- Optional colored map marker pictures and reusable dashboard examples.
- Shared polling per search area, manual refresh and optional API diagnostics.
- English and Dutch configuration flows.

## Installation

**Marketplace:** Settings → Marketplace → Add from link → enter `https://github.com/Rijswijker/Public-EV-Charging-NL` → Install.

**HACS:** Custom repositories → add the same URL with category Integration → Download.

**Manual:** Copy `custom_components/public_ev_charging_nl` into the Home Assistant `custom_components` directory.

Restart Home Assistant if requested. Open Settings → Devices & services → Add integration → Public EV Charging NL.

## Configuration

Create a separate hub for each search area. Choose one of three location sources:

| Source | Selection | Entity behavior |
| --- | --- | --- |
| Zone | Select a Home Assistant zone and a search radius. | Fixed devices; manual or automatic selection. |
| GPS device tracker | Select a tracker with latitude and longitude attributes. | Dynamic sensors under the hub, updated as the search area moves. |
| Fixed coordinates | Enter latitude and longitude. | Fixed devices; manual or automatic selection. |

| Setting | Zone / fixed coordinates | GPS tracker |
| --- | --- | --- |
| Default radius | 500 m | 2,000 m |
| Default polling interval | 300 s | 60 s |
| Automatic selection | Off | Always on |
| Maximum stations | 0 (unlimited) | 20 (0 = unlimited) |
| Tariff enrichment (new hubs) | On | On |
| Example charging session | 20 kWh | 20 kWh |
| Colored marker pictures | Off | Off |

Radius is measured from the selected source's coordinates, independently of the configured zone radius. Search distances are straight-line distances, not driving distances. The radius is configurable from 50 to 5,000 m. Very dense search areas may exceed NDW's 1,000-object response limit; reduce the radius in that case.

### Fixed monitoring

Select the stations to monitor or enable automatic selection. Automatic selection fills unused capacity with the nearest eligible stations and preserves previously selected identities. Temporarily missing stations within the search area remain unavailable and count toward the automatic limit. A limit of zero is unlimited; manual selections are not capped. Change settings or selections through Configure. Switching between fixed coordinates and a zone preserves existing identities where possible.

### Mobile search

Select a GPS-enabled vehicle or mobile-device tracker. Its current coordinates are read at every polling cycle. The nearest results within the radius and configured maximum receive availability sensors under the hub. Results outside the current selection are removed from the entity registry after a successful update; no permanent station devices are created for mobile results. If the tracker has no valid coordinates, the search becomes unavailable rather than falling back to home. Add a separate hub to change from fixed to mobile monitoring or vice versa.

Use [Auto Entities](https://github.com/thomasloven/lovelace-auto-entities) to populate a list or map dynamically. See the [nearby dashboard](examples/nearby_dashboard.yaml) and [map](examples/map_card.yaml) examples. A moving tracker sends a geographic search bounding box to NDW on each poll. Recorder history may still retain previous entity names or states; review your history settings if this matters for privacy.

## Entities

Each hub provides:

| Entity | Purpose |
| --- | --- |
| Stations | Count of all discovered NDW objects; `features` contains the catalog. |
| Last successful refresh | Timestamp of the latest successful availability update. |
| Refresh | Manually request an update. |
| Consecutive update errors | Diagnostic sensor, disabled by default; includes the last error and tariff cache status. |

Each fixed station or mobile result provides one availability sensor with the `mdi:ev-plug-type2` icon.

| State | Meaning |
| --- | --- |
| `Available` | At least one connector is free. |
| `Occupied` | No connectors are free. |
| `unknown` | Connector availability is missing or invalid. |
| `unavailable` | Station cannot be matched, location source is missing, or availability update failed. |

Station attributes include `available`, `total`, `address`, `operator`, `cpo_id`, `ndw_id`, `last_updated`, `latitude`, `longitude`, `coordinates`, `availabilities`, `distance_m`, `max_power_kw` and `tracking_mode` (`fixed` or `dynamic`). Fixed stations also expose `previous_ndw_ids`. Source timestamps are normalized to UTC ISO 8601. Maximum power is the highest reported connector rating, not a guarantee of charging speed.

The catalog includes `tracked_count`, `nearby_stations` for mobile hubs, `closest_available`, `lowest_energy_component`, and `lowest_estimated_cost`. The latter three refer to currently tracked results, not necessarily every discovered station. The catalog retains pricing summaries; full tariff components are available on individual station sensors.

## Tariffs and charging costs

Enable tariffs in the hub configuration. The integration uses NDW's published OCPI tariff dataset and matches connector tariff references by country, operator and tariff ID. A single in-memory cache is shared across all hubs, refreshed when due (normally every six hours). Failed downloads retain the last valid cache and are retried after 15 minutes on subsequent polling cycles. Tariff downloads do not block availability polling; prices appear after a successful download and a subsequent availability update.

| Attribute | Meaning |
| --- | --- |
| `tariffs` | Matched OCPI tariff details, including ENERGY, FLAT, TIME and PARKING_TIME components, VAT, billing steps and restrictions. |
| `min_energy_price_excl_vat_eur_kwh` | Lowest current unrestricted published EUR energy component, excluding VAT. |
| `min_energy_price_incl_vat_eur_kwh` | Same, including VAT when explicitly supplied. |
| `min_available_energy_price_incl_vat_eur_kwh` | Lowest such component for a connector reported as available. |
| `estimate_energy_kwh` | Configured example session size. |
| `estimated_min_cost_eur` | Lowest eligible simple session estimate among matching tariffs. |
| `estimated_min_available_cost_eur` | Lowest eligible simple estimate for available connectors. |
| `tariff_status` | `available`, `not_found`, `not_current`, `pending_or_unavailable`, `stale` or `invalid`. |
| `tariffs_updated` | Time of the last successful tariff cache download. |

Cost estimates use explicit VAT, energy billing steps and applicable flat fees for simple, unrestricted EUR tariffs. Time-based or parking fees, unknown VAT, restrictive tariffs and minimum/maximum price clauses are not guessed. Such tariffs retain their component details but do not produce a simple session estimate. A missing price is not zero. Different charging cards, subscriptions, roaming agreements and changing prices can affect actual costs. A low energy component does not necessarily mean a low total session cost. Only compare current data, and verify prices with the operator or charging provider before charging.

## Configuration examples

Examples are optional, use illustrative Amsterdam addresses and do not require extra runtime dependencies for the integration itself. Replace sample entity IDs with your own.

| Example | Description |
| --- | --- |
| [Notifications](examples/README.md#notifications) | One-shot mobile alert for a fixed station. |
| [Dashboard](examples/README.md#dashboard) | Individual Mushroom cards with availability, timestamps and notification controls. |
| [Mobile dashboard](examples/nearby_dashboard.yaml) | Auto Entities list of nearby stations, sorted by distance. |
| [Map](examples/README.md#map) | Dynamic map with optional native marker pictures. |
| [Tariff card](examples/tariff_card.yaml) | Published prices and indicative session costs. |
| [CarPlay](examples/README.md#carplay) | Notification switches and manual refresh shortcuts. |

## Upgrading

**From 0.1.1:** The integration domain, existing hub identifiers, fixed station UUIDs and availability state contract are unchanged. Existing coordinate hubs continue to operate with their previous settings. Use Configure to select a zone instead or enable tariffs and marker pictures. Keep the same hub rather than deleting it if you want to preserve fixed-station identities.

**From 0.1.0 (NDW Charging Stations):** The domain changed from `ndw_charging` to `public_ev_charging_nl` in version 0.1.1. Back up Home Assistant, record existing entity IDs, remove the old integration entry and installation, then install and configure this integration. The old domain's configuration and registry IDs are not automatically migrated.

## Data handling

Fixed stations use persistent UUIDs, known current and historical IDs, normalized addresses and conservative geographic matching. Ambiguous matches are left unavailable. An incomplete API response is rejected. Large, frequently changing catalog and tariff attributes are excluded from Recorder; availability state history remains available. Mobile location attributes are also excluded from recording. A source timestamp represents the operator's update time, not necessarily the time when occupancy last changed.

## Development and support

The integration was created with AI assistance. It is an independent community project, and feedback, bug reports and code reviews are welcome.

- [Report an issue](https://github.com/Rijswijker/Public-EV-Charging-NL/issues) (remove personal locations and credentials from logs).
- Run regression tests: `python -m unittest discover -s tests -v`.
- Run static lint checks: `ruff check custom_components`.
- See [CHANGELOG.md](CHANGELOG.md) for release history.

## Disclaimer and data attribution

Public EV Charging NL uses open charging-point and tariff data published by NDW (Nationaal Dataportaal Wegverkeer) through the DOT-NL platform in the context of AFIR. This is an unofficial Home Assistant integration and is not affiliated with or endorsed by NDW, Home Assistant or any charge point operator (CPO).

Availability, connector details and tariffs can be delayed, incomplete or incorrect. Always verify the connector and applicable charging price on-site or with your charging provider before relying on the information.

**Data source and credit: NDW open data.**

- [NDW Open Data Portal](https://opendata.ndw.nu/)
- [DOT-NL data consumption documentation](https://docs.ndw.nu/en/data-uitwisseling/interface-beschrijvingen/dafne-api/dafne_api_consumer_pull/)
- [OCPI tariff dataset (JSON, gzip)](https://opendata.ndw.nu/charging_point_tariffs_ocpi.json.gz)
- [OCPI charging location dataset (JSON, gzip)](https://opendata.ndw.nu/charging_point_locations_ocpi.json.gz)

## License

MIT. The project uses original branding. NDW data remains subject to its applicable open-data terms.
