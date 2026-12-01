"""Test tariff scoping, prices, validity windows and conservative estimates."""

from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).parents[1] / "custom_components/public_ev_charging_nl"
spec = importlib.util.spec_from_file_location("ev_tariff_model", ROOT / "tariff_model.py")
tariffs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tariffs)


def tariff(ident="example", party="AAA", components=None, **extra):
    return {
        "country_code": "NL", "party_id": party, "id": ident, "currency": "EUR",
        "elements": [{"price_components": components or [
            {"type": "ENERGY", "price": 0.30, "vat": 21, "step_size": 100},
            {"type": "FLAT", "price": 0.25, "vat": 21, "step_size": 1},
        ]}], **extra,
    }


def feature(groups=None):
    return {"cpo_id": "AAA", "country_code": "NL", "available": 1,
            "availabilities": groups or [{"available": 1, "total": 2, "tariff_ids": ["example"]}]}


class TariffTests(unittest.TestCase):
    def test_operator_scoped_index(self):
        index = tariffs.tariff_index([tariff(), tariff(party="BBB")])
        self.assertEqual(len(index), 2)
        result = tariffs.enrich_tariffs(feature(), index, 20)
        self.assertEqual(len(result["tariffs"]), 1)
        self.assertEqual(result["tariffs"][0]["party_id"], "AAA")

    def test_wrong_operator_not_matched(self):
        result = tariffs.enrich_tariffs(feature(), tariffs.tariff_index([tariff(party="BBB")]), 20)
        self.assertEqual(result["tariffs"], [])
        self.assertIsNone(result["estimated_min_cost_eur"])

    def test_case_insensitive_tariff_reference(self):
        result = tariffs.enrich_tariffs(feature(), tariffs.tariff_index([tariff("EXAMPLE")]), 20)
        self.assertEqual(len(result["tariffs"]), 1)

    def test_energy_and_flat_fee_with_vat(self):
        result = tariffs.enrich_tariffs(feature(), tariffs.tariff_index([tariff()]), 20)
        self.assertEqual(result["min_energy_price_incl_vat_eur_kwh"], 0.363)
        self.assertEqual(result["estimated_min_cost_eur"], 7.56)
        self.assertEqual(result["estimated_min_available_cost_eur"], 7.56)

    def test_flat_only_tariff(self):
        t = tariff(components=[{"type": "FLAT", "price": 2, "vat": 21, "step_size": 1}])
        self.assertEqual(tariffs.simple_estimate(t, tariffs.tariff_components(t), 20), 2.42)

    def test_billing_step_rounds_energy_up(self):
        t = tariff(components=[{"type": "ENERGY", "price": 1, "vat": 0, "step_size": 1000}])
        self.assertEqual(tariffs.simple_estimate(t, tariffs.tariff_components(t), 1.1), 2.0)

    def test_missing_vat_is_not_assumed(self):
        t = tariff(components=[{"type": "ENERGY", "price": 0.30, "step_size": 100}])
        result = tariffs.enrich_tariffs(feature(), tariffs.tariff_index([t]), 20)
        self.assertEqual(result["min_energy_price_excl_vat_eur_kwh"], 0.30)
        self.assertIsNone(result["min_energy_price_incl_vat_eur_kwh"])
        self.assertIsNone(result["estimated_min_cost_eur"])

    def test_time_and_parking_prevent_session_estimate(self):
        for dimension in ("TIME", "PARKING_TIME"):
            with self.subTest(dimension=dimension):
                t = tariff()
                t["elements"][0]["price_components"].append({
                    "type": dimension, "price": 1, "vat": 21, "step_size": 60,
                })
                self.assertIsNone(tariffs.simple_estimate(t, tariffs.tariff_components(t), 20))

    def test_restrictions_prevent_unconditional_price(self):
        t = tariff()
        t["elements"][0]["restrictions"] = {"start_time": "18:00", "end_time": "22:00"}
        result = tariffs.enrich_tariffs(feature(), tariffs.tariff_index([t]), 20)
        self.assertIsNone(result["min_energy_price_incl_vat_eur_kwh"])
        self.assertIsNone(result["estimated_min_cost_eur"])
        self.assertEqual(len(result["tariffs"]), 1)

    def test_validity_window(self):
        t = tariff(start_date_time="2026-01-01T00:00:00Z", end_date_time="2026-02-01T00:00:00Z")
        self.assertTrue(tariffs.tariff_current(t, datetime(2026, 1, 15, tzinfo=timezone.utc)))
        self.assertFalse(tariffs.tariff_current(t, datetime(2026, 2, 1, tzinfo=timezone.utc)))

    def test_minimum_price_clause_prevents_estimate(self):
        t = tariff(min_price={"excl_vat": 5, "incl_vat": 6.05})
        self.assertIsNone(tariffs.simple_estimate(t, tariffs.tariff_components(t), 20))

    def test_occupied_connector_not_in_available_price(self):
        result = tariffs.enrich_tariffs(feature([{"available": 0, "total": 2, "tariff_ids": ["example"]}]), tariffs.tariff_index([tariff()]), 20)
        self.assertIsNone(result["min_available_energy_price_incl_vat_eur_kwh"])
        self.assertIsNone(result["estimated_min_available_cost_eur"])
        self.assertIsNotNone(result["estimated_min_cost_eur"])

    def test_duplicate_reference_tracks_available_connector(self):
        result = tariffs.enrich_tariffs(feature([
            {"available": 0, "total": 1, "tariff_ids": ["example"]},
            {"available": 1, "total": 1, "tariff_ids": ["example"]},
        ]), tariffs.tariff_index([tariff()]), 20)
        self.assertEqual(len(result["tariffs"]), 1)
        self.assertTrue(result["tariffs"][0]["has_available_connector"])

    def test_conflicting_duplicate_tariffs_not_used(self):
        with self.assertRaises(ValueError):
            tariffs.tariff_index([tariff(), tariff(currency="USD")])

    def test_empty_or_invalid_dataset_is_rejected(self):
        for payload in ([], {"unexpected": []}, [None]):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                tariffs.tariff_index(payload)

    def test_wrapped_dataset(self):
        self.assertEqual(len(tariffs.tariff_index({"data": [tariff()]})), 1)
