"""Configure fixed zones, fixed coordinates or mobile tracker search areas."""

from copy import deepcopy
from uuid import uuid4

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .api import fetch
from .const import DOMAIN
from .matching import distance, reconcile
from .profiles import resolve_location, select_fixed

SOURCES = {"zone": "zone", "device_tracker": "device_tracker"}


def choices(records: dict[str, dict]) -> list:
    """Use coordinates to distinguish multiple stations sharing one address."""
    return [
        selector.SelectOptionDict(
            value=uid,
            label=(f"{record['name']} — "
                   f"{record['coordinates'][1]:.5f}, {record['coordinates'][0]:.5f}"),
        )
        for uid, record in sorted(records.items(), key=lambda item: (item[1]["name"], item[0]))
    ]


def select_schema(records: dict[str, dict]) -> vol.Schema:
    """Build a multiple-selection form for fixed stations."""
    selected = [uid for uid, record in records.items() if record["selected"]]
    return vol.Schema({
        vol.Required("selected", default=selected): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=choices(records), multiple=True,
                mode=selector.SelectSelectorMode.LIST,
            )
        )
    })


def source_schema(default: str, fixed_only: bool = False, moving_only: bool = False) -> vol.Schema:
    """Keep an existing hub's identity policy intact when editing its source."""
    if moving_only:
        sources = ["device_tracker"]
    elif fixed_only:
        sources = ["zone", "coordinates"]
    else:
        sources = ["zone", "device_tracker", "coordinates"]
    return vol.Schema({
        vol.Required("source_type", default=default): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=sources, translation_key="source_type",
                mode=selector.SelectSelectorMode.LIST,
            )
        )
    })


def settings_schema(hass, source: str, defaults: dict, new: bool) -> vol.Schema:
    """Build the search settings form for the selected location type."""
    moving = source == "device_tracker"
    fields = {}
    if new:
        fields[vol.Required("name", default=defaults.get("name", "Public EV Charging NL"))] = str
    if source in SOURCES:
        entity = defaults.get("source_entity")
        if not entity or not entity.startswith(SOURCES[source] + "."):
            entity = "zone.home" if source == "zone" else None
        key = vol.Required("source_entity", default=entity) if entity else vol.Required("source_entity")
        fields[key] = selector.EntitySelector(selector.EntitySelectorConfig(domain=SOURCES[source]))
    else:
        fields[vol.Required("latitude", default=defaults.get("latitude", hass.config.latitude))] = (
            vol.All(vol.Coerce(float), vol.Range(min=-89, max=89))
        )
        fields[vol.Required("longitude", default=defaults.get("longitude", hass.config.longitude))] = (
            vol.All(vol.Coerce(float), vol.Range(min=-180, max=180))
        )
    fields.update({
        vol.Required("radius", default=defaults.get("radius", 2000 if moving else 500)):
            vol.All(vol.Coerce(int), vol.Range(min=50, max=5000)),
        vol.Required("interval", default=defaults.get("interval", 60 if moving else 300)):
            vol.All(vol.Coerce(int), vol.Range(min=60, max=86400)),
        vol.Required("maximum_stations", default=defaults.get("maximum_stations", 20 if moving else 0)):
            vol.All(vol.Coerce(int), vol.Range(min=0, max=1000)),
        vol.Required("tariffs_enabled", default=defaults.get("tariffs_enabled", new)): bool,
        vol.Required("estimate_energy_kwh", default=defaults.get("estimate_energy_kwh", 20)):
            vol.All(vol.Coerce(float), vol.Range(min=1, max=200)),
        vol.Required("map_pictures", default=defaults.get("map_pictures", False)): bool,
    })
    if not moving:
        fields[vol.Required("automatic", default=defaults.get("automatic", False))] = bool
    return vol.Schema(fields)


class NDWConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Create a hub with a selected location source."""

    VERSION = 1  # Existing v0.1.1 entries retain their data and identities.

    async def async_step_user(self, user_input=None):
        """Select the source before showing source-specific settings."""
        if user_input is not None:
            self.location_source = user_input["source_type"]
            return await self.async_step_settings()
        return self.async_show_form(step_id="user", data_schema=source_schema("zone"))

    async def async_step_settings(self, user_input=None):
        """Validate a fixed search or configure a mobile search."""
        errors = {}
        if user_input is not None:
            settings = {**user_input, "source_type": self.location_source}
            if self.location_source == "device_tracker":
                settings["automatic"] = True
                # The initial coordinator refresh can retry if GPS is unavailable.
                return self.async_create_entry(
                    title=settings["name"], data={**settings, "records": {}}
                )
            try:
                features = await fetch(self.hass, settings)
                self.settings, self.records = settings, {}
                live = reconcile(self.records, features)
                if settings["automatic"]:
                    select_fixed(self.records, live, True, settings["maximum_stations"])
                    return self.async_create_entry(
                        title=settings["name"], data={**settings, "records": self.records}
                    )
                return await self.async_step_stations()
            except Exception:
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="settings", errors=errors,
            data_schema=settings_schema(self.hass, self.location_source, user_input or {}, True),
        )

    async def async_step_stations(self, user_input=None):
        """Persist the initial manual station selection."""
        if user_input is not None:
            for uid, record in self.records.items():
                record["selected"] = uid in user_input["selected"]
                record["excluded"] = not record["selected"]
            return self.async_create_entry(
                title=self.settings["name"], data={**self.settings, "records": self.records}
            )
        return self.async_show_form(step_id="stations", data_schema=select_schema(self.records))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Return the options flow for an existing hub."""
        return NDWOptionsFlow()


class NDWOptionsFlow(config_entries.OptionsFlow):
    """Change search settings without replacing existing fixed identities."""

    async def async_step_init(self, user_input=None):
        """Select a compatible source for an existing hub."""
        self.defaults = {**self.config_entry.data, **self.config_entry.options}
        source = self.defaults.get("source_type", "coordinates")
        if user_input is not None:
            self.location_source = user_input["source_type"]
            return await self.async_step_settings()
        return self.async_show_form(
            step_id="init",
            data_schema=source_schema(
                source, fixed_only=source != "device_tracker", moving_only=source == "device_tracker"
            ),
        )

    async def async_step_settings(self, user_input=None):
        """Preview the new search area before accepting a manual selection."""
        errors = {}
        if user_input is not None:
            self.settings = {**user_input, "source_type": self.location_source}
            if self.location_source == "device_tracker":
                self.settings["automatic"] = True
            if self.settings.get("automatic"):
                self.settings["reset_exclusions"] = not self.defaults.get("automatic", False)
                return self.finish()
            try:
                center = resolve_location(self.hass, self.settings)
                features = await fetch(self.hass, self.settings, center)
                self.original_records = self.config_entry.runtime_data.records
                preview = deepcopy(self.original_records)
                live = reconcile(preview, features)
                lat, lon = center
                self.preview = {
                    uid: record for uid, record in preview.items()
                    if uid in live or (
                        record["selected"]
                        and distance([lon, lat], record["coordinates"]) <= self.settings["radius"]
                    )
                }
                return await self.async_step_stations()
            except Exception:
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="settings", errors=errors,
            data_schema=settings_schema(self.hass, self.location_source, user_input or self.defaults, False),
        )

    async def async_step_stations(self, user_input=None):
        """Save the selected identities, including newly discovered stations."""
        if user_input is not None:
            selected = user_input["selected"]
            self.settings["selected"] = selected
            self.settings["preview_records"] = {
                uid: self.preview[uid] for uid in selected if uid not in self.original_records
            }
            return self.finish()
        return self.async_show_form(step_id="stations", data_schema=select_schema(self.preview))

    def finish(self):
        """Mark the options revision so a selection is applied only once."""
        return self.async_create_entry(title="", data={**self.settings, "revision": uuid4().hex})
