import math
import unittest

from structpin.design.concrete import ReinforcingBar, RectangularConcreteSection, PolygonConcreteSection


class PolygonConcreteSectionTests(unittest.TestCase):

    def test_polygon_rectangle_matches_existing_rectangle_model(self):
        polygon = PolygonConcreteSection(((0.0, 0.0), (0.3, 0.0), (0.3, 0.5), (0.0, 0.5))).geometry()
        rectangle = RectangularConcreteSection(0.3, 0.5).geometry()
        self.assertAlmostEqual(polygon.concrete_area, rectangle.concrete_area)
        self.assertAlmostEqual(polygon.concrete_centroid_x, rectangle.concrete_centroid_x)
        self.assertAlmostEqual(polygon.concrete_centroid_y, rectangle.concrete_centroid_y)
        self.assertAlmostEqual(polygon.concrete_ixx, rectangle.concrete_ixx)
        self.assertAlmostEqual(polygon.concrete_iyy, rectangle.concrete_iyy)
        self.assertAlmostEqual(polygon.concrete_ixy, rectangle.concrete_ixy)

    def test_concave_l_section_area_and_centroid(self):
        section = PolygonConcreteSection((
            (0.0, 0.0), (2.0, 0.0), (2.0, 1.0),
            (1.0, 1.0), (1.0, 2.0), (0.0, 2.0),
        ))
        result = section.geometry()
        self.assertAlmostEqual(result.concrete_area, 3.0)
        self.assertAlmostEqual(result.concrete_centroid_x, 5.0 / 6.0)
        self.assertAlmostEqual(result.concrete_centroid_y, 5.0 / 6.0)

    def test_large_coordinate_translation_preserves_polygon_properties(self):
        vertices = ((0.0, 0.0), (2.0, 0.0), (2.0, 1.0),
                    (1.0, 1.0), (1.0, 2.0), (0.0, 2.0))
        base = PolygonConcreteSection(vertices).geometry()
        shifted = PolygonConcreteSection(
            tuple((x + 1e9, y - 1e9) for x, y in vertices)
        ).geometry()
        self.assertAlmostEqual(shifted.concrete_area, base.concrete_area)
        self.assertAlmostEqual(shifted.concrete_centroid_x - 1e9, base.concrete_centroid_x)
        self.assertAlmostEqual(shifted.concrete_centroid_y + 1e9, base.concrete_centroid_y)
        self.assertAlmostEqual(shifted.concrete_ixx, base.concrete_ixx, places=7)
        self.assertAlmostEqual(shifted.concrete_iyy, base.concrete_iyy, places=7)
        self.assertAlmostEqual(shifted.concrete_ixy, base.concrete_ixy, places=7)

    def test_clockwise_and_counterclockwise_vertex_orders_match(self):
        ccw = PolygonConcreteSection(((0.0, 0.0), (2.0, 0.0), (2.0, 1.0),
                                      (1.0, 1.0), (1.0, 2.0), (0.0, 2.0))).geometry()
        cw = PolygonConcreteSection(tuple(reversed((
            (0.0, 0.0), (2.0, 0.0), (2.0, 1.0),
            (1.0, 1.0), (1.0, 2.0), (0.0, 2.0),
        )))).geometry()
        self.assertAlmostEqual(ccw.concrete_area, cw.concrete_area)
        self.assertAlmostEqual(ccw.concrete_ixx, cw.concrete_ixx)
        self.assertAlmostEqual(ccw.concrete_iyy, cw.concrete_iyy)
        self.assertAlmostEqual(ccw.concrete_ixy, cw.concrete_ixy)

    def test_polygon_reinforcement_is_subtracted_from_concrete(self):
        bar = ReinforcingBar(0.5, 0.5, 0.1)
        result = PolygonConcreteSection(
            ((0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)), (bar,)
        ).geometry()
        self.assertAlmostEqual(result.steel_area, bar.area)
        self.assertAlmostEqual(result.concrete_area, 4.0 - bar.area)
        self.assertGreater(result.steel_ixx, 0.0)

    def test_bar_outside_concave_region_or_crossing_boundary_is_rejected(self):
        vertices = ((0.0, 0.0), (2.0, 0.0), (2.0, 1.0),
                    (1.0, 1.0), (1.0, 2.0), (0.0, 2.0))
        with self.assertRaises(ValueError):
            PolygonConcreteSection(vertices, (ReinforcingBar(1.5, 1.5, 0.1),))
        with self.assertRaises(ValueError):
            PolygonConcreteSection(((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)),
                                   (ReinforcingBar(0.05, 0.5, 0.2),))

    def test_polygon_vertex_shape_and_extreme_coordinates_are_rejected(self):
        with self.assertRaises(ValueError):
            PolygonConcreteSection(((0.0, 0.0, 1.0), (1.0, 0.0), (0.0, 1.0)))
        with self.assertRaises(ValueError):
            PolygonConcreteSection(((0.0, 0.0), (10**1000, 0.0), (0.0, 1.0)))

    def test_adjacent_polygon_edges_cannot_reverse_over_each_other(self):
        with self.assertRaises(ValueError):
            PolygonConcreteSection(((0.0, 0.0), (2.0, 0.0), (1.0, 0.0),
                                     (1.0, 1.0), (0.0, 1.0)))

    def test_self_intersecting_and_degenerate_polygons_are_rejected(self):
        with self.assertRaises(ValueError):
            PolygonConcreteSection(((0.0, 0.0), (1.0, 1.0), (0.0, 1.0), (1.0, 0.0)))
        with self.assertRaises(ValueError):
            PolygonConcreteSection(((0.0, 0.0), (1.0, 0.0), (2.0, 0.0)))

    def test_duplicate_or_overlapping_reinforcement_is_rejected(self):
        vertices = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        with self.assertRaises(ValueError):
            PolygonConcreteSection(vertices, (
                ReinforcingBar(0.3, 0.3, 0.1), ReinforcingBar(0.35, 0.3, 0.1),
            ))

