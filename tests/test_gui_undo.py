"""واگرد/بازگرد در رابط PySide6 (offscreen): کنش واقعی پنجره، منوی ویرایش، و ریست تاریخچه با پروژهٔ جدید."""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication, QMessageBox
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

if HAVE_QT:
    APP = QApplication.instance() or QApplication([])
    from structpin.gui.main_window import MainWindow


@unittest.skipUnless(HAVE_QT, "PySide6 غیرقابل بارگذاری است")
class UndoGuiTest(unittest.TestCase):

    def setUp(self):
        self.w = MainWindow()
        self.w.resize(1360, 820)
        self.w.show()
        self.w.add_material("S", 200e9, 0.3, 0.0, 0.0)
        self.w.add_section("S1", 0.01, 1e-4, 1e-4, 2e-4)
        # خط مبنا: مصالح و مقطع ویرایش‌های ساخت پروژه‌اند؛ تاریخچه از این وضعیت شروع می‌شود
        self.w._reset_history()
        APP.processEvents()

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        APP.processEvents()

    def test_undo_action_is_disabled_on_a_fresh_project_and_enabled_after_an_edit(self):
        self.assertFalse(self.w.undo_action.isEnabled())
        self.w.add_node_at(0.0, 0.0, 0.0)
        APP.processEvents()
        self.assertTrue(self.w.undo_action.isEnabled())
        self.assertFalse(self.w.redo_action.isEnabled())

    def test_undo_removes_the_added_node_and_redo_restores_it(self):
        self.w.add_node_at(0.0, 0.0, 0.0)
        self.assertIn("N1", self.w.project.nodes)
        self.w.undo_edit()
        APP.processEvents()
        self.assertNotIn("N1", self.w.project.nodes)
        self.assertTrue(self.w.redo_action.isEnabled())
        self.w.redo_edit()
        APP.processEvents()
        self.assertIn("N1", self.w.project.nodes)

    def test_undo_after_an_analysed_edit_brings_the_verified_result_back(self):
        self.w.add_node_at(0.0, 0.0, 0.0)
        self.w.add_node_at(3.0, 0.0, 0.0)
        self.w._on_member_node("N1")
        self.w._on_member_node("N2")
        self.w.apply_restraint("N1", {"ux": True, "uy": True, "uz": True, "rx": True, "ry": True, "rz": True})
        self.w.load_panel.addCase.emit("LC1")
        self.w._add_nodal("LC1", "N2", {"fx": 0.0, "fy": 0.0, "fz": -1000.0, "mx": 0.0, "my": 0.0, "mz": 0.0})
        self.w.analyze()
        self.assertEqual(self.w.project.result_status("LC1"), "verified")
        self.w.apply_node("N2", 3.5, 0.0, 0.0)
        APP.processEvents()
        self.assertEqual(self.w.project.result_status("LC1"), "stale")
        self.w.undo_edit()
        APP.processEvents()
        self.assertEqual(self.w.project.result_status("LC1"), "verified")

    def test_new_project_starts_a_fresh_history(self):
        self.w.add_node_at(0.0, 0.0, 0.0)
        self.assertTrue(self.w.history.can_undo)
        with mock.patch("structpin.gui.main_window.QMessageBox.question", return_value=QMessageBox.Yes):
            self.w.new_project()
        APP.processEvents()
        self.assertFalse(self.w.history.can_undo)
        self.assertFalse(self.w.undo_action.isEnabled())

    def test_edit_menu_shortcuts_are_bound_to_undo_and_redo(self):
        self.assertEqual(self.w.undo_action.shortcut().toString(), "Ctrl+Z")
        self.assertIn("Ctrl+Y", [s.toString() for s in self.w.redo_action.shortcuts()])

    def test_undo_with_nothing_to_undo_changes_nothing(self):
        before = self.w.project.digest()
        self.w.undo_edit()
        self.assertEqual(self.w.project.digest(), before)


if __name__ == "__main__":
    unittest.main()
