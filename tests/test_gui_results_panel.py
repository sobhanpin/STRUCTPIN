"""پنل نتایج در رابط PySide6: واحد و عنوان ستون‌ها، مقدارها، حالت‌های غیرمعتبر، و ناوبری به گره/عضو.

offscreen؛ فقط با PySide6 نصب‌شده اجرا می‌شود (در CI با Xvfb)."""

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
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from full_fixture import full_model
    from structpin.gui.main_window import MainWindow
    from structpin.services.result_view import result_view


def _table_rows(table):
    out = []
    for r in range(table.rowCount()):
        out.append([table.item(r, c).text() for c in range(table.columnCount())])
    return out


def _headers(table):
    return [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]


@unittest.skipUnless(HAVE_QT, "PySide6 غیرقابل بارگذاری است")
class ResultsPanelGuiTest(unittest.TestCase):

    def setUp(self):
        self.w = MainWindow()
        self.w.resize(1360, 820)
        self.w.show()
        self.w.project = full_model()
        self.w._reset_history()
        self.w.refresh_all()
        self.w.analyze()
        rp = self.w.results_panel
        rp.target.setCurrentIndex(rp.target.findData("DL"))
        APP.processEvents()

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        APP.processEvents()

    def test_reaction_and_displacement_headers_carry_units(self):
        rp = self.w.results_panel
        self.assertIn("(N)", _headers(rp.reac)[1])
        self.assertIn("(N·m)", _headers(rp.reac)[4])
        self.assertIn("(m)", _headers(rp.disp)[1])
        self.assertIn("(rad)", _headers(rp.disp)[4])

    def test_reactions_table_lists_only_supported_nodes_with_solver_values(self):
        rp = self.w.results_panel
        rows = _table_rows(rp.reac)
        self.assertEqual([r[0] for r in rows], ["c1"])
        base = result_view(self.w.project, "DL")["reactions"][0]
        self.assertAlmostEqual(float(rows[0][3]), base[3], delta=1e-3)   # Fz at the base

    def test_end_force_tables_show_I_and_J_labels_and_both_frames(self):
        rp = self.w.results_panel
        local = _table_rows(rp.forces_local)
        global_ = _table_rows(rp.forces_global)
        self.assertEqual(len(local), 4)                    # 2 members × 2 ends
        self.assertEqual(sorted({(r[0], r[1]) for r in local}),
                         [("beam", "I"), ("beam", "J"), ("col", "I"), ("col", "J")])
        self.assertEqual(len(global_), 4)
        self.assertIn("(N)", _headers(rp.forces_local)[3])
        self.assertIn("(N·m)", _headers(rp.forces_local)[6])
        self.assertIn("N·m", rp.conventions.text())
        self.assertIn("I", [r[1] for r in local])

    def test_selecting_a_reaction_row_navigates_the_viewport_to_its_node(self):
        rp = self.w.results_panel
        rp.reac.selectRow(0)
        APP.processEvents()
        self.assertEqual(self.w.viewport.selected_node, "c1")

    def test_selecting_an_end_force_row_navigates_the_viewport_to_its_member(self):
        rp = self.w.results_panel
        rp.forces_local.selectRow(2)                        # first row of the second member
        APP.processEvents()
        self.assertEqual(self.w.viewport.selected_member, rp.forces_local.item(2, 0).text())

    def test_stale_result_clears_every_table_and_explains_why(self):
        self.w.apply_node("b2", 6.2, 0.0, 3.0)
        APP.processEvents()
        rp = self.w.results_panel
        self.assertEqual(rp.disp.rowCount(), 0)
        self.assertEqual(rp.reac.rowCount(), 0)
        self.assertEqual(rp.forces_local.rowCount(), 0)
        self.assertEqual(rp.forces_global.rowCount(), 0)
        self.assertIn("قدیمی", rp.warnings.text())

    def test_failed_result_shows_the_engine_reason(self):
        self.w.project.results["DL"] = {"fingerprint": self.w.project.analysis_digest(), "kind": "case",
                                        "failed": "singular test"}
        self.w.refresh_all()
        APP.processEvents()
        rp = self.w.results_panel
        self.assertEqual(rp.forces_global.rowCount(), 0)
        self.assertIn("singular test", rp.warnings.text())
        self.assertIn("ناموفق", rp.status.text())

    def test_missing_result_is_explained_not_shown_as_zero(self):
        from structpin.services.space_project import SpaceProject
        p = SpaceProject("never analysed")
        p.add_material("S", E=200e9, nu=0.3)
        p.add_section("SEC", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
        p.add_node("A", 0, 0, 0)
        p.add_node("B", 3, 0, 0)
        p.add_member("M1", "A", "B", material="S", section="SEC")
        p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
        p.add_load_case("LC")
        p.add_nodal_load("LC", "B", fz=-100.0)
        self.w.project = p
        self.w._reset_history()
        self.w.refresh_all()
        rp = self.w.results_panel
        rp.target.setCurrentIndex(rp.target.findData("LC"))
        APP.processEvents()
        self.assertEqual(rp.disp.rowCount(), 0)
        self.assertEqual(rp.reac.rowCount(), 0)
        self.assertIn("اجرا نشده", rp.warnings.text())
        self.assertIn("missing", rp.status.text())

if __name__ == "__main__":
    unittest.main()
