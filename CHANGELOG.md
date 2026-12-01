# Changelog

## [0.2.0] - 2026-12-01

### Added
- Zone and GPS device tracker location sources, alongside fixed coordinates.
- Dynamic distance-ranked station discovery with a configurable automatic station limit.
- Optional shared OCPI tariff cache, detailed price components, VAT-inclusive energy prices and conservative session cost estimates.
- Straight-line distance and maximum connector power attributes.
- Closest available, lowest energy component and lowest simple estimated cost summaries.
- Optional state-colored marker pictures, disabled-by-default update diagnostics and Dutch configuration translations.
- Auto Entities mobile dashboard and tariff card examples.

### Changed
- Refactor configuration, polling, identity matching, tariff processing and entities into focused, documented modules.
- Prioritize historical provider IDs during fixed-station reconciliation.
- Exclude large catalog and tariff attributes and mobile location attributes from Recorder.
- Reject incomplete responses and avoid exposing search coordinates in availability error messages.
- Add an explicit HTTP user agent and correct repository URLs.
- Add regression tests, including all three location source transitions, and Ruff lint configuration.
- Document data attribution, AI-assisted development, privacy and unofficial project status.

### Compatibility
- Preserve the `public_ev_charging_nl` domain, fixed-station UUIDs and availability states for existing 0.1.1 hubs.
- Existing coordinate hubs keep their settings; enable new tariff and marker options through Configure.
- Mobile search results are transient sensors and do not have permanent station devices.

## [0.1.1] - 2026-12-01

### Changed
- Rename the integration to Public EV Charging NL.
- Replace third-party branding with original project artwork.
- Change the integration domain to `public_ev_charging_nl`.
- Breaking change: reinstall and configure the integration; existing entity and device registrations are not migrated.

## [0.1.0] - 2026-12-01

### Added
- Initial public release (originally named NDW Charging Stations).
- Native configuration flow, configurable search areas and polling intervals.
- Manual station selection and optional automatic discovery.
- Station availability, connector counts, operator details, coordinates and timestamps.
- Persistent station identity and individual station devices.
- Hub catalog, last successful refresh sensor and manual refresh button.
- Marketplace and HACS installation metadata and integration branding.
- Regression tests, repository validation workflows and configuration examples.
