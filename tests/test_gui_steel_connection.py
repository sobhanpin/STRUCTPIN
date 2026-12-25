"""رابط PySide6 اتصال پیچی: ذخیره، تحلیل مکانیکی و نمایش توزیع نیرو."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

if HAVE_QT:
    APP = QApplication.instance() or QApplication([])
    from structpin.gui.main_window import MainWindow
    from structpin.services.space_project import SpaceProject


def make_project():
    project = SpaceProject("GUI steel connection")
    project.add_node("N1", 0.0, 0.0, 0.0)
    project.add_node("N2", 0.0, 0.0, 3.0)
    project.add_material("M", E=200e9, nu=0.3)
    project.add_section("S1", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    project.add_member("M1", "N1", "N2", material="M", section="S1")
    return project


CONNECTION = {
    "member_id": "M1",
    "section_id": "S1",
    "catalogue_ref": "USER_DEFINED",
    "connection_type": "bolted",
    "load_axis": "x",
    "load_sense": 1,
    "holes": (
        ("H1", -50.0, -50.0, 20.0),
        ("H2", 50.0, -50.0, 20.0),
        ("H3", -50.0, 50.0, 20.0),
        ("H4", 50.0, 50.0, 20.0),
    ),
    "dimensions": {
        "end_distance": 40.0,
        "hole_pitch": 100.0,
        "connected_thickness": 10.0,
    },
    "source_label": "ورودی کاربر",
}


@unittest.skipUnless(HAVE_QT, "PySide6 غیرقابل بارگذاری است")
class SteelConnectionGuiTest(unittest.TestCase):

    def setUp(self):
        self.window = MainWindow(project=make_project())
        self.panel = self.window.steel_connection_panel

    def tearDown(self):
        self.window.dirty = False
        self.window.close()

    def test_connection_panel_saves_and_analyzes_bolt_group(self):
        self.window._save_steel_connection("K1", CONNECTION)
        self.assertIn("K1", self.window.project.steel_connections)
        from structpin.design.steel.connection_geometry import geometry_from_dict
        geometry = geometry_from_dict(self.window.project.steel_connections["K1"])
        self.assertAlmostEqual(geometry.holes[0].x.value_m, -0.05)
        dimensions = dict(geometry.dimensions)
        self.assertAlmostEqual(dimensions["end_distance"].value_m, 0.04)
        self.assertIn("-50", self.panel.holes.toPlainText())
        self.assertIn("20", self.panel.holes.toPlainText())
        self.assertIn("40", self.panel.dimensions.toPlainText())
        self.assertEqual(self.panel.current_connection(), "K1")
        self.window._analyze_steel_connection("K1", {
            "axial_force_N": 40000.0,
            "moment_x_Nm": 1000.0,
            "moment_y_Nm": -500.0,
            "shear_x_N": 12000.0,
            "shear_y_N": -8000.0,
            "moment_z_Nm": 2500.0,
        })
        self.assertIn("NOT_VERIFIABLE", self.panel.report.text())
        self.assertIn("H1:", self.panel.report.text())
        self.assertTrue(self.panel.export_report_button.isEnabled())
        self.assertIn("PDF", self.panel.export_report_button.text())
        self.panel.name.setText("Edited")
        self.assertFalse(self.panel.export_report_button.isEnabled())

    def test_changing_connection_load_invalidates_previous_report(self):
        self.window._save_steel_connection("K1", CONNECTION)
        self.window._analyze_steel_connection("K1", {
            "axial_force_N": 40000.0,
            "moment_x_Nm": 1000.0,
            "moment_y_Nm": -500.0,
            "shear_x_N": 12000.0,
            "shear_y_N": -8000.0,
            "moment_z_Nm": 2500.0,
        })
        self.assertTrue(self.panel.export_report_button.isEnabled())
        self.panel.axial.setValue(1000.0)
        self.assertFalse(self.panel.export_report_button.isEnabled())

    def test_unsaved_connection_edits_block_analysis(self):
        self.panel.name.setText("Unsaved")
        self.assertTrue(self.panel.form_dirty)
        self.panel._on_analyze()
        self.assertIn("ذخیره نشده", self.panel.report.text())

    def test_remove_connection_updates_project(self):
        self.window._save_steel_connection("K1", CONNECTION)
        self.window._remove_steel_connection("K1")
        self.assertNotIn("K1", self.window.project.steel_connections)


if __name__ == "__main__":
    unittest.main()
