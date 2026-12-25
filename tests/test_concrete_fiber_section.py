import unittest

from structpin.design.concrete.fiber_section import Fiber, FiberSection, StressStrainLaw


class FiberSectionTests(unittest.TestCase):
    def setUp(self):
        self.law = StressStrainLaw(((-0.01, -200e6), (0.0, 0.0), (0.01, 200e6)))

    def test_piecewise_linear_interpolation(self):
        self.assertAlmostEqual(self.law.stress(0.005), 100e6)
        self.assertAlmostEqual(self.law.stress(0.0), 0.0)

    def test_out_of_range_strain_is_rejected(self):
        with self.assertRaises(ValueError):
            self.law.stress(0.02)

    def test_pure_axial_strain_resultant(self):
        section = FiberSection((Fiber(0.0, 0.0, 0.01, self.law),
                                Fiber(0.0, 0.5, 0.01, self.law)))
        result = section.evaluate(axial_strain=0.001)
        self.assertAlmostEqual(result.axial_force, 400000.0)
        self.assertAlmostEqual(result.moment_x, 100000.0)
        self.assertAlmostEqual(result.moment_y, 0.0)

    def test_symmetric_pure_bending_has_zero_axial_force(self):
        section = FiberSection((Fiber(0.0, -0.5, 0.01, self.law),
                                Fiber(0.0, 0.5, 0.01, self.law)))
        result = section.evaluate(axial_strain=0.0, curvature_x=0.001)
        self.assertAlmostEqual(result.axial_force, 0.0)
        self.assertAlmostEqual(result.moment_x, 100000.0)
        self.assertAlmostEqual(result.moment_y, 0.0)

    def test_material_law_requires_strictly_increasing_strain(self):
        with self.assertRaises(ValueError):
            StressStrainLaw(((0.0, 0.0), (0.0, 10.0)))

    def test_section_rejects_empty_or_invalid_fibers(self):
        with self.assertRaises(ValueError):
            FiberSection(())
        with self.assertRaises(TypeError):
            FiberSection((object(),))


if __name__ == "__main__":
    unittest.main()
