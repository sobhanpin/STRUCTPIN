import math
import unittest

from structpin.design.steel.weld_group_out_of_plane import (
    STATUS_MECHANICS_ONLY,
    WeldSegment3D,
    analyze_elastic_weld_group_out_of_plane,
)


class OutOfPlaneWeldGroupTests(unittest.TestCase):
    def rectangle(self):
        return (
            WeldSegment3D("bottom", -1.0, -0.5, 1.0, -0.5),
            WeldSegment3D("right", 1.0, -0.5, 1.0, 0.5),
            WeldSegment3D("top", 1.0, 0.5, -1.0, 0.5),
            WeldSegment3D("left", -1.0, 0.5, -1.0, -0.5),
        )

    def test_uniform_axial_force_recovers_equilibrium(self):
        r = analyze_elastic_weld_group_out_of_plane(self.rectangle(), axial_force_N=12000.0)
        self.assertAlmostEqual(r.total_length_m, 6.0, msg=repr(r))
        self.assertAlmostEqual(r.coefficients[0], 2000.0, msg=repr(r))
        self.assertEqual(r.coefficients[1:], (0.0, 0.0), msg=repr(r))
        self.assertTrue(all(item.force_z_N_per_m == 2000.0 for item in r.endpoint_forces), repr(r))
        self.assertAlmostEqual(r.recovered_axial_N, 12000.0)
        self.assertAlmostEqual(r.recovered_moment_x_Nm, 0.0, delta=1e-9)
        self.assertAlmostEqual(r.recovered_moment_y_Nm, 0.0, delta=1e-9)
        self.assertAlmostEqual(r.maximum_endpoint_force_N_per_m, 2000.0)
        self.assertEqual(r.status, STATUS_MECHANICS_ONLY)

    def test_biaxial_moments_and_axial_force_recover_exactly(self):
        r = analyze_elastic_weld_group_out_of_plane(
            self.rectangle(), axial_force_N=17000.0, moment_x_Nm=4300.0, moment_y_Nm=-2800.0)
        self.assertAlmostEqual(r.recovered_axial_N, 17000.0)
        self.assertAlmostEqual(r.recovered_moment_x_Nm, 4300.0)
        self.assertAlmostEqual(r.recovered_moment_y_Nm, -2800.0)
        self.assertEqual(len(r.endpoint_forces), 8)
        self.assertTrue(all(math.isfinite(x.force_z_N_per_m) for x in r.endpoint_forces))

    def test_asymmetric_group_recovers_equilibrium(self):
        segments = (
            WeldSegment3D("a", 0.0, 0.0, 1.2, 0.0),
            WeldSegment3D("b", 1.2, 0.0, 1.2, 0.7),
            WeldSegment3D("c", 1.2, 0.7, 0.0, 0.7),
            WeldSegment3D("d", 0.0, 0.7, 0.0, 0.0),
            WeldSegment3D("tail", 0.0, 0.0, -0.4, -0.2),
        )
        r = analyze_elastic_weld_group_out_of_plane(
            segments, axial_force_N=-9000.0, moment_x_Nm=2100.0, moment_y_Nm=3700.0)
        self.assertAlmostEqual(r.recovered_axial_N, -9000.0)
        self.assertAlmostEqual(r.recovered_moment_x_Nm, 2100.0)
        self.assertAlmostEqual(r.recovered_moment_y_Nm, 3700.0)

    def test_solver_is_stable_across_geometry_scales(self):
        for scale in (1e-6, 1e6):
            with self.subTest(scale=scale):
                segments = tuple(WeldSegment3D(
                    x.segment_id, x.x1_m*scale, x.y1_m*scale, x.x2_m*scale, x.y2_m*scale)
                    for x in self.rectangle())
                r = analyze_elastic_weld_group_out_of_plane(
                    segments, axial_force_N=12000.0,
                    moment_x_Nm=4300.0*scale, moment_y_Nm=-2800.0*scale)
                self.assertAlmostEqual(r.recovered_axial_N, 12000.0)
                self.assertAlmostEqual(r.recovered_moment_x_Nm, 4300.0*scale,
                                       delta=abs(4300.0*scale)*1e-12)
                self.assertAlmostEqual(r.recovered_moment_y_Nm, -2800.0*scale,
                                       delta=abs(2800.0*scale)*1e-12)

    def test_collinear_group_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "پایدار نیست"):
            analyze_elastic_weld_group_out_of_plane(
                (WeldSegment3D("a", 0.0, 0.0, 1.0, 0.0),), axial_force_N=1000.0)

    def test_duplicate_and_zero_length_segments_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "تکراری"):
            analyze_elastic_weld_group_out_of_plane((
                WeldSegment3D("a", 0.0, 0.0, 1.0, 0.0),
                WeldSegment3D("a", 0.0, 1.0, 1.0, 1.0)))
        with self.assertRaisesRegex(ValueError, "مثبت"):
            analyze_elastic_weld_group_out_of_plane(
                (WeldSegment3D("a", 0.0, 0.0, 0.0, 0.0),))

    def test_capacity_is_never_claimed(self):
        r = analyze_elastic_weld_group_out_of_plane(self.rectangle(), axial_force_N=1000.0)
        self.assertEqual(r.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertTrue(any("ظرفیت طراحی" in x for x in r.limitations))


if __name__ == "__main__":
    unittest.main()
