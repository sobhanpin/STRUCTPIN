import math
import unittest

from structpin.design.steel.connection_geometry import (
    build_connection_geometry, make_hole, make_source,
)
from structpin.design.steel.bolt_group_mechanics import (
    STATUS_MECHANICS_ONLY, analyze_elastic_bolt_group,
)


def bolt_geometry(points, *, connection_type="bolted", dimensions=True):
    holes = tuple(
        make_hole(f"B{index + 1}", x=(x, "m"), y=(y, "m"), diameter=(0.02, "m"))
        for index, (x, y) in enumerate(points)
    )
    dims = {}
    if dimensions and connection_type == "bolted":
        dims = {
            "end_distance": (0.04, "m"),
            "hole_pitch": (0.06, "m"),
            "connected_thickness": (0.01, "m"),
        }
    if dimensions and connection_type == "welded":
        dims = {
            "connection_length": (0.2, "m"),
            "connected_thickness": (0.01, "m"),
        }
    return build_connection_geometry(
        member_id="M1", section_id="S1", catalogue_ref="test.section",
        connection_type=connection_type, load_axis="x", load_sense=1,
        holes=holes, dimensions=dims,
        source=make_source("synthetic_test", "synthetic.bolt-group"),
    )


class ElasticBoltGroupMechanicsTests(unittest.TestCase):

    def test_direct_shear_is_shared_equally(self):
        geometry = bolt_geometry(((0.0, 0.0), (0.1, 0.0), (0.2, 0.0)))
        result = analyze_elastic_bolt_group(geometry, shear_x_N=9000.0, shear_y_N=-6000.0)
        self.assertEqual(len(result.bolt_forces), 3)
        for bolt in result.bolt_forces:
            self.assertAlmostEqual(bolt.shear_x_N, 3000.0)
            self.assertAlmostEqual(bolt.shear_y_N, -2000.0)
        self.assertEqual(result.status, STATUS_MECHANICS_ONLY)
        self.assertTrue(result.is_test_data)

    def test_pure_torsion_matches_applied_moment(self):
        geometry = bolt_geometry(((-0.05, 0.0), (0.05, 0.0)))
        result = analyze_elastic_bolt_group(geometry, moment_z_Nm=1000.0)
        self.assertAlmostEqual(result.polar_sum_m2, 0.005)
        self.assertAlmostEqual(result.bolt_forces[0].shear_y_N, -10000.0)
        self.assertAlmostEqual(result.bolt_forces[1].shear_y_N, 10000.0)
        self.assertAlmostEqual(result.recovered_moment_z_Nm, 1000.0)

    def test_combined_shear_and_torsion_satisfy_equilibrium(self):
        geometry = bolt_geometry(((0.0, 0.0), (0.1, 0.0), (0.0, 0.1), (0.1, 0.1)))
        result = analyze_elastic_bolt_group(
            geometry, shear_x_N=12000.0, shear_y_N=-8000.0, moment_z_Nm=2500.0,
        )
        self.assertAlmostEqual(result.recovered_shear_x_N, 12000.0)
        self.assertAlmostEqual(result.recovered_shear_y_N, -8000.0)
        self.assertAlmostEqual(result.recovered_moment_z_Nm, 2500.0)

    def test_translating_all_holes_does_not_change_bolt_forces(self):
        first = bolt_geometry(((0.0, 0.0), (0.1, 0.0), (0.0, 0.1)))
        shifted = bolt_geometry(((10.0, -4.0), (10.1, -4.0), (10.0, -3.9)))
        a = analyze_elastic_bolt_group(first, shear_x_N=3000.0, shear_y_N=2000.0, moment_z_Nm=300.0)
        b = analyze_elastic_bolt_group(shifted, shear_x_N=3000.0, shear_y_N=2000.0, moment_z_Nm=300.0)
        for left, right in zip(a.bolt_forces, b.bolt_forces):
            self.assertAlmostEqual(left.shear_x_N, right.shear_x_N)
            self.assertAlmostEqual(left.shear_y_N, right.shear_y_N)

    def test_single_bolt_cannot_resist_a_pure_moment(self):
        geometry = bolt_geometry(((0.0, 0.0),))
        with self.assertRaises(ValueError):
            analyze_elastic_bolt_group(geometry, moment_z_Nm=1.0)

    def test_welded_or_incomplete_geometry_is_rejected(self):
        welded = bolt_geometry((), connection_type="welded")
        with self.assertRaises(ValueError):
            analyze_elastic_bolt_group(welded, shear_x_N=1.0)
        incomplete = bolt_geometry(((0.0, 0.0),), dimensions=False)
        with self.assertRaises(ValueError):
            analyze_elastic_bolt_group(incomplete, shear_x_N=1.0)

    def test_non_finite_boolean_and_unrepresentable_loads_are_rejected(self):
        geometry = bolt_geometry(((0.0, 0.0), (0.1, 0.0)))
        for value in (True, float("inf"), float("nan"), 10**1000):
            with self.subTest(value=type(value).__name__):
                with self.assertRaises(ValueError):
                    analyze_elastic_bolt_group(geometry, shear_x_N=value)




    def test_combined_axial_biaxial_and_shear_torsion_response(self):
        from structpin.design.steel.bolt_group_mechanics import analyze_elastic_bolt_group_combined
        geometry = bolt_geometry(((-0.05, -0.05), (0.05, -0.05),
                                  (-0.05, 0.05), (0.05, 0.05)))
        result = analyze_elastic_bolt_group_combined(
            geometry, axial_force_N=40000.0, moment_x_Nm=1000.0,
            moment_y_Nm=-500.0, shear_x_N=12000.0,
            shear_y_N=-8000.0, moment_z_Nm=2500.0,
        )
        self.assertEqual(len(result.bolt_forces), 4)
        self.assertEqual(result.status, STATUS_MECHANICS_ONLY)
        self.assertTrue(result.is_test_data)
        self.assertAlmostEqual(result.axial_response.recovered_axial_force_N, 40000.0)
        self.assertAlmostEqual(result.axial_response.recovered_moment_x_Nm, 1000.0)
        self.assertAlmostEqual(result.axial_response.recovered_moment_y_Nm, -500.0)
        self.assertAlmostEqual(result.shear_response.recovered_shear_x_N, 12000.0)
        self.assertAlmostEqual(result.shear_response.recovered_shear_y_N, -8000.0)
        self.assertAlmostEqual(result.shear_response.recovered_moment_z_Nm, 2500.0)
        for bolt in result.bolt_forces:
            self.assertAlmostEqual(
                bolt.resultant_force_N,
                math.hypot(bolt.axial_force_N, bolt.resultant_shear_N),
            )

    def test_axial_force_is_shared_equally_without_moment(self):
        geometry = bolt_geometry(((0.0, 0.0), (0.1, 0.0)))
        from structpin.design.steel.bolt_group_mechanics import analyze_elastic_bolt_group_axial
        result = analyze_elastic_bolt_group_axial(geometry, axial_force_N=20000.0)
        self.assertEqual([bolt.axial_force_N for bolt in result.bolt_forces], [10000.0, 10000.0])
        self.assertAlmostEqual(result.recovered_axial_force_N, 20000.0)

    def test_biaxial_moments_and_axial_force_satisfy_equilibrium(self):
        geometry = bolt_geometry(((-0.05, -0.05), (0.05, -0.05),
                                  (-0.05, 0.05), (0.05, 0.05)))
        from structpin.design.steel.bolt_group_mechanics import analyze_elastic_bolt_group_axial
        result = analyze_elastic_bolt_group_axial(
            geometry, axial_force_N=40000.0, moment_x_Nm=1000.0, moment_y_Nm=-500.0,
        )
        self.assertAlmostEqual(result.recovered_axial_force_N, 40000.0)
        self.assertAlmostEqual(result.recovered_moment_x_Nm, 1000.0)
        self.assertAlmostEqual(result.recovered_moment_y_Nm, -500.0)

    def test_axial_group_force_distribution_is_translation_invariant(self):
        first = bolt_geometry(((-0.05, -0.05), (0.05, -0.05),
                               (-0.05, 0.05), (0.05, 0.05)))
        shifted = bolt_geometry(((9.95, -3.05), (10.05, -3.05),
                                 (9.95, -2.95), (10.05, -2.95)))
        from structpin.design.steel.bolt_group_mechanics import analyze_elastic_bolt_group_axial
        a = analyze_elastic_bolt_group_axial(first, axial_force_N=10000.0,
                                             moment_x_Nm=250.0, moment_y_Nm=100.0)
        b = analyze_elastic_bolt_group_axial(shifted, axial_force_N=10000.0,
                                             moment_x_Nm=250.0, moment_y_Nm=100.0)
        for left, right in zip(a.bolt_forces, b.bolt_forces):
            self.assertAlmostEqual(left.axial_force_N, right.axial_force_N)

    def test_collinear_group_cannot_resist_biaxial_moments(self):
        geometry = bolt_geometry(((-0.1, 0.0), (0.0, 0.0), (0.1, 0.0)))
        from structpin.design.steel.bolt_group_mechanics import analyze_elastic_bolt_group_axial
        with self.assertRaises(ValueError):
            analyze_elastic_bolt_group_axial(geometry, moment_x_Nm=100.0, moment_y_Nm=100.0)

    def test_axial_solver_rejects_unrepresentable_loads(self):
        geometry = bolt_geometry(((-0.05, -0.05), (0.05, -0.05),
                                  (-0.05, 0.05), (0.05, 0.05)))
        from structpin.design.steel.bolt_group_mechanics import analyze_elastic_bolt_group_axial
        with self.assertRaises(ValueError):
            analyze_elastic_bolt_group_axial(geometry, axial_force_N=10**1000)


if __name__ == "__main__":
    unittest.main()
