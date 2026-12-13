"""آزمون‌های نمودار برش و لنگر در رابط PySide6 (offscreen). بدون PySide6 کل ماژول رد می‌شود."""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

if HAVE_QT:
    APP = QApplication.instance() or QApplication([])
    from structpin.gui.main_window import MainWindow


@unittest.skipUnless(HAVE_QT, "PySide6 غیرقابل بارگذاری است")
class DiagramGuiTest(unittest.TestCase):

    def setUp(self):
        self.w = MainWindow()
        self.w.resize(1360, 820)
        self.w.show()
        self.w.add_material("S", 200e9, 0.3, 0.0, 0.0)
        self.w.add_section("S1", 0.01, 1e-4, 1e-4, 2e-4)
        self.w.add_node_at(0.0, 0.0, 0.0)
        self.w.add_node_at(3.0, 0.0, 0.0)
        self.w._on_member_node("N1")
        self.w._on_member_node("N2")
        self.w.apply_restraint("N1", {"ux": True, "uy": True, "uz": True, "rx": True, "ry": True, "rz": True})
        self.w.load_panel.addCase.emit("LC1")
        self.w._add_nodal("LC1", "N2", {"fx": 0.0, "fy": 0.0, "fz": -1000.0, "mx": 0.0, "my": 0.0, "mz": 0.0})
        self.w.analyze()
        rp = self.w.results_panel
        rp.target.setCurrentIndex(rp.target.findData("LC1"))
        APP.processEvents()

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        APP.processEvents()

    def _show(self, **kw):
        rp = self.w.results_panel
        if "plane" in kw:
            rp.diag_plane.setCurrentIndex(rp.diag_plane.findData(kw["plane"]))
        if "quantity" in kw:
            rp.diag_quantity.setCurrentIndex(rp.diag_quantity.findData(kw["quantity"]))
        if "member" in kw:
            rp.diag_member.setCurrentIndex(rp.diag_member.findData(kw["member"]))
        rp.diag_show.setChecked(True)
        APP.processEvents()

    def test_cantilever_moment_diagram_is_drawn_with_governing_value_in_nm(self):
        self._show(plane="xz", quantity="M")
        items = self.w.viewport.diagrams()
        self.assertEqual(len(items), 1)
        self.assertIn("3000", items[0]["label"])
        info = self.w.results_panel.diag_info.text()
        self.assertIn("N·m", info)
        self.assertIn("عند x", info)

    def test_shear_diagram_reports_constant_tip_reaction(self):
        self._show(plane="xz", quantity="V")
        item = self.w.viewport.diagrams()[0]
        self.assertIn("1000", item["label"])
        self.assertIn("N", item["label"])

    def test_diagram_hidden_and_explained_for_stale_result(self):
        self._show(plane="xz", quantity="M")
        self.w.apply_node("N2", 3.5, 0.0, 0.0)
        APP.processEvents()
        self.assertEqual(self.w.viewport.diagrams(), [])
        self.assertIn("قدیمی", self.w.results_panel.diag_info.text())

    def test_member_selection_limits_diagrams_to_one_member(self):
        self.w.add_node_at(3.0, 2.0, 0.0)                # N3 chained to N2 (not a duplicate pair)
        self.w._on_member_node("N2")
        self.w._on_member_node("N3")
        self.w.analyze()                      # model changed: result must be recomputed before diagrams show
        self._show(plane="xz", quantity="M", member="M1")
        self.assertEqual([d["member"] for d in self.w.viewport.diagrams()], ["M1"])

    def test_scale_multiplier_scales_drawn_points_linearly(self):
        self._show(plane="xz", quantity="M")
        base = self.w.viewport.diagrams()[0]["points"][3]
        self.w.results_panel.diag_mult.setValue(2.0)
        APP.processEvents()
        doubled = self.w.viewport.diagrams()[0]["points"][3]
        self.assertAlmostEqual(doubled[2] / base[2], 2.0, places=9)

    def test_point_load_from_panel_creates_discontinuous_shear_diagram(self):
        lp = self.w.load_panel
        lp.point_member.setCurrentIndex(lp.point_member.findText("M1"))
        lp.point_a.setValue(1.5)
        lp.point["pz"].setValue(-500.0)
        lp._on_add_point()
        APP.processEvents()
        self.assertIn("M1", self.w.project.members)
        self.assertEqual(self.w.project.cases["LC1"]["points"][0], ["M1", 1.5, 0.0, 0.0, -500.0])
        self.w.analyze()
        self._show(plane="xz", quantity="V")
        item = self.w.viewport.diagrams()[0]
        self.assertEqual(item["member"], "M1")

    def test_diagram_is_never_drawn_for_failed_result(self):
        self.w.project.results["LC1"] = {"fingerprint": self.w.project.digest(), "kind": "case", "failed": "boom"}
        self.w.refresh_all()
        self._show(plane="xz", quantity="M")
        self.assertEqual(self.w.viewport.diagrams(), [])
        self.assertIn("ناموفق", self.w.results_panel.diag_info.text())

    def test_diagrams_off_by_default_and_toggle_clears_them(self):
        self.assertEqual(self.w.viewport.diagrams(), [])
        self._show(plane="xz", quantity="M")
        self.assertTrue(self.w.viewport.diagrams())
        self.w.results_panel.diag_show.setChecked(False)
        APP.processEvents()
        self.assertEqual(self.w.viewport.diagrams(), [])


if __name__ == "__main__":
    unittest.main()
