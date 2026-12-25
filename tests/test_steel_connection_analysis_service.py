import os
import tempfile
import unittest

from pypdf import PdfReader

from structpin.design.steel.connection_geometry import build_connection_geometry, make_hole, make_source
from structpin.services.space_project import SpaceProject, SpaceProjectError
from structpin.services.steel_connection_analysis import (
    analyze_steel_connection, steel_connection_report_text,
)





def make_project_with_connection():
    project = SpaceProject("Steel connection analysis")
    project.add_node("N1", 0.0, 0.0, 0.0)
    project.add_node("N2", 0.0, 0.0, 3.0)
    project.add_material("M", E=200e9, nu=0.3)
    project.add_section("S1", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    project.add_member("M1", "N1", "N2", material="M", section="S1")
    holes = tuple(
        make_hole(hole_id, x=(x, "m"), y=(y, "m"), diameter=(0.02, "m"))
        for hole_id, x, y in (
            ("H1", -0.05, -0.05), ("H2", 0.05, -0.05),
            ("H3", -0.05, 0.05), ("H4", 0.05, 0.05),
        )
    )
    geometry = build_connection_geometry(
        member_id="M1", section_id="S1", catalogue_ref="USER_DEFINED",
        connection_type="bolted", load_axis="x", load_sense=1, holes=holes,
        dimensions={
            "end_distance": (0.04, "m"),
            "hole_pitch": (0.1, "m"),
            "connected_thickness": (0.01, "m"),
        },
        source=make_source("user_input", "user-entered geometry"),
    )
    project.add_steel_connection("K1", geometry)
    return project


class SteelConnectionAnalysisServiceTests(unittest.TestCase):

    def project(self):
        return make_project_with_connection()

    def test_combined_connection_mechanics_report_is_not_a_capacity_verdict(self):
        report = analyze_steel_connection(
            self.project(), "K1",
            axial_force_N=40000.0,
            moment_x_Nm=1000.0,
            moment_y_Nm=-500.0,
            shear_x_N=12000.0,
            shear_y_N=-8000.0,
            moment_z_Nm=2500.0,
        )
        self.assertEqual(report.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertEqual(report.capacity_status, "NOT_VERIFIABLE")
        self.assertEqual(len(report.response.bolt_forces), 4)
        self.assertEqual(report.response.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertTrue(all(item.status == "NOT_VERIFIABLE" for item in report.limit_states))
        self.assertAlmostEqual(report.response.axial_response.recovered_axial_force_N, 40000.0)
        self.assertAlmostEqual(report.response.shear_response.recovered_moment_z_Nm, 2500.0)

    def test_markdown_report_contains_per_bolt_forces_and_limitations(self):
        report = analyze_steel_connection(self.project(), "K1", shear_x_N=1000.0)
        text = steel_connection_report_text(report)
        self.assertIn("# گزارش مکانیکی اتصال فولادی", text)
        self.assertIn("| H1 |", text)
        self.assertIn("NOT_VERIFIABLE", text)
        self.assertIn("SHA-256 هندسه", text)

    def test_pdf_report_contains_bolt_forces_and_capacity_gate(self):
        from structpin.reporting.steel_connection_pdf import render_steel_connection_pdf

        report = analyze_steel_connection(self.project(), "K1", shear_x_N=1000.0)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "connection.pdf")
            self.assertEqual(render_steel_connection_pdf(report, path), path)
            self.assertTrue(open(path, "rb").read(5) == b"%PDF-")
            extracted = "\\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
            self.assertIn("NOT_VERIFIABLE", extracted)
            self.assertIn("H1", extracted)

    def test_member_section_change_blocks_connection_analysis(self):
        project = make_project_with_connection()
        project.add_section("S2", A=0.02, Iy=2e-4, Iz=2e-4, J=3e-4)
        project.assign_member("M1", section="S2")
        with self.assertRaises(SpaceProjectError):
            analyze_steel_connection(project, "K1")

    def test_unknown_connection_and_non_finite_load_are_rejected(self):
        project = self.project()
        with self.assertRaises(SpaceProjectError):
            analyze_steel_connection(project, "MISSING")
        with self.assertRaises(SpaceProjectError):
            analyze_steel_connection(project, "K1", shear_x_N=float("inf"))


if __name__ == "__main__":
    unittest.main()
