"""Expose fixed availability, mobile search results and hub diagnostics."""

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .device import hub_info, station_info
from .profiles import desired_entities, nearby_entity_prefix


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Create hub sensors and reconcile the current availability entities."""
    coordinator = entry.runtime_data
    added: set[str] = set()
    registry = er.async_get(hass)
    prefix = nearby_entity_prefix(entry.entry_id)

    def discover() -> None:
        """Add new results and remove stale mobile results or deselected stations."""
        if not coordinator.last_update_success:
            return
        desired = desired_entities(
            entry.entry_id, coordinator.records, coordinator.data["live"], coordinator.moving
        )
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            uid = entity.unique_id
            station_entity = uid.startswith(prefix) or uid in coordinator.records
            if entity.domain == "sensor" and station_entity and uid not in desired:
                registry.async_remove(entity.entity_id)
                added.discard(uid)
        added.intersection_update(desired)
        fresh = set(desired) - added
        added.update(fresh)
        if fresh:
            async_add_entities([
                NearbyStation(coordinator, uid, desired[uid])
                if coordinator.moving else Station(coordinator, uid)
                for uid in sorted(fresh)
            ])

    async_add_entities([
        Catalog(coordinator, entry), LastRefresh(coordinator, entry), Diagnostics(coordinator, entry)
    ])
    discover()
    entry.async_on_unload(coordinator.async_add_listener(discover))


class Availability(CoordinatorEntity, SensorEntity):
    """Common state and optional marker artwork for charging stations."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:ev-plug-type2"
    _unrecorded_attributes = frozenset({
        "availabilities", "tariffs", "last_updated", "tariffs_updated",
        "previous_ndw_ids", "entity_picture",
    })

    @property
    def available(self) -> bool:
        """Do not advertise stale availability after a failed update."""
        return super().available and self.feature is not None

    @property
    def native_value(self) -> str | None:
        """Keep the original Available/Occupied state contract."""
        feature = self.feature
        if not feature or feature["available"] is None:
            return None
        return "Available" if feature["available"] > 0 else "Occupied"

    @property
    def entity_picture(self) -> str | None:
        """Optionally supply a state-colored local PNG to compatible cards."""
        if not self.coordinator.settings.get("map_pictures", False):
            return None
        color = "unknown"
        if self.available:
            color = {"Available": "available", "Occupied": "occupied"}.get(
                self.native_value, "unknown"
            )
        return f"/api/{DOMAIN}/markers/{color}.png"


class Station(Availability):
    """Availability sensor attached to a persistent fixed-station device."""

    _attr_name = "Availability"

    def __init__(self, coordinator, uid: str) -> None:
        super().__init__(coordinator)
        self.uid = uid
        self._attr_unique_id = uid
        self._attr_device_info = station_info(
            coordinator.entry, coordinator.records[uid], coordinator.hub_device_id
        )

    @property
    def feature(self) -> dict | None:
        """Return current data for the persisted station identity."""
        return self.coordinator.data["live"].get(self.uid)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Keep identity and coordinates even when availability is missing."""
        record = self.coordinator.records[self.uid]
        feature = self.feature or {}
        if not self.available:
            feature = {}
        longitude, latitude = feature.get("coordinates", record["coordinates"])
        return {
            **feature,
            "address": feature.get("address", record["address"]),
            "ndw_id": record["ndw_id"],
            "previous_ndw_ids": record["previous_ndw_ids"],
            "longitude": longitude,
            "latitude": latitude,
            "tracking_mode": "fixed",
        }


class NearbyStation(Availability):
    """Transient station sensor under a mobile hub; not a separate device."""

    _unrecorded_attributes = Availability._unrecorded_attributes | frozenset({
        "latitude", "longitude", "coordinates", "address", "distance_m",
    })

    def __init__(self, coordinator, uid: str, station_id: str) -> None:
        super().__init__(coordinator)
        self.station_id = station_id
        self._attr_unique_id = uid
        self._attr_name = f"{self.feature['address']} Availability"
        self._attr_device_info = hub_info(coordinator.entry)

    @property
    def feature(self) -> dict | None:
        """Return a live result identified by its current provider ID."""
        return self.coordinator.data["live"].get(self.station_id)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Hide a mobile result's coordinates on failure to avoid stale map pins."""
        if not self.available:
            return {"tracking_mode": "dynamic"}
        feature = self.feature
        longitude, latitude = feature["coordinates"]
        return {
            **feature,
            "longitude": longitude,
            "latitude": latitude,
            "tracking_mode": "dynamic",
        }


