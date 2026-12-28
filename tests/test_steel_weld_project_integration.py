import unittest

from structpin.design.steel.weld_group_out_of_plane import WeldSegment3D
from structpin.services.space_project import SpaceProject, SpaceProjectError
from structpin.services.steel_weld_analysis import (
    analyze_steel_weld_group, steel_weld_group_report_text,
)


def make_project():
    project = SpaceProject("Weld project")
    project.add_node("N1", 0.0, 0.0, 0.0)
    project.add_node("N2", 0.0, 0.0, 3.0)
    project.add_material("M", E=200e9, nu=0.3)
    project.add_section("S", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    project.add_member("B1", "N1", "N2", material="M", section="S")
    segments = (
        WeldSegment3D("bottom", -1.0, -0.5, 1.0, -0.5),
        WeldSegment3D("right", 1.0, -0.5, 1.0, 0.5),
        WeldSegment3D("top", 1.0, 0.5, -1.0, 0.5),
        WeldSegment3D("left", -1.0, 0.5, -1.0, -0.5),
    )
    project.add_steel_weld_group("W1", "B1", "S", segments)
    return project


class SteelWeldProjectIntegrationTests(unittest.TestCase):
    def test_weld_geometry_persists_and_round_trips(self):
        project = make_project()
        restored = SpaceProject.from_dict(project.to_dict())
        self.assertEqual(restored.steel_weld_groups, project.steel_weld_groups)
        self.assertEqual(restored.digest(), project.digest())

    def test_project_analysis_and_report_use_persisted_geometry(self):
        report = analyze_steel_weld_group(
            make_project(), "W1", axial_force_N=12000.0,
            moment_x_Nm=4300.0, moment_y_Nm=-2800.0,
        )
        self.assertEqual(report.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertEqual(report.capacity_status, "NOT_VERIFIABLE")
        self.assertAlmostEqual(report.response.recovered_axial_N, 12000.0)
        self.assertAlmostEqual(report.response.recovered_moment_x_Nm, 4300.0)
        self.assertAlmostEqual(report.response.recovered_moment_y_Nm, -2800.0)
        output = steel_weld_group_report_text(report)
        self.assertIn("SHA-256 هندسه", output)
        self.assertIn("NOT_VERIFIABLE", output)

    def test_combined_in_plane_and_out_of_plane_interaction_is_reported(self):
        report = analyze_steel_weld_group(
            make_project(), "W1",
            axial_force_N=12000.0, moment_x_Nm=4300.0, moment_y_Nm=-2800.0,
            shear_x_N=5000.0, shear_y_N=-3000.0, moment_z_Nm=1700.0,
        )
        self.assertAlmostEqual(report.in_plane_response.recovered_shear_x_N, 5000.0)
        self.assertAlmostEqual(report.in_plane_response.recovered_shear_y_N, -3000.0)
        self.assertAlmostEqual(report.in_plane_response.recovered_moment_z_Nm, 1700.0)
        self.assertEqual(len(report.combined_endpoint_forces), 8)
        self.assertGreater(report.maximum_combined_endpoint_force_N_per_m, 0.0)
        self.assertIn("برآیند سه‌بعدی", steel_weld_group_report_text(report))

    def test_tampered_weld_geometry_is_rejected_by_project_validation(self):
        project = make_project()
        project.steel_weld_groups["W1"]["geometry_sha256"] = "0" * 64
        issues = [i for i in project.validate() if i.code == "steel_weld_group_invalid_record"]
        self.assertEqual(len(issues), 1)

    def test_member_removal_requires_cascade_and_cascade_removes_weld_group(self):
        project = make_project()
        with self.assertRaises(SpaceProjectError):
            project.remove_member("B1")
        project.remove_member("B1", cascade=True)
        self.assertNotIn("W1", project.steel_weld_groups)

    def test_cascading_node_removal_also_removes_persisted_weld_group(self):
        project = make_project()
        project.remove_node("N1", cascade=True)
        self.assertNotIn("B1", project.members)
        self.assertNotIn("W1", project.steel_weld_groups)

    def test_analysis_rejects_non_finite_loads(self):
        with self.assertRaises(SpaceProjectError):
            analyze_steel_weld_group(make_project(), "W1", axial_force_N=float("inf"))


if __name__ == "__main__":
    unittest.main()
