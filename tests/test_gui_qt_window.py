"""آزمون‌های رابط PySide6 با پلتفرم offscreen.

اجرا: QT_QPA_PLATFORM=offscreen با پایتون دارای PySide6. بدون PySide6 کل ماژول با پیام مشخص رد می‌شود.
این آزمون‌ها مسیر واقعی کنش‌ها (کلیک، ساخت مدل، تحلیل، ذخیره/بازخوانی) را از طریق همان متدهای پنجره می‌آزمایند.
رنگ پیکسل‌های صفحه خوانده می‌شود تا ترسیم واقعی تأیید شود؛ ظاهر بصری (زیبایی، خوانایی) بررسی نشده است.
"""

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:          # pragma: no cover - environment without PySide6
    HAVE_QT = False

from structpin import viewport3d as vp

if HAVE_QT:
    from structpin.gui import scene
    from structpin.gui.main_window import MainWindow
    from structpin.gui.viewport import MODE_ADD_MEMBER, MODE_ADD_NODE

    APP = QApplication.instance() or QApplication([])


@unittest.skipUnless(HAVE_QT, "PySide6 غیرقابل بارگذاری است (اجرا با پایتون venv_gui)")
class QtWindowTest(unittest.TestCase):

    def setUp(self):
        self.window = MainWindow()
        self.window.resize(1200, 800)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.dirty = False
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()

    # ---------- کمک‌ها ----------

    def _cantilever_via_ui(self):
        w = self.window
        w.add_material("S", 200e9, 0.3, 0.0, 0.0)
        w.add_section("S1", 0.01, 1e-4, 1e-4, 2e-4)
        w.add_node_at(0.0, 0.0, 0.0)
        w.add_node_at(3.0, 0.0, 0.0)
        w._on_member_node("N1")
        w._on_member_node("N2")
        w.apply_restraint("N1", {"ux": True, "uy": True, "uz": True, "rx": True, "ry": True, "rz": True})
        w.load_panel.addCase.emit("LC1")
        w._add_nodal("LC1", "N2", {"fx": 0.0, "fy": 0.0, "fz": -1000.0, "mx": 0.0, "my": 0.0, "mz": 0.0})
        w.refresh_all()
        w.viewport.fit_view()
        return w

    def _node_pixel(self, node_id):
        return self.window.viewport._node_screen()[node_id]

    # ---------- ساخت و تحلیل از رابط ----------

    def test_window_starts_with_empty_model_and_no_crash(self):
        self.assertEqual(self.window.project.nodes, {})
        self.assertIsNone(self.window.viewport._scene)
        self.assertIn("گره: 0", self.window.summary_label.text())

    def test_model_built_through_ui_is_identical_to_service_model(self):
        w = self._cantilever_via_ui()
        self.assertEqual(sorted(w.project.nodes), ["N1", "N2"])
        self.assertEqual(w.project.members["M1"]["material"], "S")
        self.assertEqual(w.project.restraints["N1"], (True,) * 6)
        self.assertEqual(w.project.cases["LC1"]["nodal"][0][3], -1000.0)

    def test_analysis_from_ui_fills_results_tables_with_verified_numbers(self):
        w = self._cantilever_via_ui()
        with mock.patch("structpin.gui.main_window.QMessageBox.warning") as warn:
            w.analyze()
            warn.assert_not_called()
        self.assertEqual(w.project.result_status("LC1"), "verified")
        self.assertEqual(w.results_panel.disp.rowCount(), 2)
        self.assertEqual(w.results_panel.reac.rowCount(), 1)
        uz = w.project.verified_result("LC1")["displacements"]["N2"][2]
        self.assertAlmostEqual(uz, -1000.0 * 27 / (3 * 200e9 * 1e-4), places=12)
        self.assertIn("معتبر", w.results_panel.status.text())

    def test_refused_analysis_shows_actionable_message_and_changes_nothing(self):
        w = self._cantilever_via_ui()
        w.apply_restraint("N1", {})                     # remove supports
        with mock.patch("structpin.gui.main_window.QMessageBox.warning") as warn:
            w.analyze()
            self.assertTrue(warn.called)
        self.assertEqual(w.project.results, {})
        self.assertGreater(w.issue_list.count(), 0)

    # ---------- نمایش تغییرشکل و قدیمی‌بودن ----------

    def test_deformed_display_uses_only_verified_results(self):
        w = self._cantilever_via_ui()
        w.analyze()
        w.results_panel.target.setCurrentIndex(w.results_panel.target.findData("LC1"))
        w.results_panel.show_deformed.setChecked(True)
        w.results_panel.scale.setValue(500.0)
        APP.processEvents()
        self.assertEqual(w.viewport._scene.deformed_for, "LC1")
        self.assertEqual(w.viewport._scene.scale, 500.0)

    def test_editing_model_makes_results_stale_and_clears_deformed_display(self):
        w = self._cantilever_via_ui()
        w.analyze()
        w.results_panel.target.setCurrentIndex(w.results_panel.target.findData("LC1"))
        w.results_panel.show_deformed.setChecked(True)
        APP.processEvents()
        w.apply_node("N2", 3.5, 0.0, 0.0)
        APP.processEvents()
        self.assertEqual(w.project.result_status("LC1"), "stale")
        self.assertFalse(w.results_panel.show_deformed.isChecked())
        self.assertIsNone(w.viewport._scene.deformed_for)
        self.assertIn("قدیمی", w.results_panel.status.text())
        self.assertIn("stale", w.statusBar().currentMessage())
        self.assertEqual(w.results_panel.disp.rowCount(), 0)     # no numbers from the stale result

    # ---------- انتخاب، ترسیم، و کلیک‌های واقعی ----------

    def test_mouse_click_selects_the_node_under_the_cursor(self):
        w = self._cantilever_via_ui()
        x, y = self._node_pixel("N2")
        QTest.mouseClick(w.viewport, Qt.LeftButton, Qt.NoModifier, QPoint(int(x), int(y)))
        APP.processEvents()
        self.assertEqual(w.viewport.selected_node, "N2")
        self.assertIn("N2", w.property_panel.title.text())

    def test_mouse_click_on_empty_space_clears_selection(self):
        w = self._cantilever_via_ui()
        w.viewport.select("N2", None)
        QTest.mouseClick(w.viewport, Qt.LeftButton, Qt.NoModifier, QPoint(5, 5))
        APP.processEvents()
        self.assertIsNone(w.viewport.selected_node)

    def test_add_node_mode_places_a_node_on_the_level_plane(self):
        w = self.window
        w.add_level_for_test = w.project.add_level("L0", 0.0)
        w.project.add_material("S", 200e9, 0.3)
        w.refresh_all()
        w.viewport.fit_view()
        w.set_mode(MODE_ADD_NODE)
        QTest.mouseClick(w.viewport, Qt.LeftButton, Qt.NoModifier, QPoint(420, 330))
        APP.processEvents()
        self.assertEqual(len(w.project.nodes), 1)
        (nid, (x, y, z)), = w.project.nodes.items()
        self.assertAlmostEqual(z, 0.0, places=9)
        sx, sy = vp.project((x, y, z), w.viewport.camera(), w.viewport.width(), w.viewport.height(),
                            w.viewport.pixels_per_unit())
        self.assertAlmostEqual(sx, 420, delta=0.5)
        self.assertAlmostEqual(sy, 330, delta=0.5)

    def test_add_member_mode_requires_two_distinct_nodes(self):
        w = self._cantilever_via_ui()
        w.set_mode(MODE_ADD_MEMBER)
        w._on_member_node("N1")
        w._on_member_node("N1")                       # same node: refused, no member created
        self.assertEqual(set(w.project.members), {"M1"})
        w.set_mode("select")

    def test_viewport_paints_the_member_in_its_projected_pixels(self):
        w = self._cantilever_via_ui()
        image = w.viewport.grab().toImage()
        self.assertFalse(image.isNull())
        (ax, ay), (bx, by) = self._node_pixel("N1"), self._node_pixel("N2")
        mx, my = int((ax + bx) / 2), int((ay + by) / 2)
        member_colour = image.pixelColor(mx, my)
        background = image.pixelColor(5, 5)
        self.assertNotEqual(member_colour, background)
        self.assertTrue(member_colour.red() < 160 or member_colour.green() < 160 or member_colour.blue() < 160)

    # ---------- ویرایش، حذف، خطا ----------

    def test_invalid_material_is_refused_without_changing_the_model(self):
        w = self.window
        with mock.patch("structpin.gui.main_window.QMessageBox.warning") as warn:
            w.add_material("BAD", -5.0, 0.3, 0.0, 0.0)
            self.assertTrue(warn.called)
        self.assertEqual(w.project.materials, {})
        self.assertFalse(w.dirty)

    def test_delete_refuses_used_node_until_user_confirms_cascade(self):
        w = self._cantilever_via_ui()
        with mock.patch("structpin.gui.main_window.QMessageBox.question") as question:
            question.return_value = 0           # QMessageBox.No
            w._delete_entity("node", "N2")
            self.assertTrue(question.called)
        self.assertIn("N2", w.project.nodes)
        with mock.patch("structpin.gui.main_window.QMessageBox.question") as question:
            from PySide6.QtWidgets import QMessageBox
            question.return_value = QMessageBox.Yes
            w._delete_entity("node", "N2")
        self.assertNotIn("N2", w.project.nodes)
        self.assertNotIn("M1", w.project.members)

    def test_combination_text_is_parsed_and_invalid_text_is_reported(self):
        w = self._cantilever_via_ui()
        w._add_combination("C1", "LC1=1.5")
        self.assertEqual(w.project.combinations["C1"], [["LC1", 1.5]])
        with mock.patch("structpin.gui.main_window.QMessageBox.warning") as warn:
            w._add_combination("C2", "LC1=abc")
            self.assertTrue(warn.called)
        self.assertNotIn("C2", w.project.combinations)

    # ---------- ذخیره، بازخوانی، گزارش ----------

    def test_save_then_open_restores_model_and_verified_results(self):
        w = self._cantilever_via_ui()
        w.analyze()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "p.spj.json")
            with mock.patch("structpin.gui.main_window.QFileDialog.getSaveFileName", return_value=(path, "")):
                self.assertTrue(w.save_project_as())
            with mock.patch("structpin.gui.main_window.QFileDialog.getOpenFileName", return_value=(path, "")):
                w.dirty = False
                w.open_project()
            self.assertEqual(w.project.result_status("LC1"), "verified")
            self.assertEqual(w.path, path)

    def test_report_file_contains_verified_numbers_and_no_code_claim(self):
        w = self._cantilever_via_ui()
        w.analyze()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "r.md")
            with mock.patch("structpin.gui.main_window.QFileDialog.getSaveFileName", return_value=(path, "")):
                w.save_report()
            text = open(path, encoding="utf-8").read()
        self.assertIn("LC1", text)
        self.assertIn("NOT_VERIFIABLE", text)
        self.assertIn("تغییرمکان گره‌ها", text)


