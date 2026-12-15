"""مسیریابی نقطهٔ ورود: پیش‌فرض رابط PySide6 و --legacy-2d به رابط قدیمی.

این آزمون‌ها بدون tkinter و بدون PySide6 اجرا می‌شوند: مقصد اجرا با جایگزین‌های ثبت‌شده سنجیده می‌شود.
"""

import sys
import types
import unittest
from unittest import mock

import structpin.app as app_module


class RoutingTest(unittest.TestCase):

    def test_default_route_launches_the_gui_and_not_the_legacy_window(self):
        calls = {"gui": 0, "legacy": 0}

        def fake_gui(argv=None):
            calls["gui"] += 1
            return 0

        fake_legacy = types.ModuleType("structpin.ui.main_window")
        fake_legacy.main = lambda: calls.__setitem__("legacy", calls["legacy"] + 1)
        with mock.patch("structpin.gui.app.run", fake_gui), \
                mock.patch.dict(sys.modules, {"structpin.ui.main_window": fake_legacy}), \
                self.assertRaises(SystemExit) as exit_info:
            app_module.main([])
        self.assertEqual(exit_info.exception.code, 0)
        self.assertEqual(calls, {"gui": 1, "legacy": 0})

    def test_legacy_flag_routes_to_the_tk_window_only(self):
        calls = {"gui": 0, "legacy": 0}
        fake_legacy = types.ModuleType("structpin.ui.main_window")
        fake_legacy.main = lambda: calls.__setitem__("legacy", calls["legacy"] + 1)
        with mock.patch("structpin.gui.app.run", lambda argv=None: calls.__setitem__("gui", calls["gui"] + 1)), \
                mock.patch.dict(sys.modules, {"structpin.ui.main_window": fake_legacy}):
            app_module.main(["--legacy-2d"])
        self.assertEqual(calls, {"gui": 0, "legacy": 1})

    def test_app_import_has_no_side_effects_without_tkinter(self):
        self.assertTrue(callable(app_module.main))


if __name__ == "__main__":
    unittest.main()