class ConcreteSectionGeometryTests(unittest.TestCase):
    def test_plain_rectangle_matches_centroid_and_inertias(self):
        result = RectangularConcreteSection(0.3, 0.5).geometry()
        self.assertAlmostEqual(result.concrete_area, 0.15)
        self.assertAlmostEqual(result.concrete_centroid_x, 0.15)
        self.assertAlmostEqual(result.concrete_centroid_y, 0.25)
        self.assertAlmostEqual(result.concrete_ixx, 0.3 * 0.5 ** 3 / 12.0)
        self.assertAlmostEqual(result.concrete_iyy, 0.5 * 0.3 ** 3 / 12.0)
        self.assertEqual(result.steel_area, 0.0)

    def test_symmetric_reinforcement_preserves_centroid_and_product_inertia(self):
        bars = (
            ReinforcingBar(0.05, 0.05, 0.016),
            ReinforcingBar(0.25, 0.05, 0.016),
            ReinforcingBar(0.05, 0.45, 0.016),
            ReinforcingBar(0.25, 0.45, 0.016),
        )
        result = RectangularConcreteSection(0.3, 0.5, bars).geometry()
        self.assertAlmostEqual(result.concrete_centroid_x, 0.15)
        self.assertAlmostEqual(result.concrete_centroid_y, 0.25)
        self.assertAlmostEqual(result.concrete_ixy, 0.0, places=12)
        self.assertAlmostEqual(result.steel_centroid_x, 0.15)
        self.assertAlmostEqual(result.steel_centroid_y, 0.25)
        self.assertAlmostEqual(result.steel_ixy, 0.0, places=12)

    def test_asymmetric_reinforcement_shifts_concrete_and_steel_centroids(self):
        result = RectangularConcreteSection(
            0.3, 0.5, (ReinforcingBar(0.05, 0.05, 0.02),)
        ).geometry()
        self.assertGreater(result.concrete_centroid_x, 0.15)
        self.assertGreater(result.concrete_centroid_y, 0.25)
        self.assertAlmostEqual(result.steel_centroid_x, 0.05)
        self.assertAlmostEqual(result.steel_centroid_y, 0.05)

    def test_outside_and_overlapping_bars_are_rejected(self):
        with self.assertRaises(ValueError):
            RectangularConcreteSection(0.3, 0.5, (ReinforcingBar(0.01, 0.25, 0.04),))
        with self.assertRaises(ValueError):
            RectangularConcreteSection(
                0.3, 0.5,
                (ReinforcingBar(0.1, 0.1, 0.02), ReinforcingBar(0.11, 0.1, 0.02)),
            )

    def test_large_finite_bar_coordinates_still_detect_overlap(self):
        # Squaring both distances overflowed to infinity and previously hid the overlap.
        with self.assertRaises(ValueError):
            RectangularConcreteSection(
                1.7e308, 1.7e308,
                (
                    ReinforcingBar(0.5e308, 0.5e308, 1.0e308),
                    ReinforcingBar(1.2e308, 0.5e308, 1.0e308),
                ),
            )

    def test_large_but_representable_bar_properties_avoid_intermediate_overflow(self):
        bar = ReinforcingBar(0.0, 0.0, 1e77)
        self.assertTrue(math.isfinite(bar.area))
        ix, iy = bar.centroidal_inertia
        self.assertTrue(math.isfinite(ix))
        self.assertTrue(math.isfinite(iy))
        self.assertAlmostEqual(ix, (math.pi / 64.0) * 1e308)

    def test_large_but_representable_rectangle_inertia_avoids_intermediate_overflow(self):
        result = RectangularConcreteSection(1e3, 1e102).geometry()
        self.assertTrue(math.isfinite(result.concrete_ixx))
        self.assertAlmostEqual(result.concrete_ixx, (1e3 / 12.0) * 1e306)

    def test_invalid_dimensions_and_bar_types_are_rejected(self):
        for width, height in ((0.0, 0.5), (0.3, -0.5), (math.inf, 0.5)):
            with self.assertRaises(ValueError):
                RectangularConcreteSection(width, height)
        with self.assertRaises(TypeError):
            RectangularConcreteSection(0.3, 0.5, (object(),))

    def test_centered_bar_subtracts_its_own_inertia_from_concrete(self):
        diameter = 0.02
        result = RectangularConcreteSection(
            0.3, 0.5, (ReinforcingBar(0.15, 0.25, diameter),)
        ).geometry()
        bar_inertia = math.pi * diameter ** 4 / 64.0
        self.assertAlmostEqual(result.concrete_ixx, 0.3 * 0.5 ** 3 / 12.0 - bar_inertia)
        self.assertAlmostEqual(result.concrete_iyy, 0.5 * 0.3 ** 3 / 12.0 - bar_inertia)
        self.assertAlmostEqual(result.steel_ixx, bar_inertia)
        self.assertAlmostEqual(result.steel_iyy, bar_inertia)

    def test_overflowing_bar_area_and_inertia_are_rejected(self):
        bar = ReinforcingBar(0.0, 0.0, 1e200)
        with self.assertRaises(ValueError):
            _ = bar.area
        with self.assertRaises(ValueError):
            _ = bar.centroidal_inertia

    def test_overflowing_section_geometry_is_rejected(self):
        section = RectangularConcreteSection(1e200, 1e200)
        with self.assertRaises(ValueError):
            section.geometry()

    def test_arbitrarily_large_integer_dimensions_are_rejected_cleanly(self):
        with self.assertRaises(ValueError):
            RectangularConcreteSection(10**1000, 1.0)
        with self.assertRaises(ValueError):
            ReinforcingBar(0.0, 0.0, 10**1000)

    def test_overflowing_section_inertia_is_rejected_without_overflow_error(self):
        for width, height in ((1e-200, 1e200), (1e200, 1e-200)):
            with self.subTest(width=width, height=height):
                section = RectangularConcreteSection(width, height)
                with self.assertRaises(ValueError):
                    section.geometry()

    def test_bar_contact_with_boundary_is_allowed(self):
        result = RectangularConcreteSection(
            0.3, 0.5, (ReinforcingBar(0.01, 0.01, 0.02),)
        ).geometry()
        self.assertGreater(result.concrete_area, 0.0)


    def test_asymmetric_diagonal_bars_have_independent_product_inertia_signs(self):
        diameter = 0.02
        bars = (
            ReinforcingBar(0.05, 0.05, diameter),
            ReinforcingBar(0.25, 0.45, diameter),
        )
        result = RectangularConcreteSection(0.3, 0.5, bars).geometry()

        bar_area = math.pi * diameter ** 2 / 4.0
        bar_own_inertia = math.pi * diameter ** 4 / 64.0
        steel_product = 2.0 * bar_area * 0.1 * 0.2
        steel_second_x = 2.0 * (bar_own_inertia + bar_area * 0.2 ** 2)
        steel_second_y = 2.0 * (bar_own_inertia + bar_area * 0.1 ** 2)

        self.assertAlmostEqual(result.steel_ixy, steel_product)
        self.assertAlmostEqual(result.concrete_ixy, -steel_product)
        self.assertAlmostEqual(
            result.steel_ixx + result.concrete_ixx,
            0.3 * 0.5 ** 3 / 12.0,
        )
        self.assertAlmostEqual(
            result.steel_iyy + result.concrete_iyy,
            0.5 * 0.3 ** 3 / 12.0,
        )
        self.assertAlmostEqual(result.steel_ixx, steel_second_x)
        self.assertAlmostEqual(result.steel_iyy, steel_second_y)


if __name__ == "__main__":
    unittest.main()
