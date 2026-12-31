import unittest

from structpin.design.concrete import (
    PolygonConcreteSection, StressStrainLaw, polygon_to_fiber_section,
    assess_polygon_mesh_convergence,
)


class PolygonFiberMeshingTests(unittest.TestCase):

    def setUp(self):
        self.law = StressStrainLaw(((-0.01, -200e6), (0.0, 0.0), (0.01, 200e6)))

    def test_rectangle_mesh_area_and_centroid_match_geometry(self):
        section = PolygonConcreteSection(((0.0, 0.0), (0.3, 0.0), (0.3, 0.5), (0.0, 0.5)))
        fibers = polygon_to_fiber_section(section, self.law, subdivisions=2)
        geometry = section.geometry()
        area = sum(fiber.area for fiber in fibers.fibers)
        x = sum(fiber.area * fiber.x for fiber in fibers.fibers) / area
        y = sum(fiber.area * fiber.y for fiber in fibers.fibers) / area
        self.assertAlmostEqual(area, geometry.concrete_area)
        self.assertAlmostEqual(x, geometry.concrete_centroid_x)
        self.assertAlmostEqual(y, geometry.concrete_centroid_y)

    def test_concave_l_section_is_triangulated_without_area_loss(self):
        section = PolygonConcreteSection((
            (0.0, 0.0), (2.0, 0.0), (2.0, 1.0),
            (1.0, 1.0), (1.0, 2.0), (0.0, 2.0),
        ))
        fibers = polygon_to_fiber_section(section, self.law, subdivisions=1)
        self.assertAlmostEqual(sum(f.area for f in fibers.fibers), 3.0)
        self.assertAlmostEqual(
            sum(f.area * f.x for f in fibers.fibers) / 3.0, 5.0 / 6.0,
        )
        self.assertAlmostEqual(
            sum(f.area * f.y for f in fibers.fibers) / 3.0, 5.0 / 6.0,
        )

    def test_generated_mesh_can_be_evaluated_by_the_fiber_solver(self):
        section = PolygonConcreteSection(((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)))
        fibers = polygon_to_fiber_section(section, self.law, subdivisions=2)
        response = fibers.evaluate(axial_strain=0.001)
        self.assertAlmostEqual(response.axial_force, 20e6, places=5)

    def test_refinement_increases_resolution_without_changing_area(self):
        section = PolygonConcreteSection(((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)))
        coarse = polygon_to_fiber_section(section, self.law, subdivisions=0)
        fine = polygon_to_fiber_section(section, self.law, subdivisions=3)
        self.assertEqual(len(fine.fibers), len(coarse.fibers) * 64)
        self.assertAlmostEqual(sum(f.area for f in fine.fibers), 1.0)

    def test_reinforced_polygon_uses_concrete_correction_and_steel_fiber(self):
        from structpin.design.concrete import ReinforcingBar
        bar = ReinforcingBar(0.5, 0.5, 0.1)
        section = PolygonConcreteSection(
            ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
            (bar,),
        )
        with self.assertRaises(ValueError):
            polygon_to_fiber_section(section, self.law)
        steel_law = StressStrainLaw(((-0.01, -2e9), (0.0, 0.0), (0.01, 2e9)))
        fibers = polygon_to_fiber_section(section, self.law, steel_law=steel_law, subdivisions=2)
        self.assertEqual(len(fibers.area_corrections), 1)
        self.assertAlmostEqual(fibers.area_corrections[0].area, bar.area)
        response = fibers.evaluate(axial_strain=0.001)
        expected = 20e6 * (1.0 - bar.area) + 200e6 * bar.area
        self.assertAlmostEqual(response.axial_force, expected, places=5)
        correction_states = [state for state in response.fiber_states
                             if state.contribution == "area_correction"]
        self.assertEqual(len(correction_states), 1)
        self.assertLess(correction_states[0].force, 0.0)

    def test_reinforced_polygon_mesh_flows_into_axial_equilibrium_solver(self):
        from structpin.design.concrete import ReinforcingBar, solve_axial_equilibrium
        section = PolygonConcreteSection(
            ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
            (ReinforcingBar(0.5, 0.5, 0.1),),
        )
        steel_law = StressStrainLaw(((-0.01, -2e9), (0.0, 0.0), (0.01, 2e9)))
        fibers = polygon_to_fiber_section(section, self.law, steel_law=steel_law, subdivisions=2)
        result = solve_axial_equilibrium(
            fibers, curvature_x=0.0005, target_axial_force_N=0.0,
            axial_strain_bounds=(-0.001, 0.001),
        )
        self.assertAlmostEqual(result.response.axial_force, 0.0, delta=1e-6)
        self.assertEqual(result.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")

    def test_mesh_convergence_report_tracks_refinement_and_stiffness(self):
        section = PolygonConcreteSection(((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)))
        report = assess_polygon_mesh_convergence(
            section, self.law, subdivisions=(0, 1, 2, 3),
            axial_strain=0.001, relative_tolerance=0.05,
        )
        self.assertEqual(report.subdivisions, (0, 1, 2, 3))
        self.assertEqual(report.relative_errors[0], None)
        self.assertLess(report.relative_errors[-1], report.relative_errors[1])
        self.assertTrue(report.converged)
        self.assertEqual(len(report.responses), 4)

    def test_mesh_convergence_uses_componentwise_errors_without_unit_masking(self):
        from structpin.design.concrete.meshing import _componentwise_relative_error
        previous = (1.0e12, 1.0, 0.0, 2.0e8)
        current = (1.0e12, 0.5, 0.0, 2.0e8)
        self.assertAlmostEqual(
            _componentwise_relative_error(previous, current), 0.5,
        )
        self.assertEqual(
            _componentwise_relative_error((0.0, 0.0), (0.0, 0.0)), 0.0,
        )
        with self.assertRaises(ValueError):
            _componentwise_relative_error((1.0,), (1.0, 2.0))

    def test_mesh_convergence_rejects_invalid_level_sequences_and_tolerance(self):
        section = PolygonConcreteSection(((0.0, 0.0), (1.0, 0.0), (0.0, 1.0)))
        for levels in ((1,), (2, 1), (0, 0), (0, 7), (False, 1)):
            with self.subTest(levels=levels):
                with self.assertRaises(ValueError):
                    assess_polygon_mesh_convergence(section, self.law, subdivisions=levels)
        with self.assertRaises(ValueError):
            assess_polygon_mesh_convergence(
                section, self.law, relative_tolerance=0.0,
            )

    def test_invalid_subdivision_or_law_is_rejected(self):
        section = PolygonConcreteSection(((0.0, 0.0), (1.0, 0.0), (0.0, 1.0)))
        for bad in (-1, 7, True, 1.5):
            with self.subTest(subdivisions=bad):
                with self.assertRaises(ValueError):
                    polygon_to_fiber_section(section, self.law, subdivisions=bad)
        with self.assertRaises(TypeError):
            polygon_to_fiber_section(section, object())


if __name__ == "__main__":
    unittest.main()
