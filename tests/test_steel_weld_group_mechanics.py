import math
import unittest

from structpin.design.steel.weld_group_mechanics import (
    STATUS_MECHANICS_ONLY,
    WeldSegment,
    analyze_elastic_weld_group,
)


class ElasticWeldGroupMechanicsTests(unittest.TestCase):

    def group(self):
        return (
            WeldSegment("top", -0.05, 0.05, 0.05, 0.05),
            WeldSegment("bottom", -0.05, -0.05, 0.05, -0.05),
        )

    def assert_recovered(self, response, vx, vy, mz):
        self.assertAlmostEqual(response.recovered_shear_x_N, vx, delta=1e-8)
        self.assertAlmostEqual(response.recovered_shear_y_N, vy, delta=1e-8)
        self.assertAlmostEqual(response.recovered_moment_z_Nm, mz, delta=1e-8)

    def test_direct_shear_is_recovered_without_capacity_verdict(self):
        response = analyze_elastic_weld_group(
            self.group(), shear_x_N=12000.0, shear_y_N=-8000.0
        )
        self.assert_recovered(response, 12000.0, -8000.0, 0.0)
        self.assertEqual(response.status, STATUS_MECHANICS_ONLY)
        self.assertGreater(response.maximum_endpoint_force_N_per_m, 0.0)

    def test_pure_torsion_is_recovered_by_exact_line_integral(self):
        response = analyze_elastic_weld_group(self.group(), moment_z_Nm=2500.0)
        self.assert_recovered(response, 0.0, 0.0, 2500.0)
        self.assertGreater(response.polar_line_moment_m3, 0.0)

    def test_combined_shear_and_torsion_recover_all_applied_actions(self):
        response = analyze_elastic_weld_group(
            self.group(), shear_x_N=12000.0, shear_y_N=-8000.0,
            moment_z_Nm=2500.0,
        )
        self.assert_recovered(response, 12000.0, -8000.0, 2500.0)

    def test_centroid_is_length_weighted_for_unequal_segments(self):
        segments = (
            WeldSegment("short", 0.0, 0.0, 1.0, 0.0),
            WeldSegment("long", 0.0, 2.0, 3.0, 2.0),
        )
        response = analyze_elastic_weld_group(segments)
        self.assertAlmostEqual(response.centroid_x_m, 1.25)
        self.assertAlmostEqual(response.centroid_y_m, 1.5)

    def test_zero_load_has_zero_endpoint_force(self):
        response = analyze_elastic_weld_group(self.group())
        self.assertEqual(response.maximum_endpoint_force_N_per_m, 0.0)
        self.assertTrue(all(item.resultant_N_per_m == 0.0
                            for item in response.endpoint_forces))

    def test_invalid_or_duplicate_segments_are_rejected(self):
        with self.assertRaises(ValueError):
            analyze_elastic_weld_group(())
        with self.assertRaises(ValueError):
            analyze_elastic_weld_group((WeldSegment("zero", 0, 0, 0, 0),))
        with self.assertRaises(ValueError):
            analyze_elastic_weld_group((
                WeldSegment("same", 0, 0, 1, 0),
                WeldSegment("same", 0, 1, 1, 1),
            ))
        with self.assertRaises(ValueError):
            analyze_elastic_weld_group((WeldSegment("bad", 0, 0, math.inf, 1),))

    def test_non_finite_loads_are_rejected(self):
        for kwargs in (
            {"shear_x_N": float("nan")},
            {"shear_y_N": float("inf")},
            {"moment_z_Nm": 10**1000},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    analyze_elastic_weld_group(self.group(), **kwargs)

    def test_response_explicitly_disclaims_weld_capacity(self):
        response = analyze_elastic_weld_group(self.group(), shear_x_N=1.0)
        self.assertTrue(any("ظرفیت طراحی" in item for item in response.limitations))
        self.assertTrue(any("گلوگاه" in item for item in response.limitations))


if __name__ == "__main__":
    unittest.main()
