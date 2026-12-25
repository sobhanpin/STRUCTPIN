import unittest

from structpin.design.concrete import (
    PolygonConcreteSection, StressStrainLaw, polygon_to_fiber_section,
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

    def test_reinforced_polygon_is_rejected_to_prevent_double_counting(self):
        from structpin.design.concrete import ReinforcingBar
        section = PolygonConcreteSection(
            ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
            (ReinforcingBar(0.5, 0.5, 0.1),),
        )
        with self.assertRaises(ValueError):
            polygon_to_fiber_section(section, self.law)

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
