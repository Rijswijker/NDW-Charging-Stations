"""Device metadata tests with isolated Home Assistant API doubles."""
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).parents[1] / 'custom_components/public_ev_charging_nl'


def load_device(modern):
    class Info:
        __annotations__ = {'via_device_id': str} if modern else {'via_device': tuple}
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)
    package = ModuleType('_ndw_device_test')
    package.__path__ = [str(ROOT)]
    registry = ModuleType('homeassistant.helpers.device_registry')
    registry.DeviceInfo = Info
    with patch.dict(sys.modules, {'_ndw_device_test': package,
                                 'homeassistant.helpers.device_registry': registry}):
        spec = importlib.util.spec_from_file_location('_ndw_device_test.device', ROOT / 'device.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.entry = SimpleNamespace(entry_id='entry1', title='Public EV Charging NL')
        self.record = {'uid': 'permanent-uuid', 'name': 'Example street 1', 'ndw_id': 'old'}

    def test_hub_identity(self):
        m = load_device(True)
        self.assertEqual(m.hub_info(self.entry).identifiers, {('public_ev_charging_nl', 'hub_entry1')})

    def test_station_identity_survives_operator_change(self):
        m = load_device(True)
        before = m.station_info(self.entry, self.record, 'registry-hub')
        self.record['ndw_id'] = 'new'
        after = m.station_info(self.entry, self.record, 'registry-hub')
        self.assertEqual(before.identifiers, after.identifiers)
        self.assertEqual(after.identifiers, {('public_ev_charging_nl', 'permanent-uuid')})
        self.assertEqual(after.via_device_id, 'registry-hub')

    def test_legacy_hub_reference(self):
        m = load_device(False)
        self.assertEqual(m.station_info(self.entry, self.record, 'registry-hub').via_device,
                         ('public_ev_charging_nl', 'hub_entry1'))
