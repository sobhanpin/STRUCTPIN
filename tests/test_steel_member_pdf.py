import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader

from structpin.reporting.steel_member_pdf import render_steel_member_pdf
from structpin.services.space_project import SpaceProject
from structpin.services.steel_design import design_member


def steel_project():
    project = SpaceProject("Steel PDF report")
    project.add_node("N1", 0.0, 0.0, 0.0)
    project.add_node("N2", 0.0, 0.0, 3.0)
    project.add_material("M", E=200e9, nu=0.3)
    project.add_section("S1", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    project.add_member("M1", "N1", "N2", material="M", section="S1")
    project.set_steel_member(
        "M1", section="S1", material="M",
        effective_length_y=3.0, effective_length_z=3.0,
    )
    return project


class SteelMemberPdfReportTests(unittest.TestCase):

    def test_pdf_contains_not_verifiable_status_and_euler_reference(self):
        report = design_member(steel_project(), "M1")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "steel-member.pdf"
            render_steel_member_pdf(report, path, "source status")
            self.assertTrue(path.is_file())
            text = "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
            self.assertIn("NOT_VERIFIABLE", text)
            self.assertIn("Pcr", text)
            self.assertIn("M1", text)
            self.assertIn("source status", text)


if __name__ == "__main__":
    unittest.main()
