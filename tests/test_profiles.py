"""Regression tests for fixed and mobile search profiles."""

import importlib
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest

ROOT = Path(__file__).parents[1] / "custom_components/public_ev_charging_nl"
package = ModuleType("_ev_profile_tests")
package.__path__ = [str(ROOT)]
sys.modules[package.__name__] = package
profiles = importlib.import_module(f"{package.__name__}.profiles")
matching = importlib.import_module(f"{package.__name__}.matching")


def station(station_id, distance_m=10, selected=False, excluded=False):
    return {
        "uid": station_id,
        "ndw_id": station_id,
        "address": "Example Street 1",
        "coordinates": [5.0, 52.0],
        "distance_m": distance_m,
        "selected": selected,
        "excluded": excluded,
        "previous_ndw_ids": [],
    }


class LocationTests(unittest.TestCase):
    def test_existing_coordinates_configuration(self):
        self.assertEqual(profiles.resolve_location(None, {"latitude": 52, "longitude": 5}), (52, 5))

    def test_zone_location(self):
        hass = SimpleNamespace(states={"zone.example": SimpleNamespace(
            state="0", attributes={"latitude": 52, "longitude": 5}
        )})
        self.assertEqual(profiles.resolve_location(hass, {
            "source_type": "zone", "source_entity": "zone.example"
        }), (52, 5))

    def test_tracker_movement(self):
        tracker = SimpleNamespace(state="not_home", attributes={"latitude": 52, "longitude": 5})
        hass = SimpleNamespace(states={"device_tracker.car": tracker})
        settings = {"source_type": "device_tracker", "source_entity": "device_tracker.car"}
        self.assertEqual(profiles.resolve_location(hass, settings), (52, 5))
        tracker.attributes["longitude"] = 5.1
        self.assertEqual(profiles.resolve_location(hass, settings), (52, 5.1))

    def test_tracker_unavailable_never_falls_back_to_home(self):
        hass = SimpleNamespace(states={"device_tracker.car": SimpleNamespace(
            state="unavailable", attributes={"latitude": 52, "longitude": 5}
        )})
        with self.assertRaises(ValueError):
            profiles.resolve_location(hass, {
                "source_type": "device_tracker", "source_entity": "device_tracker.car",
                "latitude": 51, "longitude": 4,
            })

    def test_missing_and_invalid_coordinates(self):
        for lat, lon in [(None, 5), (True, 5), (91, 5), (52, float("nan"))]:
            with self.subTest(lat=lat, lon=lon), self.assertRaises(ValueError):
                profiles.coordinates(lat, lon)

    def test_distance_and_power(self):
        feature = {"coordinates": [5.0, 52.0], "availabilities": [
            {"power_max": 11000}, {"power_max": 22000}, {"power_max": None}
        ]}
        result = profiles.enrich_location({"a": feature}, 52, 5)["a"]
        self.assertEqual(result["distance_m"], 0)
        self.assertEqual(result["max_power_kw"], 22)

    def test_nearest_limit_and_tie_break(self):
        features = {"z": station("z", 50), "b": station("b", 10), "a": station("a", 10)}
        self.assertEqual(list(profiles.ranked(features, 2)), ["a", "b"])
        self.assertEqual(len(profiles.ranked(features)), 3)

    def test_fixed_selection_preserves_existing_identity(self):
        records = {"far": station("far", 90, True), "near": station("near", 10)}
        profiles.select_fixed(records, records, True, 1)
        self.assertTrue(records["far"]["selected"])
        self.assertFalse(records["near"]["selected"])

    def test_fixed_selection_respects_exclusions_and_cap(self):
        records = {"a": station("a", 10, excluded=True), "b": station("b", 20), "c": station("c", 30)}
        profiles.select_fixed(records, records, True, 1)
        self.assertEqual([uid for uid, record in records.items() if record["selected"]], ["b"])

    def test_manual_selection_not_changed_by_cap(self):
        records = {"a": station("a", selected=True), "b": station("b", selected=True)}
        profiles.select_fixed(records, records, False, 1)
        self.assertTrue(all(record["selected"] for record in records.values()))

    def test_mobile_identity_scoped_to_hub_and_removed_from_desired_results(self):
        first = profiles.desired_entities("car", {}, {"a": {}, "b": {}}, True)
        later = profiles.desired_entities("car", {}, {"b": {}, "c": {}}, True)
        other_hub = profiles.desired_entities("other", {}, {"b": {}}, True)
        self.assertEqual(len(set(first) & set(later)), 1)
        self.assertEqual(set(first) & set(other_hub), set())
        self.assertNotIn("a", later.values())

    def test_preview_selection_preserves_concurrent_discovery(self):
        records = {"existing": station("same")}
        preview = {"preview": station("same")}
        result = profiles.merge_preview_selection(records, ["preview"], preview)
        self.assertEqual(result, {"existing"})
        self.assertEqual(len(records), 1)

    def test_preview_adds_new_selection(self):
        records = {}
        preview = {"new": station("new")}
        self.assertEqual(profiles.merge_preview_selection(records, ["new"], preview), {"new"})
        self.assertIn("new", records)


class HistoricalIdentityTests(unittest.TestCase):
    def test_previous_id_preferred_even_when_address_changes(self):
        records = {"fixed": {**station("current", selected=True), "uid": "fixed",
                             "previous_ndw_ids": ["historical"]}}
        def feature(ident, address):
            return {"ndw_id": ident, "address": address, "coordinates": [5.0, 52.0],
                    "available": 1, "cpo_id": "AAA", "last_updated": "2026-01-01"}
        live = matching.reconcile(records, {
            "historical": feature("historical", "Renamed Street 1"),
            "unknown": feature("unknown", "Example Street 1"),
        })
        self.assertEqual(live["fixed"]["ndw_id"], "historical")
