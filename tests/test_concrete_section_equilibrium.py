import math
import unittest

from structpin.design.concrete.fiber_section import Fiber, FiberSection, StressStrainLaw
from structpin.design.concrete.section_equilibrium import (
    STATUS_MECHANICS_ONLY, solve_section_equilibrium,
)


class SectionEquilibriumSolverTests(unittest.TestCase):

    def setUp(self):
        self.law = StressStrainLaw(((-0.01, -200e6), (0.0, 0.0), (0.01, 200e6)))
        self.section = FiberSection((
            Fiber(-0.5, -0.5, 0.01, self.law),
            Fiber(0.5, -0.5, 0.01, self.law),
            Fiber(-0.5, 0.5, 0.01, self.law),
            Fiber(0.5, 0.5, 0.01, self.law),
        ))

    def test_linear_biaxial_load_state_is_recovered(self):
        known = self.section.evaluate(
            axial_strain=0.0002, curvature_x=0.0004, curvature_y=-0.0003,
        )
        solved = solve_section_equilibrium(
            self.section,
            target_axial_force_N=known.axial_force,
            target_moment_x_Nm=known.moment_x,
            target_moment_y_Nm=known.moment_y,
        )
        self.assertAlmostEqual(solved.axial_strain, 0.0002, places=10)
        self.assertAlmostEqual(solved.curvature_x, 0.0004, places=10)
        self.assertAlmostEqual(solved.curvature_y, -0.0003, places=10)
        self.assertEqual(solved.status, STATUS_MECHANICS_ONLY)

    def test_equilibrium_with_nonzero_reference_origin(self):
        known = self.section.evaluate(
            axial_strain=0.0002, curvature_x=0.0004, curvature_y=-0.0003,
            reference_x=0.2, reference_y=-0.1,
        )
        solved = solve_section_equilibrium(
            self.section,
            target_axial_force_N=known.axial_force,
            target_moment_x_Nm=known.moment_x,
            target_moment_y_Nm=known.moment_y,
            reference_x=0.2, reference_y=-0.1,
        )
        self.assertAlmostEqual(solved.axial_strain, 0.0002, places=10)
        self.assertAlmostEqual(solved.curvature_x, 0.0004, places=10)
        self.assertAlmostEqual(solved.curvature_y, -0.0003, places=10)

    def test_equilibrium_solver_handles_reinforced_polygon_area_corrections(self):
        from structpin.design.concrete import (
            PolygonConcreteSection, ReinforcingBar, polygon_to_fiber_section,
        )
        steel_law = StressStrainLaw(((-0.01, -2e9), (0.0, 0.0), (0.01, 2e9)))
        polygon = PolygonConcreteSection(
            ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
            (ReinforcingBar(0.5, 0.5, 0.1),),
        )
        reinforced = polygon_to_fiber_section(
            polygon, self.law, steel_law=steel_law, subdivisions=2,
        )
        known = reinforced.evaluate(
            axial_strain=0.0002, curvature_x=0.0004, curvature_y=-0.0003,
        )
        solved = solve_section_equilibrium(
            reinforced, target_axial_force_N=known.axial_force,
            target_moment_x_Nm=known.moment_x, target_moment_y_Nm=known.moment_y,
        )
        self.assertAlmostEqual(solved.axial_strain, 0.0002, places=10)
        self.assertAlmostEqual(solved.curvature_x, 0.0004, places=10)
        self.assertAlmostEqual(solved.curvature_y, -0.0003, places=10)

    def test_singular_geometry_and_invalid_tolerances_are_rejected(self):
        singular = FiberSection((
            Fiber(0.0, 0.0, 0.01, self.law),
            Fiber(0.0, 0.0, 0.02, self.law),
        ))
        with self.assertRaises(ValueError):
            solve_section_equilibrium(
                singular, target_axial_force_N=0.0,
                target_moment_x_Nm=1.0, target_moment_y_Nm=1.0,
            )
        with self.assertRaises(ValueError):
            solve_section_equilibrium(
                self.section, target_axial_force_N=0.0,
                target_moment_x_Nm=0.0, target_moment_y_Nm=0.0,
                force_tolerance_N=0.0,
            )

    def test_solver_rejects_non_finite_loads_and_iteration_limits(self):
        with self.assertRaises(ValueError):
            solve_section_equilibrium(
                self.section, target_axial_force_N=10**1000,
                target_moment_x_Nm=0.0, target_moment_y_Nm=0.0,
            )
        with self.assertRaises(ValueError):
            solve_section_equilibrium(
                self.section, target_axial_force_N=0.0,
                target_moment_x_Nm=0.0, target_moment_y_Nm=0.0,
                max_iterations=True,
            )

    def test_nonlinear_piecewise_response_converges_from_small_initial_state(self):
        law = StressStrainLaw(((-0.01, -180e6), (-0.002, -40e6),
                               (0.0, 0.0), (0.002, 40e6), (0.01, 180e6)))
        section = FiberSection((
            Fiber(-0.5, -0.5, 0.01, law),
            Fiber(0.5, -0.5, 0.01, law),
            Fiber(-0.5, 0.5, 0.01, law),
            Fiber(0.5, 0.5, 0.01, law),
        ))
        known = section.evaluate(axial_strain=0.0015, curvature_x=0.001, curvature_y=0.0008)
        solved = solve_section_equilibrium(
            section, target_axial_force_N=known.axial_force,
            target_moment_x_Nm=known.moment_x, target_moment_y_Nm=known.moment_y,
        )
        self.assertAlmostEqual(solved.response.axial_force, known.axial_force, delta=1e-3)
        self.assertAlmostEqual(solved.response.moment_x, known.moment_x, delta=1e-3)
        self.assertAlmostEqual(solved.response.moment_y, known.moment_y, delta=1e-3)


if __name__ == "__main__":
    unittest.main()
