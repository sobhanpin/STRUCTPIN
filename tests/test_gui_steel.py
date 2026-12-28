"""رابط PySide6: پوشش نیاز در نتایج، و تب فولاد (رکورد، تقاضا-ظرفیت). offscreen؛ بدون PySide6 رد می‌شود."""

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


@unittest.skipUnless(HAVE_QT, "PySide6 غیرقابل بارگذاری است")
class SteelGuiTest(unittest.TestCase):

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
        APP.processEvents()

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        APP.processEvents()

    def _save_record(self, **overrides):
        data = {"section": "S1", "material": "S", "effective_length_y": 3.0, "effective_length_z": 3.0,
                "lateral_brace_y": False, "lateral_brace_z": False, "end_torsion_restraint": False}
        data.update(overrides)
        self.w.steel_panel.saveRecord.emit("M1", data)
        APP.processEvents()

    def _table_text(self, table):
        return [[table.item(r, c).text() for c in range(table.columnCount())] for r in range(table.rowCount())]

    # ---------- پوشش نیاز در نتایج ----------

    def test_envelope_table_shows_governing_case_and_units_for_a_verified_model(self):
        rp = self.w.results_panel
        rows = self._table_text(rp.env_table)
        self.assertGreater(len(rows), 0)
        shear_z = next(r for r in rows if r[0].startswith("|V| صفحهٔ xz"))
        self.assertEqual(shear_z[2], "N")
        self.assertEqual(shear_z[3], "LC1")
        moment = next(r for r in rows if r[0].startswith("|M| صفحهٔ xz"))
        self.assertAlmostEqual(float(moment[1]), 3000.0, delta=1e-3)
        self.assertEqual(moment[2], "N·m")
        self.assertIn("verified", rp.env_status.text())

    def test_stale_model_refuses_the_envelope_table(self):
        self.w.apply_node("N2", 3.5, 0.0, 0.0)
        APP.processEvents()
        rp = self.w.results_panel
        self.assertEqual(rp.env_table.rowCount(), 0)
        self.assertIn("ساخته نشد", rp.env_status.text())
        self.assertIn("stale", rp.env_status.text())

    # ---------- تب فولاد ----------

    def test_saving_a_record_from_the_steel_tab_persists_it_in_the_project(self):
        self._save_record(effective_length_y=2.5, lateral_brace_z=True)
        rec = self.w.project.steel_members["M1"]
        self.assertEqual(rec["effective_length_y"], 2.5)
        self.assertTrue(rec["lateral_brace_z"])

    def test_record_edits_invalidate_previous_steel_report(self):
        self._save_record()
        self.assertTrue(self.w.steel_panel.export_report_button.isEnabled())
        self.w.steel_panel.section_modulus_y.setValue(2e-4)
        self.assertFalse(self.w.steel_panel.export_report_button.isEnabled())

    def test_member_record_accepts_optional_section_moduli(self):
        self._save_record()
        self.w.steel_panel.section_modulus_y.setValue(2e-4)
        self.w.steel_panel.section_modulus_z.setValue(3e-4)
        payloads = []
        self.w.steel_panel.saveRecord.connect(lambda _mid, data: payloads.append(data))
        self.w.steel_panel._on_save()
        self.assertAlmostEqual(payloads[-1]["section_modulus_y"], 2e-4)
        self.assertAlmostEqual(payloads[-1]["section_modulus_z"], 3e-4)
        self.assertIn("تنش خمشی الاستیک M/S", self.w.steel_panel.reasons.text())

    def test_same_station_steel_mechanics_table_is_visible_and_cleared_on_input_edit(self):
        self._save_record(section_modulus_y=2e-4, section_modulus_z=3e-4)
        table = self.w.steel_panel.mechanics_table
        self.assertGreater(table.rowCount(), 0)
        first = [table.item(0, c).text() for c in range(table.columnCount())]
        self.assertEqual(first[0], "LC1")
        self.assertIn("MPa", self.w.steel_panel.mechanics_table.horizontalHeaderItem(6).text())
        self.assertNotEqual(first[6], "NOT_PROVIDED")
        self.w.steel_panel.section_modulus_y.setValue(2.5e-4)
        self.assertEqual(table.rowCount(), 0)
        self.assertFalse(self.w.steel_panel.export_report_button.isEnabled())

    def test_correlated_mechanics_table_is_visible_and_cleared_on_input_edit(self):
        self._save_record(section_modulus_y=2e-4, section_modulus_z=3e-4)
        table = self.w.steel_panel.mechanics_table
        self.assertGreater(table.rowCount(), 0)
        first = [table.item(0, c).text() for c in range(table.columnCount())]
        self.assertEqual(first[0], "LC1")
        self.assertNotEqual(first[6], "NOT_PROVIDED")
        self.assertEqual(table.columnCount(), 9)
        self.w.steel_panel.section_modulus_y.setValue(2.5e-4)
        self.assertEqual(table.rowCount(), 0)
        self.assertFalse(self.w.steel_panel.export_report_button.isEnabled())

    def test_demand_capacity_table_never_shows_pass_or_fail_without_official_capacity(self):
        self._save_record()
        rows = self._table_text(self.w.steel_panel.table)
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(r[4] == "NOT_VERIFIABLE" for r in rows))
        self.assertTrue(all(r[5] == "NOT_VERIFIABLE" for r in rows))
        self.assertTrue(all("G-29" in r[6] for r in rows))
        flexure = next(r for r in rows if r[0].startswith("خمش: حالت حدی لنگر (صفحهٔ xz)"))
        self.assertAlmostEqual(float(flexure[1]), 3000.0, delta=1e-3)
        self.assertIn("NOT_VERIFIABLE", self.w.steel_panel.verdict.text())
        self.assertIn("تنش میانگین محوری", self.w.steel_panel.reasons.text())
        self.assertIn("هیچ حکم PASS یا FAIL", self.w.steel_panel.verdict.text())

    def test_refused_record_shows_a_message_and_is_not_saved(self):
        with mock.patch("structpin.gui.main_window.QMessageBox.warning") as warn:
            self._save_record(section="NOPE")
            self.assertTrue(warn.called)
        self.assertNotIn("M1", self.w.project.steel_members)

    def test_member_report_export_button_writes_markdown_file(self):
        self._save_record()
        self.assertTrue(self.w.steel_panel.export_report_button.isEnabled())
        with tempfile.TemporaryDirectory() as folder:
            target = str(Path(folder) / "M1-report.md")
            with mock.patch(
                "structpin.gui.main_window.QFileDialog.getSaveFileName",
                return_value=(target, "گزارش Markdown (*.md)"),
            ) as dialog:
                self.w.steel_panel.export_report_button.click()
            dialog.assert_called_once()
            output = Path(target)
            self.assertTrue(output.is_file())
            content = output.read_text(encoding="utf-8")
            self.assertIn("M1", content)
            self.assertIn("NOT_VERIFIABLE", content)
            self.assertIn("مرجع مکانیکی است، نه ظرفیت طراحی", content)

    def test_removing_the_record_from_the_tab_clears_it(self):
        self._save_record()
        self.w.steel_panel.removeRecord.emit("M1")
        APP.processEvents()
        self.assertNotIn("M1", self.w.project.steel_members)

    def test_section_reassignment_after_record_is_reported_as_conflict(self):
        self._save_record()
        self.w.add_section("S2", 0.02, 2e-4, 2e-4, 3e-4)
        self.w.project.assign_member("M1", section="S2")      # direct service call: no modal dialog path
        self.w.refresh_all()
        APP.processEvents()
        self.assertIn("ناهمخوان", self.w.steel_panel.reasons.text())          # design blocked
        self.assertIn("یکی نیست", self.w.steel_panel.record_status.text())   # the specific conflict

    def test_deleting_a_member_with_a_record_does_not_break_the_steel_or_envelope_views(self):
        self._save_record()
        from PySide6.QtWidgets import QMessageBox
        with mock.patch("structpin.gui.main_window.QMessageBox.question", return_value=QMessageBox.Yes):
            self.w._delete_entity("member", "M1")
        APP.processEvents()
        self.assertNotIn("M1", self.w.project.members)
        self.assertNotIn("M1", self.w.project.steel_members)
        self.assertEqual(self.w.steel_panel.current_member(), None)
        self.assertEqual(self.w.results_panel.env_table.rowCount(), 0)

    def test_stale_result_shows_refusal_in_the_design_reasons(self):
        self._save_record()
        self.w.apply_node("N2", 3.5, 0.0, 0.0)
        APP.processEvents()
        self.assertIn("stale", self.w.steel_panel.reasons.text())
        self.assertTrue(all(r[1] == "—" for r in self._table_text(self.w.steel_panel.table)))


if __name__ == "__main__":
    unittest.main()
