import math
import unittest

from structpin.services.space_project import SpaceProject, SpaceProjectError
from structpin.services.steel_design import design_member, elastic_buckling_reference


def column(*, length_y=3.0, length_z=2.0):
    project = SpaceProject("Euler reference")
    project.add_material("S", E=200e9, nu=0.3)
    project.add_section("S1", A=0.01, Iy=1e-4, Iz=4e-4, J=2e-4)
    project.add_node("A", 0.0, 0.0, 0.0)
    project.add_node("B", 3.0, 0.0, 0.0)
    project.add_member("C1", "A", "B", material="S", section="S1")
    project.set_steel_member(
        "C1", section="S1", material="S",
        effective_length_y=length_y, effective_length_z=length_z,
    )
    return project


class ElasticBucklingReferenceTests(unittest.TestCase):
    def test_ideal_euler_load_matches_independent_axis_calculations(self):
        result = elastic_buckling_reference(column(), 'C1')
        self.assertEqual(result.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertIsNone(result.design_capacity_N)
        by_axis = {axis.axis: axis for axis in result.axes}
        self.assertAlmostEqual(
            by_axis["y"].ideal_critical_load_N,
            math.pi ** 2 * 200e9 * 1e-4 / 3.0 ** 2,
        )
        self.assertAlmostEqual(
            by_axis["z"].ideal_critical_load_N,
            math.pi ** 2 * 200e9 * 4e-4 / 2.0 ** 2,
        )

    def test_slenderness_uses_area_and_the_matching_axis_inertia(self):
        result = elastic_buckling_reference(column(), 'C1')
        by_axis = {axis.axis: axis for axis in result.axes}
        self.assertAlmostEqual(by_axis["y"].radius_of_gyration_m, 0.1)
        self.assertAlmostEqual(by_axis["y"].slenderness, 30.0)
        self.assertAlmostEqual(by_axis["z"].radius_of_gyration_m, 0.2)
        self.assertAlmostEqual(by_axis["z"].slenderness, 10.0)

    def test_shorter_effective_length_increases_ideal_critical_load(self):
        long = elastic_buckling_reference(column(length_y=3.0), 'C1')
        short = elastic_buckling_reference(column(length_y=1.5), 'C1')
        self.assertAlmostEqual(
            short.axes[0].ideal_critical_load_N / long.axes[0].ideal_critical_load_N, 4.0
        )

    def test_report_serialization_keeps_design_capacity_unavailable(self):
        report = elastic_buckling_reference(column(), 'C1').as_dict()
        self.assertIsNone(report["design_capacity_N"])
        self.assertEqual(report["status"], "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertTrue(report["limitations"])

    def test_design_report_exposes_euler_reference_but_not_design_capacity(self):
        project = column()
        report = design_member(project, "C1")
        self.assertIsNotNone(report.elastic_buckling)
        self.assertEqual(
            report.elastic_buckling["status"], "MECHANICS_ONLY_NOT_DESIGN_CAPACITY"
        )
        self.assertIsNone(report.elastic_buckling["design_capacity_N"])
        self.assertTrue(all(row.capacity is None for row in report.rows))

    def test_overflowing_inertia_to_area_ratio_is_rejected(self):
        project = column()
        project.sections["S1"]["A"] = 1e-300
        project.sections["S1"]["Iy"] = 1e300
        with self.assertRaises(SpaceProjectError):
            elastic_buckling_reference(project, "C1")
        with self.assertRaises(SpaceProjectError):
            from structpin.services.steel_design import slenderness
            slenderness(project, "C1")

    def test_overflowing_effective_length_square_is_rejected(self):
        project = column(length_y=1e200)
        with self.assertRaises(SpaceProjectError):
            elastic_buckling_reference(project, "C1")

        from structpin.services.steel_design import slenderness
        self.assertTrue(math.isfinite(slenderness(project, "C1")["y"]["slenderness"]))

    def test_overflowing_slenderness_ratio_is_rejected(self):
        project = column(length_y=1e308)
        from structpin.services.steel_design import slenderness
        with self.assertRaises(SpaceProjectError):
            slenderness(project, "C1")

    def test_unrelated_invalid_optional_properties_do_not_suppress_euler_reference(self):
        project = column()
        project.materials["S"]["nu"] = 0.9
        project.sections["S1"]["J"] = 0.0
        project.steel_members["C1"]["end_torsion_restraint"] = "invalid"

        result = elastic_buckling_reference(project, "C1")

        self.assertEqual(len(result.axes), 2)
        self.assertGreater(result.axes[0].ideal_critical_load_N, 0.0)
        self.assertGreater(result.axes[1].ideal_critical_load_N, 0.0)

    def test_missing_steel_record_is_rejected(self):
        project = column()
        project.remove_steel_member("C1")
        with self.assertRaises(SpaceProjectError):
            elastic_buckling_reference(project, "C1")

    def test_missing_member_is_rejected(self):
        with self.assertRaises(SpaceProjectError):
            elastic_buckling_reference(column(), "missing")


if __name__ == "__main__":
    unittest.main()
