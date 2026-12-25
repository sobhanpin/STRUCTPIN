import unittest

from structpin.design.concrete.fiber_section import (
    Fiber, FiberCorrection, FiberSection, NeutralAxis, StressStrainLaw,
    neutral_axis_from_strain_plane,
)


class FiberSectionTests(unittest.TestCase):
    def setUp(self):
        self.law = StressStrainLaw(((-0.01, -200e6), (0.0, 0.0), (0.01, 200e6)))

    def test_piecewise_linear_interpolation(self):
        self.assertAlmostEqual(self.law.stress(0.005), 100e6)
        self.assertAlmostEqual(self.law.stress(0.0), 0.0)

    def test_arbitrarily_large_integer_inputs_are_rejected_cleanly(self):
        with self.assertRaises(ValueError):
            Fiber(10**1000, 0.0, 0.01, self.law)
        with self.assertRaises(ValueError):
            StressStrainLaw(((0.0, 0.0), (10**1000, 1.0)))

    def test_out_of_range_strain_is_rejected(self):
        with self.assertRaises(ValueError):
            self.law.stress(0.02)

    def test_piecewise_tangent_selects_side_at_kink(self):
        law = StressStrainLaw(((-0.01, -100.0), (0.0, 0.0), (0.01, 200.0)))
        self.assertAlmostEqual(law.tangent_modulus(0.0, side="left"), 10000.0)
        self.assertAlmostEqual(law.tangent_modulus(0.0, side="right"), 20000.0)
        with self.assertRaises(ValueError):
            law.tangent_modulus(0.0, side="middle")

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

    def test_second_axis_sign_matches_moment_conjugacy(self):
        section = FiberSection((Fiber(0.4, 0.2, 0.01, self.law),))
        result = section.evaluate(
            axial_strain=0.0001, curvature_x=0.0002, curvature_y=0.0003,
            reference_x=0.1, reference_y=0.1,
        )
        self.assertAlmostEqual(result.fiber_states[0].strain, 0.00003)
        self.assertAlmostEqual(result.axial_force, 6000.0)
        self.assertAlmostEqual(result.moment_x, 600.0)
        self.assertAlmostEqual(result.moment_y, -1800.0)

    def test_tangent_stiffness_is_symmetric_and_matches_single_fiber(self):
        area = 0.01
        dx, dy = 0.3, -0.2
        section = FiberSection((Fiber(dx, dy, area, self.law),))
        result = section.evaluate(axial_strain=0.001)
        b = (1.0, dy, -dx)
        expected = 20e9 * area
        for row in range(3):
            for column in range(3):
                self.assertAlmostEqual(
                    result.tangent_stiffness[row][column],
                    expected * b[row] * b[column],
                )
                self.assertAlmostEqual(
                    result.tangent_stiffness[row][column],
                    result.tangent_stiffness[column][row],
                )

    def test_area_correction_replaces_displaced_concrete_with_steel(self):
        steel_law = StressStrainLaw(((-0.01, -2e9), (0.0, 0.0), (0.01, 2e9)))
        section = FiberSection(
            (Fiber(0.0, 0.0, 1.0, self.law), Fiber(0.0, 0.0, 0.1, steel_law)),
            (FiberCorrection(0.0, 0.0, 0.1, self.law),),
        )
        result = section.evaluate(axial_strain=0.001)
        self.assertAlmostEqual(result.axial_force, 38e6, places=5)
        self.assertAlmostEqual(result.tangent_stiffness[0][0], 38e9, places=3)
        self.assertEqual(result.fiber_states[-1].contribution, "area_correction")
        self.assertAlmostEqual(result.fiber_states[-1].force, -2e6, places=5)
        self.assertAlmostEqual(result.fiber_states[-1].x, 0.0)
        self.assertAlmostEqual(result.fiber_states[-1].y, 0.0)
        self.assertAlmostEqual(result.fiber_states[-1].area, 0.1)
        self.assertAlmostEqual(result.fiber_states[-1].signed_area, -0.1)
        self.assertEqual(result.fiber_states[1].area_sign, 1)
        self.assertAlmostEqual(result.fiber_states[1].signed_area, 0.1)

    def test_area_correction_response_is_invariant_to_reference_origin_shift(self):
        steel_law = StressStrainLaw(((-0.01, -2e9), (0.0, 0.0), (0.01, 2e9)))
        section = FiberSection(
            (
                Fiber(-0.2, -0.1, 0.02, self.law),
                Fiber(0.3, 0.4, 0.01, steel_law),
            ),
            (FiberCorrection(0.1, -0.3, 0.005, self.law),),
        )
        eps0, kx, ky = 0.0002, 0.0004, -0.0003
        old_x, old_y = 0.05, -0.02
        new_x, new_y = -0.07, 0.08
        dx, dy = new_x - old_x, new_y - old_y
        original = section.evaluate(
            axial_strain=eps0, curvature_x=kx, curvature_y=ky,
            reference_x=old_x, reference_y=old_y,
        )
        shifted = section.evaluate(
            axial_strain=eps0 + kx * dy - ky * dx,
            curvature_x=kx, curvature_y=ky,
            reference_x=new_x, reference_y=new_y,
        )
        for before, after in zip(original.fiber_states, shifted.fiber_states):
            self.assertAlmostEqual(before.strain, after.strain)
            self.assertAlmostEqual(before.force, after.force)
            self.assertEqual(before.contribution, after.contribution)
        self.assertAlmostEqual(shifted.axial_force, original.axial_force)
        self.assertAlmostEqual(shifted.moment_x, original.moment_x - original.axial_force * dy)
        self.assertAlmostEqual(shifted.moment_y, original.moment_y + original.axial_force * dx)

    def test_neutral_axis_for_uniaxial_and_biaxial_strain_planes(self):
        axis = neutral_axis_from_strain_plane(
            0.0004, 0.002, 0.0, reference_x=1.0, reference_y=2.0,
        )
        self.assertIsInstance(axis, NeutralAxis)
        self.assertAlmostEqual(axis.point_x, 1.0)
        self.assertAlmostEqual(axis.point_y, 1.8)
        self.assertAlmostEqual(axis.normal_x, 0.0)
        self.assertAlmostEqual(axis.normal_y, 1.0)

        biaxial = neutral_axis_from_strain_plane(0.0002, 0.003, 0.004)
        self.assertAlmostEqual(
            0.0002 + 0.003 * biaxial.point_y - 0.004 * biaxial.point_x, 0.0,
        )
        self.assertAlmostEqual(biaxial.curvature_magnitude, 0.005)

    def test_neutral_axis_is_not_unique_for_uniform_strain_and_rejects_non_finite(self):
        self.assertIsNone(neutral_axis_from_strain_plane(0.001, 0.0, 0.0))
        with self.assertRaises(ValueError):
            neutral_axis_from_strain_plane(0.0, float("inf"), 0.0)

    def test_area_corrections_cannot_remove_the_entire_positive_section(self):
        with self.assertRaises(ValueError):
            FiberSection(
                (Fiber(0.0, 0.0, 0.1, self.law),),
                (FiberCorrection(0.0, 0.0, 0.1, self.law),),
            )

    def test_area_correction_requires_positive_area_and_material_law(self):
        with self.assertRaises(ValueError):
            FiberCorrection(0.0, 0.0, -0.1, self.law)
        with self.assertRaises(TypeError):
            FiberCorrection(0.0, 0.0, 0.1, object())
        with self.assertRaises(TypeError):
            FiberSection((Fiber(0.0, 0.0, 1.0, self.law),), (object(),))

    def test_section_rejects_empty_or_invalid_fibers(self):
        with self.assertRaises(ValueError):
            FiberSection(())
        with self.assertRaises(TypeError):
            FiberSection((object(),))


    def test_unrepresentable_strain_or_stress_spans_are_rejected(self):
        with self.assertRaises(ValueError):
            StressStrainLaw(((-1e308, -1.0), (1e308, 1.0)))
        with self.assertRaises(ValueError):
            StressStrainLaw(((-0.01, -1e308), (0.01, 1e308)))

    def test_large_but_representable_stress_strain_interval_interpolates_correctly(self):
        law = StressStrainLaw(((-1e307, -1e307), (1e307, 1e307)))
        self.assertAlmostEqual(law.stress(0.0), 0.0)
        self.assertAlmostEqual(law.tangent_modulus(0.0), 1.0)

    def test_non_finite_piecewise_tangent_is_rejected_at_construction(self):
        with self.assertRaises(ValueError):
            StressStrainLaw(((-1.0, -1e308), (1.0, 1e308)))

    def test_overflowing_fiber_force_is_rejected(self):
        law = StressStrainLaw(((-1.0, 1e308), (1.0, 1e308)))
        section = FiberSection((Fiber(0.0, 0.0, 10.0, law),))
        with self.assertRaises(ValueError):
            section.evaluate(axial_strain=0.0)

    def test_overflowing_section_resultant_sum_is_rejected(self):
        law = StressStrainLaw(((-1.0, 1e308), (1.0, 1e308)))
        section = FiberSection((Fiber(0.0, 0.0, 1.0, law),
                                Fiber(0.0, 0.0, 1.0, law)))
        with self.assertRaises(ValueError):
            section.evaluate(axial_strain=0.0)


    def test_reference_origin_shift_preserves_fiber_strains_and_transforms_moments(self):
        section = FiberSection((
            Fiber(-0.2, -0.1, 0.01, self.law),
            Fiber(0.3, 0.4, 0.02, self.law),
            Fiber(0.1, -0.3, 0.015, self.law),
        ))
        eps0, kx, ky = 0.0002, 0.0004, -0.0003
        old_x, old_y = 0.05, -0.02
        new_x, new_y = -0.07, 0.08
        original = section.evaluate(
            axial_strain=eps0, curvature_x=kx, curvature_y=ky,
            reference_x=old_x, reference_y=old_y,
        )
        shifted_eps0 = eps0 + kx * (new_y - old_y) - ky * (new_x - old_x)
        shifted = section.evaluate(
            axial_strain=shifted_eps0, curvature_x=kx, curvature_y=ky,
            reference_x=new_x, reference_y=new_y,
        )

        for before, after in zip(original.fiber_states, shifted.fiber_states):
            self.assertAlmostEqual(before.strain, after.strain)
            self.assertAlmostEqual(before.stress, after.stress)
            self.assertAlmostEqual(before.force, after.force)
        self.assertAlmostEqual(shifted.axial_force, original.axial_force)
        self.assertAlmostEqual(
            shifted.moment_x,
            original.moment_x - original.axial_force * (new_y - old_y),
        )
        self.assertAlmostEqual(
            shifted.moment_y,
            original.moment_y + original.axial_force * (new_x - old_x),
        )


    def test_tangent_stiffness_transforms_with_reference_origin(self):
        section = FiberSection(
            (
                Fiber(-0.2, -0.1, 0.01, self.law),
                Fiber(0.3, 0.4, 0.02, self.law),
                Fiber(0.1, -0.3, 0.015, self.law),
            ),
            (FiberCorrection(0.0, 0.2, 0.005, self.law),),
        )
        eps0, kx, ky = 0.0002, 0.0004, -0.0003
        old_x, old_y = 0.05, -0.02
        new_x, new_y = -0.07, 0.08
        dx, dy = new_x - old_x, new_y - old_y
        shifted_eps0 = eps0 + kx * dy - ky * dx
        old = section.evaluate(axial_strain=eps0, curvature_x=kx, curvature_y=ky,
                               reference_x=old_x, reference_y=old_y)
        new = section.evaluate(axial_strain=shifted_eps0, curvature_x=kx, curvature_y=ky,
                               reference_x=new_x, reference_y=new_y)
        inverse = ((1.0, -dy, dx), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
        inverse_transpose = tuple(tuple(inverse[j][i] for j in range(3)) for i in range(3))

        def multiply(left, right):
            return tuple(tuple(sum(left[i][k] * right[k][j] for k in range(3))
                               for j in range(3)) for i in range(3))

        expected = multiply(multiply(inverse_transpose, old.tangent_stiffness), inverse)
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(new.tangent_stiffness[i][j], expected[i][j], places=7)


if __name__ == "__main__":
    unittest.main()
