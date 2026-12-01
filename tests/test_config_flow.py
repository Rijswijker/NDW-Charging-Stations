"""Exercise location selection against a read-only framework source property."""

import ast
from pathlib import Path
import unittest
from unittest.mock import AsyncMock


class ReadOnlyFlow:
    """Minimal stand-in for the framework's flow source contract."""

    @property
    def source(self):
        return "user"


class LocationSourceTests(unittest.IsolatedAsyncioTestCase):
    """Prevent regressions when transitioning to location settings."""

    def make_flow(self, class_name, step_name):
        path = Path(__file__).parents[1] / "custom_components/public_ev_charging_nl/config_flow.py"
        tree = ast.parse(path.read_text())
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
        step = next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == step_name)
        namespace = {}
        exec(compile(ast.Module(body=[step], type_ignores=[]), str(path), "exec"), namespace)
        flow = type("TestFlow", (ReadOnlyFlow,), {step_name: namespace[step_name]})()
        flow.async_step_settings = AsyncMock(return_value="settings")
        return flow

    async def test_initial_location_selection(self):
        for source in ("zone", "device_tracker", "coordinates"):
            with self.subTest(source=source):
                flow = self.make_flow("NDWConfigFlow", "async_step_user")
                self.assertEqual(await flow.async_step_user({"source_type": source}), "settings")
                self.assertEqual(flow.location_source, source)
                self.assertEqual(flow.source, "user")
                flow.async_step_settings.assert_awaited_once()

    async def test_options_location_selection(self):
        from types import SimpleNamespace

        for source in ("zone", "device_tracker", "coordinates"):
            with self.subTest(source=source):
                flow = self.make_flow("NDWOptionsFlow", "async_step_init")
                flow.config_entry = SimpleNamespace(data={"source_type": source}, options={})
                self.assertEqual(await flow.async_step_init({"source_type": source}), "settings")
                self.assertEqual(flow.location_source, source)
                self.assertEqual(flow.source, "user")
                flow.async_step_settings.assert_awaited_once()
