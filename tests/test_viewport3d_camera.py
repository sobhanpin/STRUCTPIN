"""آزمون‌های هندسهٔ دوربین سه‌بعدی (بدون رابط کاربری)."""

import ast
import math
import pathlib
import unittest

from structpin import viewport3d as vp

ROOT = pathlib.Path(__file__).resolve().parents[1] / "src" / "structpin"


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


class BasisTest(unittest.TestCase):

    def test_basis_is_orthonormal_for_many_orientations(self):
        for az in (-170.0, -60.0, 0.0, 45.0, 135.0):
            for el in (-80.0, -20.0, 0.0, 30.0, 85.0):
                cam = vp.OrbitCamera((1.0, 2.0, 3.0), az, el, 10.0)
                right, up, fwd, _eye = cam.basis()
                for v in (right, up, fwd):
                    self.assertTrue(math.isclose(_dot(v, v), 1.0, rel_tol=1e-12))
                self.assertLess(abs(_dot(right, up)), 1e-12)
                self.assertLess(abs(_dot(right, fwd)), 1e-12)
                self.assertLess(abs(_dot(up, fwd)), 1e-12)

    def test_eye_lies_at_the_requested_distance_from_target(self):
        cam = vp.OrbitCamera((0.0, 0.0, 0.0), 30.0, 20.0, 7.5)
        eye = cam.eye()
        self.assertTrue(math.isclose(math.sqrt(_dot(eye, eye)), 7.5, rel_tol=1e-12))


class ProjectionTest(unittest.TestCase):

    def test_target_projects_to_the_centre_of_the_viewport(self):
        cam = vp.OrbitCamera((4.0, -2.0, 1.0), -60.0, 30.0, 12.0)
        x, y = vp.project((4.0, -2.0, 1.0), cam, 800, 600, 25.0)
        self.assertAlmostEqual(x, 400.0, places=9)
        self.assertAlmostEqual(y, 300.0, places=9)

    def test_scale_is_linear_in_pixels_per_unit(self):
        cam = vp.OrbitCamera((0.0, 0.0, 0.0), 10.0, 15.0, 9.0)
        p = (1.0, 0.5, 0.25)
        a = vp.project(p, cam, 800, 600, 10.0)
        b = vp.project(p, cam, 800, 600, 20.0)
        self.assertAlmostEqual(b[0] - 400.0, 2 * (a[0] - 400.0), places=9)
        self.assertAlmostEqual(b[1] - 300.0, 2 * (a[1] - 300.0), places=9)

    def test_upward_direction_moves_up_the_screen(self):
        cam = vp.OrbitCamera((0.0, 0.0, 0.0), 0.0, 0.0, 10.0)
        _, y_low = vp.project((0.0, 0.0, 0.0), cam, 800, 600, 10.0)
        _, y_high = vp.project((0.0, 0.0, 1.0), cam, 800, 600, 10.0)
        self.assertLess(y_high, y_low)

    def test_projection_refuses_nonpositive_viewport_or_scale(self):
        cam = vp.OrbitCamera((0.0, 0.0, 0.0), 0.0, 0.0, 10.0)
        with self.assertRaises(ValueError):
            vp.project((0.0, 0.0, 0.0), cam, 0, 600, 10.0)
        with self.assertRaises(ValueError):
            vp.project((0.0, 0.0, 0.0), cam, 800, 600, 0.0)


class FitTest(unittest.TestCase):

    def test_fitted_view_keeps_every_point_inside_the_viewport(self):
        pts = [(0.0, 0.0, 0.0), (6.0, 0.0, 0.0), (6.0, 4.0, 0.0), (0.0, 4.0, 3.0), (3.0, 2.0, 9.0)]
        cam = vp.fit_camera(pts, azimuth_deg=-40.0, elevation_deg=25.0)
        scale = vp.pixels_for_fit(cam, pts, 800, 600)
        for p in pts:
            x, y = vp.project(p, cam, 800, 600, scale)
            self.assertGreaterEqual(x, -1e-9)
            self.assertLessEqual(x, 800 + 1e-9)
            self.assertGreaterEqual(y, -1e-9)
            self.assertLessEqual(y, 600 + 1e-9)

    def test_fit_centres_the_model_bounding_box(self):
        pts = [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0)]
        cam = vp.fit_camera(pts)
        self.assertEqual(cam.target, (5.0, 0.0, 0.0))

    def test_fit_requires_points(self):
        with self.assertRaises(ValueError):
            vp.fit_camera([])

    def test_degenerate_single_point_still_yields_a_valid_camera(self):
        cam = vp.fit_camera([(2.0, 2.0, 2.0)])
        self.assertGreater(cam.distance, 0.0)


class GuardTest(unittest.TestCase):

    def test_elevation_beyond_safe_limit_is_refused(self):
        with self.assertRaises(ValueError):
            vp.OrbitCamera((0.0, 0.0, 0.0), 0.0, 90.0, 5.0)
        with self.assertRaises(ValueError):
            vp.OrbitCamera((0.0, 0.0, 0.0), 0.0, -95.0, 5.0)

    def test_nonpositive_or_nonfinite_camera_parameters_are_refused(self):
        with self.assertRaises(ValueError):
            vp.OrbitCamera((0.0, 0.0, 0.0), 0.0, 0.0, 0.0)
        with self.assertRaises(ValueError):
            vp.OrbitCamera((0.0, 0.0, 0.0), float("nan"), 0.0, 1.0)

    def test_module_is_independent_of_any_graphics_toolkit(self):
        tree = ast.parse((ROOT / "viewport3d.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.ImportFrom) and node.module:
                names.append(node.module)
            if isinstance(node, ast.Import):
                names.extend(a.name for a in node.names)
            for name in names:
                self.assertFalse(name.startswith(("tkinter", "structpin.ui", "PySide", "PyQt", "OpenGL")), name)


if __name__ == "__main__":
    unittest.main()
