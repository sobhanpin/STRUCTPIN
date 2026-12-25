import math
import unittest

from structpin.design.concrete.fiber_section import Fiber, FiberSection, StressStrainLaw
from structpin.design.concrete.moment_curvature import solve_axial_equilibrium


class MomentCurvatureEquilibriumTests(unittest.TestCase):
    def setUp(self):
        self.law = StressStrainLaw(((-0.01, -200e6), (0.0, 0.0), (0.01, 200e6)))
        self.section = FiberSection((
            Fiber(0.0, -0.5, 0.01, self.law),
            Fiber(0.0, 0.5, 0.01, self.law),
        ))

    def test_symmetric_pure_bending_finds_zero_axial_strain(self):
        result = solve_axial_equilibrium(
            self.section, curvature_x=0.001, axial_strain_bounds=(-0.001, 0.001),
        )
        self.assertAlmostEqual(result.axial_strain, 0.0, places=10)
        self.assertAlmostEqual(result.response.axial_force, 0.0, places=6)
        self.assertAlmostEqual(result.response.moment_x, 100000.0, places=6)
        self.assertEqual(result.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")

    def test_nonzero_target_axial_force_is_satisfied(self):
        result = solve_axial_equilibrium(
            self.section, target_axial_force_N=20000.0,
            axial_strain_bounds=(0.0, 0.001),
        )
        self.assertAlmostEqual(result.response.axial_force, 20000.0, delta=1e-6)
        self.assertAlmostEqual(result.axial_strain, 0.00005, places=9)

    def test_unbracketed_target_is_rejected(self):
        with self.assertRaises(ValueError):
            solve_axial_equilibrium(
                self.section, target_axial_force_N=1e9,
                axial_strain_bounds=(-0.001, 0.001),
            )

    def test_strain_bounds_must_be_ordered_and_finite(self):
        for bounds in ((0.1, 0.1), (0.2, 0.1), (0.0, float("inf"))):
            with self.subTest(bounds=bounds):
                with self.assertRaises(ValueError):
                    solve_axial_equilibrium(self.section, axial_strain_bounds=bounds)

    def test_iteration_limit_is_validated(self):
        with self.assertRaises(ValueError):
            solve_axial_equilibrium(
                self.section, axial_strain_bounds=(-0.001, 0.001), max_iterations=True,
            )

    def test_law_range_is_not_extrapolated(self):
        with self.assertRaises(ValueError):
            solve_axial_equilibrium(
                self.section, curvature_x=0.02,
                axial_strain_bounds=(-0.001, 0.001),
            )


    def test_curve_preserves_curvature_order_and_moment_sign(self):
        from structpin.design.concrete.moment_curvature import trace_moment_curvature

        curve = trace_moment_curvature(
            self.section, (0.001, 0.0, -0.001),
            axial_strain_bounds=(-0.001, 0.001),
        )
        self.assertEqual(curve.curvature_values, (0.001, 0.0, -0.001))
        self.assertEqual(curve.axis, "x")
        self.assertAlmostEqual(curve.points[0].response.moment_x, 100000.0, places=6)
        self.assertAlmostEqual(curve.points[1].response.moment_x, 0.0, places=6)
        self.assertAlmostEqual(curve.points[2].response.moment_x, -100000.0, places=6)
        self.assertEqual(curve.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")

    def test_y_axis_curve_uses_second_moment_resultant(self):
        from structpin.design.concrete.moment_curvature import trace_moment_curvature

        section = FiberSection((
            Fiber(-0.5, 0.0, 0.01, self.law),
            Fiber(0.5, 0.0, 0.01, self.law),
        ))
        curve = trace_moment_curvature(
            section, (0.001,), axis="y",
            axial_strain_bounds=(-0.001, 0.001),
        )
        self.assertAlmostEqual(curve.points[0].response.moment_y, 100000.0, places=6)
        self.assertAlmostEqual(curve.points[0].response.moment_x, 0.0, places=6)

    def test_biaxial_curve_traces_both_moment_components(self):
        from structpin.design.concrete.moment_curvature import trace_biaxial_moment_curvature
        section = FiberSection((
            Fiber(-0.5, -0.5, 0.01, self.law),
            Fiber(0.5, -0.5, 0.01, self.law),
            Fiber(-0.5, 0.5, 0.01, self.law),
            Fiber(0.5, 0.5, 0.01, self.law),
        ))
        curve = trace_biaxial_moment_curvature(
            section, (0.001, -0.001), angle_rad=math.pi / 4.0,
            axial_strain_bounds=(-0.001, 0.001),
        )
        self.assertAlmostEqual(curve.points[0].curvature_x, 0.001 / math.sqrt(2.0))
        self.assertAlmostEqual(curve.points[0].curvature_y, 0.001 / math.sqrt(2.0))
        self.assertGreater(curve.points[0].response.moment_x, 0.0)
        self.assertGreater(curve.points[0].response.moment_y, 0.0)
        self.assertAlmostEqual(curve.points[0].response.axial_force, 0.0, delta=1e-6)

    def test_biaxial_curve_rejects_empty_or_non_finite_inputs(self):
        from structpin.design.concrete.moment_curvature import trace_biaxial_moment_curvature
        with self.assertRaises(ValueError):
            trace_biaxial_moment_curvature(
                self.section, (), angle_rad=0.0, axial_strain_bounds=(-0.001, 0.001),
            )
        with self.assertRaises(ValueError):
            trace_biaxial_moment_curvature(
                self.section, (0.001,), angle_rad=float("inf"),
                axial_strain_bounds=(-0.001, 0.001),
            )

    def test_curve_rejects_unknown_axis_and_empty_curvature_list(self):
        from structpin.design.concrete.moment_curvature import trace_moment_curvature

        with self.assertRaises(ValueError):
            trace_moment_curvature(self.section, (0.0,), axis="z",
                                   axial_strain_bounds=(-0.001, 0.001))
        with self.assertRaises(ValueError):
            trace_moment_curvature(self.section, (),
                                   axial_strain_bounds=(-0.001, 0.001))


if __name__ == "__main__":
    unittest.main()
