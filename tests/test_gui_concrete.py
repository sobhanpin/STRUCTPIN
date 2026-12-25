"""رابط PySide6 مقطع بتن: ذخیره، تحلیل مکانیکی و نمایش وضعیت ظرفیت."""
import os
import tempfile
import unittest
from pathlib import Path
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
    from structpin.services.space_project import SpaceProject


LAW = ((-0.01, -200.0), (0.0, 0.0), (0.01, 200.0))
SQUARE = ((0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (0.0, 1000.0))


@unittest.skipUnless(HAVE_QT, "PySide6 غیرقابل بارگذاری است")
class ConcreteGuiTest(unittest.TestCase):

    def setUp(self):
        self.window = MainWindow(project=SpaceProject("GUI concrete"))
        self.panel = self.window.concrete_panel

    def tearDown(self):
        self.window.dirty = False
        self.window.close()

    def test_concrete_panel_is_in_main_window_and_saves_project_data(self):
        self.assertIsNotNone(self.panel)
        data = {
            "vertices": SQUARE,
            "bars": (),
            "concrete_law": LAW,
            "steel_law": None,
        }
        self.window._save_concrete_section("C1", data)
        self.assertIn("C1", self.window.project.concrete_sections)
        self.assertAlmostEqual(self.window.project.concrete_sections["C1"]["vertices"][1][0], 1.0)
        self.assertAlmostEqual(self.window.project.concrete_sections["C1"]["concrete_law"][0][1], -200e6)
        self.assertEqual(self.panel.current_section(), "C1")
        self.assertIn("1000", self.panel.vertices.toPlainText())
        self.assertIn("-200", self.panel.concrete_law.toPlainText())
        self.assertTrue(self.window.dirty)

    def test_panel_runs_mechanics_and_displays_not_verifiable_capacity(self):
        self.window._save_concrete_section("C1", {
            "vertices": SQUARE,
            "bars": (),
            "concrete_law": LAW,
            "steel_law": None,
        })
        self.window._analyze_concrete_section("C1", {
            "target_axial_force_N": 0.0,
            "target_moment_x_Nm": 0.0,
            "target_moment_y_Nm": 0.0,
            "subdivisions": 2,
        })
        self.assertIn("MECHANICS_ONLY_NOT_DESIGN_CAPACITY", self.panel.report.text())
        self.assertIn("NOT_VERIFIABLE", self.panel.report.text())
        self.assertIn("پوش تنش الیاف", self.panel.report.text())
        self.assertIn("MPa", self.panel.report.text())
        self.assertTrue(self.panel.export_report_button.isEnabled())

    def test_concrete_report_exports_markdown_from_panel_button(self):
        self.window._save_concrete_section("C1", {
            "vertices": SQUARE,
            "bars": (),
            "concrete_law": LAW,
            "steel_law": None,
        })
        self.window._analyze_concrete_section("C1", {
            "target_axial_force_N": 0.0,
            "target_moment_x_Nm": 0.0,
            "target_moment_y_Nm": 0.0,
            "subdivisions": 2,
        })
        with tempfile.TemporaryDirectory() as folder:
            target = str(Path(folder) / "C1.md")
            with mock.patch(
                "structpin.gui.main_window.QFileDialog.getSaveFileName",
                return_value=(target, "گزارش Markdown (*.md)"),
            ) as dialog:
                self.panel.export_report_button.click()
            dialog.assert_called_once()
            output = Path(target)
            self.assertTrue(output.is_file())
            self.assertIn("NOT_VERIFIABLE", output.read_text(encoding="utf-8"))

    def test_analysis_setting_change_invalidates_concrete_report(self):
        self.window._save_concrete_section("C1", {
            "vertices": SQUARE,
            "bars": (),
            "concrete_law": LAW,
            "steel_law": None,
        })
        self.window._analyze_concrete_section("C1", {
            "target_axial_force_N": 0.0,
            "target_moment_x_Nm": 0.0,
            "target_moment_y_Nm": 0.0,
            "subdivisions": 2,
        })
        self.assertTrue(self.panel.export_report_button.isEnabled())
        self.panel.moment_curvatures.setText("0,0.0005")
        self.assertFalse(self.panel.export_report_button.isEnabled())

    def test_concrete_panel_accepts_optional_curvature_series(self):
        self.window._save_concrete_section("C1", {
            "vertices": SQUARE,
            "bars": (),
            "concrete_law": LAW,
            "steel_law": None,
        })
        captured = []
        self.panel.analyzeSection.connect(lambda _name, options: captured.append(options))
        self.panel.moment_curvatures.setText("0, 0.0005, -0.0005")
        self.panel.moment_curvature_axis.setCurrentText("y")
        self.panel._on_analyze()
        self.assertEqual(captured[0]["moment_curvatures"], (0.0, 0.0005, -0.0005))
        self.assertEqual(captured[0]["moment_curvature_axis"], "y")
        self.panel.moment_curvature_axis.setCurrentText("biaxial")
        self.panel.moment_curvature_angle.setValue(0.785398)
        self.panel._on_analyze()
        self.assertEqual(captured[-1]["moment_curvature_axis"], "biaxial")
        self.assertAlmostEqual(captured[-1]["moment_curvature_angle_rad"], 0.785398)

    def test_unsaved_section_edits_block_analysis(self):
        self.panel.name.setText("Unsaved")
        self.assertTrue(self.panel.form_dirty)
        self.panel._on_analyze()
        self.assertIn("ذخیره نشده", self.panel.report.text())
        self.assertFalse(self.panel.export_report_button.isEnabled())

    def test_panel_removes_section_from_project(self):
        self.window._save_concrete_section("C1", {
            "vertices": SQUARE,
            "bars": (),
            "concrete_law": LAW,
            "steel_law": None,
        })
        self.window._remove_concrete_section("C1")
        self.assertNotIn("C1", self.window.project.concrete_sections)


if __name__ == "__main__":
    unittest.main()
