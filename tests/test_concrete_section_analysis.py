import os
import tempfile
import unicodedata
import unittest

from pypdf import PdfReader

from structpin.services.concrete_section_analysis import (
    analyze_concrete_section, concrete_section_report_text,
)
from structpin.services.space_project import SpaceProject, SpaceProjectError
from structpin.reporting.concrete_section_pdf import render_concrete_section_pdf


LAW = ((-0.01, -200e6), (0.0, 0.0), (0.01, 200e6))
STEEL = ((-0.01, -2e9), (0.0, 0.0), (0.01, 2e9))
SQUARE = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))


class ConcreteSectionAnalysisServiceTests(unittest.TestCase):

    def project(self, reinforced=False):
        project = SpaceProject("Concrete analysis")
        project.add_concrete_section(
            "C1", SQUARE,
            bars=((0.5, 0.5, 0.1),) if reinforced else (),
            concrete_law_points=LAW,
            steel_law_points=STEEL if reinforced else None,
        )
        return project

    def test_service_returns_mechanics_and_never_a_capacity_verdict(self):
        report = analyze_concrete_section(self.project(), "C1")
        self.assertEqual(report.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertEqual(report.capacity_status, "NOT_VERIFIABLE")
        self.assertIsNone(report.neutral_axis)
        self.assertTrue(report.limit_states)
        self.assertTrue(all(item.status == "NOT_VERIFIABLE" for item in report.limit_states))
        self.assertEqual(report.solution.response.axial_force, 0.0)

    def test_service_runs_reinforced_section_and_returns_mesh_sensitivity(self):
        report = analyze_concrete_section(
            self.project(reinforced=True), "C1",
            target_axial_force_N=10000.0,
            target_moment_x_Nm=1000.0,
            target_moment_y_Nm=-500.0,
            subdivisions=2,
        )
        self.assertEqual(report.solution.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertEqual(report.mesh_convergence.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertGreaterEqual(len(report.solution.response.fiber_states), 3)
        self.assertEqual(report.capacity_status, "NOT_VERIFIABLE")
        self.assertIsNotNone(report.fiber_envelope)
        self.assertGreater(report.fiber_envelope.maximum_absolute_strain, 0.0)

    def test_service_can_trace_user_requested_moment_curvature_curve(self):
        report = analyze_concrete_section(
            self.project(reinforced=True),
            "C1",
            moment_curvatures=(0.0, 0.0005, -0.0005),
            moment_curvature_axis="x",
            subdivisions=2,
        )
        self.assertIsNotNone(report.moment_curvature)
        self.assertEqual(report.moment_curvature.curvature_values, (0.0, 0.0005, -0.0005))
        self.assertEqual(report.moment_curvature.axis, "x")
        self.assertEqual(report.moment_curvature.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        output = concrete_section_report_text(report)
        self.assertIn("منحنی لنگر–انحنا", output)
        self.assertIn("Mx (kN·m)", output)

    def test_service_can_trace_biaxial_moment_curvature(self):
        report = analyze_concrete_section(
            self.project(reinforced=True),
            "C1",
            moment_curvatures=(0.0, 0.0005, -0.0005),
            moment_curvature_axis="biaxial",
            moment_curvature_angle_rad=0.7853981633974483,
            subdivisions=2,
        )
        self.assertIsNotNone(report.moment_curvature)
        self.assertAlmostEqual(report.moment_curvature.angle_rad, 0.7853981633974483)
        self.assertAlmostEqual(
            report.moment_curvature.points[1].curvature_x,
            report.moment_curvature.points[1].curvature_y,
        )
        self.assertIn("دومحوره", concrete_section_report_text(report))

    def test_invalid_moment_curvature_series_does_not_discard_base_equilibrium(self):
        report = analyze_concrete_section(
            self.project(),
            "C1",
            moment_curvatures=(10.0,),
            subdivisions=2,
        )
        self.assertIsNone(report.moment_curvature)
        self.assertTrue(report.moment_curvature_error)
        self.assertEqual(report.solution.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")

    def test_markdown_report_contains_mechanics_mesh_and_governance_limits(self):
        report = analyze_concrete_section(self.project(reinforced=True), "C1")
        text = concrete_section_report_text(report)
        self.assertIn("# گزارش تحلیل مکانیکی مقطع بتن", text)
        self.assertIn("حساسیت مش", text)
        self.assertIn("پوش پاسخ تنش و کرنش الیاف", text)
        self.assertIn("MPa", text)
        self.assertIn("NOT_VERIFIABLE", text)
        self.assertIn("هیچ PASS/FAIL", text)

    def test_pdf_report_is_written_and_keeps_design_gate_explicit(self):
        report = analyze_concrete_section(self.project(reinforced=True), "C1")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "section.pdf")
            self.assertEqual(render_concrete_section_pdf(report, path), path)
            with open(path, "rb") as handle:
                self.assertTrue(handle.read(5) == b"%PDF-")
            extracted = "\\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
            extracted = unicodedata.normalize("NFKC", extracted)
            self.assertIn("NOT_VERIFIABLE", extracted)
            self.assertIn("گزارش تحلیل مکانیکی مقطع بتن", extracted)

    def test_unknown_section_and_bad_load_are_rejected(self):
        project = self.project()
        with self.assertRaises(SpaceProjectError):
            analyze_concrete_section(project, "MISSING")
        with self.assertRaises(SpaceProjectError):
            analyze_concrete_section(project, "C1", target_moment_x_Nm=float("inf"))


if __name__ == "__main__":
    unittest.main()
