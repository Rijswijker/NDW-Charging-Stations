"""Coordinate station discovery, stable identities and optional tariff enrichment."""

from copy import deepcopy
from datetime import timedelta
import logging
from typing import Any

from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import fetch
from .const import DOMAIN
from .matching import distance, reconcile
from .profiles import merge_preview_selection, ranked, resolve_location, select_fixed
from .tariff_model import enrich_tariffs
from .tariffs import get_cache

LOGGER = logging.getLogger(__name__)


class NDWCoordinator(DataUpdateCoordinator):
    """Poll one search area and keep fixed station identities between restarts."""

    def __init__(self, hass, entry) -> None:
        self.settings = {**entry.data, **entry.options}
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=self.settings["interval"]),
        )
        self.entry = entry
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.records: dict[str, dict] = {}
        self.last_refresh = None
        self.consecutive_errors = 0
        self.last_error = None
        self.moving = self.settings.get("source_type") == "device_tracker"
        self.tariff_cache = (
            get_cache(hass) if self.settings.get("tariffs_enabled", False) else None
        )

    async def _async_setup(self) -> None:
        """Load persisted identities only for fixed-location hubs."""
        if self.moving:
            return
        try:
            saved = await self.store.async_load()
        except (ValueError, OSError, TypeError) as err:
            # Never silently replace existing identities after a storage error.
            raise UpdateFailed("Station identity storage could not be loaded") from err

        if saved is not None and (
            not isinstance(saved, dict) or not isinstance(saved.get("records"), dict)
        ):
            raise UpdateFailed("Invalid station identity storage")
        self.records = (
            saved["records"] if saved else deepcopy(self.entry.data.get("records", {}))
        )
        selection = self.entry.options.get("selected")
        self.revision = self.entry.options.get("revision")
        self.needs_save = not saved or saved.get("revision") != self.revision
        if self.needs_save:
            if selection is not None:
                selection = merge_preview_selection(
                    self.records, selection, self.entry.options.get("preview_records", {})
                )
                for uid, record in self.records.items():
                    record["selected"] = uid in selection
                    record["excluded"] = uid not in selection
            if self.entry.options.get("reset_exclusions"):
                for record in self.records.values():
                    record["excluded"] = False

    def _enrich_tariffs(self, features: dict[str, dict]) -> None:
        """Attach cached pricing without making availability depend on tariffs."""
        cache = self.tariff_cache
        if cache is None:
            return
        cache.schedule()
        for feature in features.values():
            try:
                enrich_tariffs(
                    feature, cache.index, self.settings.get("estimate_energy_kwh", 20)
                )
            except (ValueError, TypeError, ArithmeticError, AttributeError):
                feature["tariff_status"] = "invalid"
                continue
            feature["tariffs_updated"] = cache.updated
            if not cache.updated:
                status = "pending_or_unavailable"
            elif cache.error:
                status = "stale"
            elif not feature.get("tariffs"):
                status = "not_found"
            elif not any(tariff["is_current"] for tariff in feature["tariffs"]):
                status = "not_current"
            else:
                status = "available"
            feature["tariff_status"] = status

    async def _fixed_results(
        self, features: dict[str, dict], center: tuple[float, float]
    ) -> dict[str, dict]:
        """Reconcile fixed stations and persist only changed identity records."""
        before = deepcopy(self.records)
        live = reconcile(self.records, features, False)
        automatic = self.settings.get("automatic", False)
        if automatic:
            lat, lon = center
            for uid, record in self.records.items():
                position = live.get(uid, {}).get("coordinates", record["coordinates"])
                if distance([lon, lat], position) > self.settings["radius"]:
                    record["selected"] = False
        select_fixed(self.records, live, automatic, self.settings.get("maximum_stations", 0))
        if before != self.records or self.needs_save:
            await self.store.async_save({"records": self.records, "revision": self.revision})
            self.needs_save = False
        return live

    async def _async_update_data(self) -> dict[str, Any]:
        """Refresh availability once per hub; never log a private bounding box."""
        try:
            center = resolve_location(self.hass, self.settings)
            features = await fetch(self.hass, self.settings, center)
            self._enrich_tariffs(features)
            if self.moving:
                live = ranked(features, self.settings.get("maximum_stations", 0))
            else:
                live = await self._fixed_results(features, center)
        except Exception as err:
            self.consecutive_errors += 1
            self.last_error = type(err).__name__
            raise UpdateFailed(f"Charging data update failed ({self.last_error})") from None
        self.last_refresh = dt_util.utcnow()
        self.consecutive_errors = 0
        self.last_error = None
        return {"features": features, "live": live}
