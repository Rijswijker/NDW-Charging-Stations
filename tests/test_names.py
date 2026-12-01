"""Verify native entity names and persistent unique IDs with API doubles."""
import importlib
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).parents[1] / 'custom_components/public_ev_charging_nl'


class NamingTests(unittest.TestCase):
    def test_device_relative_names_and_identity(self):
        class CoordinatorEntity:
            def __init__(self, coordinator):
                self.coordinator = coordinator

        package = ModuleType('_ndw_name_test')
        package.__path__ = [str(ROOT)]
        sensor = ModuleType('homeassistant.components.sensor')
        sensor.SensorEntity = type('SensorEntity', (), {})
        sensor.SensorDeviceClass = SimpleNamespace(TIMESTAMP='timestamp')
        button = ModuleType('homeassistant.components.button')
        button.ButtonEntity = type('ButtonEntity', (), {})
        coordinator = ModuleType('homeassistant.helpers.update_coordinator')
        coordinator.CoordinatorEntity = CoordinatorEntity
        helpers = ModuleType('homeassistant.helpers')
        helpers.entity_registry = SimpleNamespace()
        registry = ModuleType('homeassistant.helpers.device_registry')
        registry.DeviceInfo = dict
        const = ModuleType('homeassistant.const')
        const.EntityCategory = SimpleNamespace(DIAGNOSTIC='diagnostic')
        modules = {'_ndw_name_test': package,
                   'homeassistant.const': const,
                   'homeassistant.components.sensor': sensor,
                   'homeassistant.components.button': button,
                   'homeassistant.helpers.update_coordinator': coordinator,
                   'homeassistant.helpers': helpers,
                   'homeassistant.helpers.device_registry': registry}
        with patch.dict(sys.modules, modules):
            s = importlib.import_module('_ndw_name_test.sensor')
            b = importlib.import_module('_ndw_name_test.button')
            entry = SimpleNamespace(entry_id='entry1', title='Public EV Charging NL')
            c = SimpleNamespace(entry=entry, hub_device_id='hub', records={
                'station1': {'uid': 'station1', 'name': 'Example street 1'}},
                last_refresh='successful polling time')
            for entity, name, uid in [
                (s.Station(c, 'station1'), 'Availability', 'station1'),
                (s.Catalog(c, entry), 'Stations', 'entry1_catalog'),
                (s.LastRefresh(c, entry), 'Last successful refresh', 'entry1_refresh_time'),
                (b.Refresh(c, entry), 'Refresh', 'entry1_refresh'),
            ]:
                self.assertTrue(entity._attr_has_entity_name)
                self.assertEqual(entity._attr_name, name)
                self.assertEqual(entity._attr_unique_id, uid)
            self.assertEqual(s.LastRefresh(c, entry).native_value, c.last_refresh)
