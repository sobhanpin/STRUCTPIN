"""هندسهٔ نمودار نیروهای داخلی در فضا: جهت ordinate، مقیاس، و تعیین‌کنندگی بیشینه (بدون Qt)."""

import math
import unittest

from structpin.gui import scene
from structpin.services.member_diagrams import governing, plane_series


def _station(x, side, V_y=0.0, V_z=0.0, M_z=0.0, M_y=0.0):
    return {"x": x, "side": side, "N": 0.0, "Vy": V_y, "Vz": V_z, "T": 0.0, "My": M_y, "Mz": M_z}


class DiagramGeometryTest(unittest.TestCase):

    def test_xz_plane_ordinate_follows_local_z_for_member_along_x(self):
        series = plane_series([_station(0.0, "left", V_z=1000.0), _station(2.0, "left", V_z=1000.0)], "xz")
        scale = 0.5
        pts, base = scene.diagram_points((0.0, 0.0, 0.0), (4.0, 0.0, 0.0), series, "xz", "V", scale)
        for x, y, z in pts:
            self.assertAlmostEqual(y, 0.0, places=12)
            self.assertAlmostEqual(z, 500.0, places=9)
        self.assertEqual(base, ((0.0, 0.0, 0.0), (4.0, 0.0, 0.0)))

    def test_xy_plane_moment_uses_local_y_and_positive_sign(self):
        series = plane_series([_station(0.0, "left", M_z=2000.0), _station(4.0, "left", M_z=0.0)], "xy")
        pts, _ = scene.diagram_points((0.0, 0.0, 0.0), (4.0, 0.0, 0.0), series, "xy", "M", 1e-3)
        self.assertAlmostEqual(pts[0][1], 2.0, places=9)
        self.assertAlmostEqual(pts[0][2], 0.0, places=12)

    def test_xz_moment_is_negated_sagging_convention(self):
        series = plane_series([_station(2.0, "left", M_y=-2000.0)], "xz")
        self.assertAlmostEqual(series[0][3], 2000.0, places=9)
        pts, _ = scene.diagram_points((0.0, 0.0, 0.0), (4.0, 0.0, 0.0), series, "xz", "M", 1e-3)
        self.assertAlmostEqual(pts[0][2], 2.0, places=9)

    def test_ordinate_direction_is_perpendicular_to_member_for_any_orientation(self):
        for p_j in ((0.0, 4.0, 0.0), (3.0, 4.0, 0.0), (0.0, 0.0, 5.0)):
            series = plane_series([_station(1.0, "left", V_z=1000.0)], "xz")
            pts, _ = scene.diagram_points((0.0, 0.0, 0.0), p_j, series, "xz", "V", 1.0)
            d = [b - a for a, b in zip((0.0, 0.0, 0.0), p_j)]
            L = math.sqrt(sum(c * c for c in d))
            station_fraction = 1.0 / L          # station at x = 1 m along the member
            base = [station_fraction * c for c in d]
            offset = [a - b for a, b in zip(pts[0], base)]
            dot = sum(o * c for o, c in zip(offset, d))
            self.assertAlmostEqual(dot, 0.0, places=9)
            self.assertAlmostEqual(math.sqrt(sum(o * o for o in offset)), 1000.0, places=6)

    def test_scale_fits_largest_value_to_a_fraction_of_extent(self):
        s = scene.diagram_scale(2000.0, 10.0, 1.0)
        self.assertAlmostEqual(s * 2000.0, scene.DIAGRAM_EXTENT_FRACTION * 10.0, places=12)
        self.assertAlmostEqual(scene.diagram_scale(2000.0, 10.0, 2.0) / s, 2.0, places=12)

    def test_zero_forces_draw_no_diagram(self):
        self.assertEqual(scene.diagram_scale(0.0, 10.0), 0.0)

    def test_invalid_scale_inputs_are_refused(self):
        with self.assertRaises(ValueError):
            scene.diagram_scale(1.0, 10.0, 0.0)
        with self.assertRaises(ValueError):
            scene.diagram_scale(1.0, 10.0, float("nan"))
        with self.assertRaises(ValueError):
            scene.diagram_points((0, 0, 0), (1, 0, 0), [], "yz", "V", 1.0)
        with self.assertRaises(ValueError):
            scene.diagram_points((0, 0, 0), (1, 0, 0), [], "xy", "N", 1.0)

    def test_governing_location_and_side_are_reported(self):
        series = plane_series([_station(0.0, "left", V_z=100.0),
                               _station(1.5, "left", V_z=800.0),
                               _station(1.5, "right", V_z=300.0)], "xz")
        g = governing(series)
        self.assertEqual(g["max_abs_shear"], 800.0)
        self.assertEqual(g["shear_at_x"], 1.5)
        self.assertEqual(g["shear_side"], "left")


if __name__ == "__main__":
    unittest.main()