def catalog_row(feature: dict) -> dict:
    """Keep catalog compatibility without duplicating complete tariff records."""
    return {key: value for key, value in feature.items() if key != "tariffs"}


class Catalog(CoordinatorEntity, SensorEntity):
    """Count all discovered objects; expose selected results and useful summaries."""

    _attr_has_entity_name = True
    _attr_name = "Stations"
    _attr_icon = "mdi:ev-station"
    _unrecorded_attributes = frozenset({
        "features", "nearby_stations", "closest_available", "lowest_energy_component",
        "lowest_estimated_cost",
    })

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = entry.entry_id + "_catalog"
        self._attr_device_info = hub_info(entry)

    @property
    def native_value(self) -> int:
        """Return the number of NDW objects inside the search radius."""
        return len(self.coordinator.data["features"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Publish the catalog and summaries only when the data is current."""
        coordinator = self.coordinator
        mode = "dynamic" if coordinator.moving else "fixed"
        base = {
            "tracking_mode": mode,
            "source_type": coordinator.settings.get("source_type", "coordinates"),
        }
        if not self.available:
            return base
        features = list(coordinator.data["features"].values())
        live = coordinator.data["live"]
        results = list(live.values()) if coordinator.moving else [
            feature for uid, feature in live.items() if coordinator.records[uid]["selected"]
        ]
        results.sort(key=lambda feature: (feature.get("distance_m", float("inf")), feature["ndw_id"]))
        free = [
            feature for feature in results
            if feature.get("available") is not None and feature["available"] > 0
        ]
        priced = [
            feature for feature in free
            if feature.get("tariff_status") == "available"
            and feature.get("min_available_energy_price_incl_vat_eur_kwh") is not None
        ]
        cheapest_component = min(
            priced, key=lambda feature: feature["min_available_energy_price_incl_vat_eur_kwh"],
            default=None,
        )
        estimated = [
            feature for feature in free
            if feature.get("tariff_status") == "available"
            and feature.get("estimated_min_available_cost_eur") is not None
        ]
        cheapest_estimate = min(
            estimated, key=lambda feature: feature["estimated_min_available_cost_eur"],
            default=None,
        )
        return {
            **base,
            "features": [catalog_row(feature) for feature in features],
            "nearby_stations": [catalog_row(feature) for feature in results] if coordinator.moving else [],
            "tracked_count": len(results),
            "closest_available": catalog_row(free[0]) if free else None,
            "lowest_energy_component": catalog_row(cheapest_component) if cheapest_component else None,
            "lowest_estimated_cost": catalog_row(cheapest_estimate) if cheapest_estimate else None,
        }


class LastRefresh(CoordinatorEntity, SensorEntity):
    """Timestamp of the last successful availability refresh."""

    _attr_has_entity_name = True
    _attr_name = "Last successful refresh"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = entry.entry_id + "_refresh_time"
        self._attr_device_info = hub_info(entry)

    @property
    def available(self) -> bool:
        return self.coordinator.last_refresh is not None

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.last_refresh


class Diagnostics(CoordinatorEntity, SensorEntity):
    """Optional availability and tariff diagnostics, including failed polls."""

    _attr_has_entity_name = True
    _attr_name = "Consecutive update errors"
    _attr_icon = "mdi:alert-circle-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = entry.entry_id + "_errors"
        self._attr_device_info = hub_info(entry)

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> int:
        return self.coordinator.consecutive_errors

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        coordinator = self.coordinator
        cache = coordinator.tariff_cache
        return {
            "last_error": coordinator.last_error,
            "tariffs_enabled": cache is not None,
            "tariffs_updated": cache.updated if cache else None,
            "tariff_error": cache.error if cache else None,
        }