@unittest.skipUnless(HAVE_QT, "PySide6 غیرقابل بارگذاری است")
class PanelWiringTest(unittest.TestCase):
    """پنل‌ها باید از طریق سیگنال‌های واقعی به سرویس وصل باشند، نه فقط در تست مستقیم."""

    def setUp(self):
        self.window = MainWindow()
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.dirty = False
        self.window.close()
        APP.processEvents()

    def test_model_panel_signals_create_material_and_section(self):
        self.window.model_panel.addMaterial.emit("MAT9", 210e9, 0.3, 0.0, 0.0)
        self.window.model_panel.addSection.emit("SEC9", 0.01, 1e-4, 1e-4, 2e-4)
        self.assertIn("MAT9", self.window.project.materials)
        self.assertIn("SEC9", self.window.project.sections)

    def test_load_panel_signals_create_case_udl_and_combination(self):
        w = self.window
        w.add_material("S", 200e9, 0.3, 0.0, 0.0)
        w.add_section("S1", 0.01, 1e-4, 1e-4, 2e-4)
        w.add_node_at(0.0, 0.0, 0.0)
        w.add_node_at(3.0, 0.0, 0.0)
        w._on_member_node("N1")
        w._on_member_node("N2")
        w.load_panel.addCase.emit("LC7")
        w.load_panel.addUdl.emit("LC7", "M1", 0.0, 0.0, -150.0)
        self.assertEqual(w.project.cases["LC7"]["udl"], [["M1", 0.0, 0.0, -150.0]])
        w.combo_panel.addCombination.emit("CX", "LC7=1.35")
        self.assertEqual(w.project.combinations["CX"], [["LC7", 1.35]])

    def test_invalid_panel_input_is_reported_not_applied(self):
        w = self.window
        with mock.patch("structpin.gui.main_window.QMessageBox.warning") as warn:
            w.combo_panel.addCombination.emit("CBAD", "NOPE=1.0")
            self.assertTrue(warn.called)
        self.assertNotIn("CBAD", w.project.combinations)


@unittest.skipUnless(HAVE_QT, "PySide6 غیرقابل بارگذاری است")
class EntryIntegrationTest(unittest.TestCase):

    def test_gui_entry_builds_the_real_main_window(self):
        from structpin.gui.main_window import MainWindow as M
        window = M()
        try:
            self.assertEqual(window.windowTitle().split(" ")[0], "STRUCTPIN")
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
