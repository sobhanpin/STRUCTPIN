"""Tests for arbitrary-orientation flat triangular plate transformation."""
import math
import unittest

from structpin.fem.shell_flat import (
    flat_triangle_local_frame, flat_triangle_shell_transform,
    flat_triangle_shell_stiffness,
)
from structpin.model.structural_model import ModelError


class FlatTriangleShellTransformTest(unittest.TestCase):
    kw = dict(elastic_modulus=30e9, poisson_ratio=0.2, thickness=0.15)

    def test_local_frame_is_orthonormal_and_right_handed(self):
        points = ((1.0, 2.0, 3.0), (3.0, 3.0, 4.0), (0.0, 4.0, 5.0))
        _, ex, ey, normal, local = flat_triangle_local_frame(points)
        for v in (ex, ey, normal):
            self.assertAlmostEqual(math.sqrt(sum(x*x for x in v)), 1.0)
        self.assertAlmostEqual(sum(ex[i]*ey[i] for i in range(3)), 0.0)
        self.assertAlmostEqual(sum(ex[i]*normal[i] for i in range(3)), 0.0)
        self.assertAlmostEqual(sum(ey[i]*normal[i] for i in range(3)), 0.0)
        cross_xy = (ex[1]*ey[2]-ex[2]*ey[1], ex[2]*ey[0]-ex[0]*ey[2], ex[0]*ey[1]-ex[1]*ey[0])
        self.assertAlmostEqual(sum(cross_xy[i]*normal[i] for i in range(3)), 1.0, places=6)
        self.assertEqual(local[0], (0.0, 0.0))

    def test_transform_and_global_stiffness_shapes_symmetry(self):
        points = ((0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (0.0, 1.0, 0.0))
        t, _, _ = flat_triangle_shell_transform(points)
        k, _, _ = flat_triangle_shell_stiffness(points, **self.kw)
        self.assertEqual((len(t), len(t[0])), (15, 18))
        self.assertEqual((len(k), len(k[0])), (18, 18))
        for i in range(18):
            for j in range(18):
                self.assertTrue(math.isfinite(k[i][j]))
                self.assertAlmostEqual(k[i][j], k[j][i], delta=1e-8*max(1.0, abs(k[i][j])))

    def test_global_translation_has_zero_strain_energy(self):
        points = ((0.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 1.0))
        k, _, _ = flat_triangle_shell_stiffness(points, **self.kw)
        u = [0.0] * 18
        for n in range(3):
            u[6*n:6*n+3] = [1.2, -3.4, 5.6]
        ku = [sum(k[i][j]*u[j] for j in range(18)) for i in range(18)]
        energy = sum(u[i]*ku[i] for i in range(18))
        self.assertAlmostEqual(energy, 0.0, delta=1e-5)

    def test_degenerate_and_nonfinite_geometry_rejected(self):
        with self.assertRaises(ModelError):
            flat_triangle_local_frame(((0,0,0),(1,0,0),(2,0,0)))
        with self.assertRaises(ModelError):
            flat_triangle_local_frame(((0,0,0),(1,0,0),(0,float("nan"),0)))


if __name__ == "__main__":
    unittest.main()
