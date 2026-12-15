"""تست‌های مستقل تحلیل طیف پاسخ Frame3D (مرجع: روابط بسته، شکل‌مود تحلیلی طره، خواص CQC).

واحدها: m، kg، N، s، m/s². ضریب مشارکت جرمی Γ = ∫ρAφ dx و جرم مؤثر Γ² (φ جرم‌نرمال).
شکل‌مود تحلیلی طرهٔ گیردار-آزاد: φ(x) = cosh βx − cos βx − σ(sinh βx − sin βx)،
    β₁L = 1.875104069،  σ = (cosh β₁L + cos β₁L)/(sinh β₁L + sin β₁L)،  ω₁² = β₁⁴ EI/(ρAL⁴).

محدودیت تست SDOF: موتور فریم لامپ‌ماس و فنر ندارد؛ کرنل SDOF (جرم واحد) مستقیماً بررسی می‌شود.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_spectrum.py" -v
"""

import math
import unittest

from structpin.fem.frame3d_spectrum import (
    ResponseSpectrum,
    cqc_coefficient,
    modal_combine,
    solve_space_frame_spectrum,
)
from structpin.model.space_model import SpaceModel

E, NU, RHO = 2.0e11, 0.3, 7800.0
A, L = 0.01, 3.0
R = 1e-3 * L            # مقطع لاغر: حد Euler-Bernoulli (اثر اینرسی دورانی ناچیز)
I = A * R * R
B1L = 1.875104069
N_CANT = 16


def _cantilever(n=N_CANT, planar=True):
    m = SpaceModel("cant")
    m.add_material("s", E, NU, 0.0, RHO)
    m.add_section("S", A, I, I, 2 * I)
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, True, True)
    if planar:
        for k in range(1, n + 1):
            m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    return m


def _exact_mode():
    """(φ نرمال‌شده، ω₁، Γ، کسر جرم مؤثر) از شکل مود تحلیلی طره."""
    s = (math.cosh(B1L) + math.cos(B1L)) / (math.sinh(B1L) + math.sin(B1L))

    def raw(x):
        b = B1L * x / L
        return math.cosh(b) - math.cos(b) - s * (math.sinh(b) - math.sin(b))

    N = 4000
    h = L / N
    xs = [i * h for i in range(N + 1)]

    def simpson(f):
        return h / 3 * (f(xs[0]) + f(xs[-1]) + 4 * sum(f(xs[i]) for i in range(1, N, 2))
                        + 2 * sum(f(xs[i]) for i in range(2, N, 2)))

    norm = math.sqrt(simpson(lambda x: RHO * A * raw(x) ** 2))
    phi = lambda x: raw(x) / norm
    gamma = simpson(lambda x: RHO * A * phi(x))
    omega1 = B1L ** 2 * math.sqrt(E * I / (RHO * A * L ** 4))
    frac = gamma * gamma / (RHO * A * L)
    return phi, omega1, gamma, frac


def _rel(test, actual, expected, rel):
    test.assertTrue(
        math.isclose(actual, expected, rel_tol=rel, abs_tol=1e-18),
        msg=f"actual={actual!r} expected={expected!r} rel={abs(actual / expected - 1):.3e}",
    )


class SpectrumDefinitionTest(unittest.TestCase):

    def test_linear_interpolation_and_bounds(self):
        s = ResponseSpectrum((0.1, 0.5, 1.0), (10.0, 20.0, 5.0))
        self.assertAlmostEqual(s.sa(0.1), 10.0)
        self.assertAlmostEqual(s.sa(0.3), 15.0)
        self.assertAlmostEqual(s.sa(1.0), 5.0)
        with self.assertRaises(ValueError):
            s.sa(0.05)
        with self.assertRaises(ValueError):
            s.sa(1.5)

    def test_invalid_spectra_are_rejected(self):
        for bad in (((0.5, 0.1), (1.0, 1.0)),          # دوره‌ها نزولی
                    ((0.1, 0.2), (1.0, -1.0)),         # شتاب منفی
                    ((0.1, 0.2), (1.0, float("nan"))),  # غیرمتناهی
                    ((0.0, 0.2), (1.0, 1.0)),          # دوره‌ی صفر
                    ((0.1,), (1.0,))):                 # یک نقطه
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    ResponseSpectrum(*bad)


class CombinationKernelTest(unittest.TestCase):

    def test_cqc_coefficient_is_one_at_equal_frequencies(self):
        _rel(self, cqc_coefficient(7.0, 7.0, 0.05), 1.0, rel=1e-12)

    def test_cqc_coefficient_is_symmetric_under_frequency_ratio_inversion(self):
        for beta in (0.3, 0.8, 2.5):
            with self.subTest(beta=beta):
                _rel(self, cqc_coefficient(1.0, beta, 0.05), cqc_coefficient(beta, 1.0, 0.05), rel=1e-12)

    def test_cqc_approaches_srss_for_well_separated_modes(self):
        """نسبت فرکانس ۱۰۰: ρ ≈ 2·10⁻⁵ برای ξ = 0.05، پس CQC ≈ SRSS با دقت ۱۰⁻⁴."""
        vals, om = [3.0, -4.0, 1.5], [1.0, 100.0, 10000.0]
        srss = modal_combine(vals, om, 0.05, "SRSS")
        self.assertAlmostEqual(modal_combine(vals, om, 0.05, "CQC"), srss, delta=srss * 1e-4)

    def test_cqc_equals_srss_exactly_without_damping(self):
        """ξ = 0 ⇒ ρᵢⱼ = 0 برای i≠j، پس CQC دقیقاً SRSS است (حتی با فرکانس‌های نزدیک)."""
        vals = [3.0, -4.0, 1.5]
        self.assertAlmostEqual(modal_combine(vals, [1.0, 1.1, 1.2], 0.0, "CQC"),
                               math.sqrt(3.0 ** 2 + 4.0 ** 2 + 1.5 ** 2), places=12)

    def test_cqc_of_equal_frequencies_sums_magnitudes_exactly(self):
        """فرکانس‌های برابر: ρ = 1 برای همهٔ جفت‌ها، پس CQC = |Σ rᵢ| (جمع جبری مقادیر علامت‌دار)."""
        self.assertAlmostEqual(modal_combine([3.0, 3.0], [1.0, 1.0], 0.05, "CQC"), 6.0, places=12)
        self.assertAlmostEqual(modal_combine([3.0, -1.0], [2.0, 2.0], 0.05, "CQC"), 2.0, places=12)

    def test_cqc_cross_term_increases_response_for_close_modes(self):
        """فرکانس‌های نزدیک (ρ ≈ 0.96): جملهٔ متقاطع مثبت، CQC بزرگ‌تر از SRSS."""
        vals = [3.0, 3.0]
        cqc = modal_combine(vals, [1.0, 1.02], 0.05, "CQC")
        srss = modal_combine(vals, [1.0, 1.02], 0.05, "SRSS")
        self.assertGreater(cqc, srss * 1.3)

    def test_sdof_kernel_returns_displacement_and_its_magnitude(self):
        """SDOF با جرم واحد: u = Sa/ω²؛ کرنل ترکیب تک‌مود باید همان مقدار مطلق را بدهد."""
        omega, Sa = 2.0 * math.pi * 1.5, 12.0
        u = Sa / omega ** 2
        self.assertAlmostEqual(modal_combine([u], [omega], 0.05, "CQC"), u, places=15)
        self.assertAlmostEqual(modal_combine([-u], [omega], 0.05, "SRSS"), u, places=15)

    def test_unknown_method_is_rejected(self):
        with self.assertRaises(ValueError):
            modal_combine([1.0], [1.0], 0.05, "ABS")


class CantileverModalResponseTest(unittest.TestCase):

    def test_mass_participation_matches_exact_mode_integral(self):
        _, _, gamma, frac = _exact_mode()
        res = solve_space_frame_spectrum(_cantilever(), ResponseSpectrum((0.001, 100.0), (1.0, 1.0)),
                                         directions=("Y",), n_modes=1)
        dr = res.directions["Y"]
        _rel(self, dr.participation[0], gamma, rel=1e-4)
        _rel(self, dr.mass_ratio, frac, rel=1e-4)

    def test_tip_displacement_matches_exact_single_mode_response(self):
        """u_tip = Γ·Sa(T₁)/ω₁²·φ(L) با شکل مود و فرکانس تحلیلی."""
        phi, omega1, gamma, _ = _exact_mode()
        Sa = 10.0
        res = solve_space_frame_spectrum(_cantilever(), ResponseSpectrum((0.001, 100.0), (Sa, Sa)),
                                         directions=("Y",), n_modes=1)
        expected_tip = gamma * Sa / omega1 ** 2 * phi(L)
        _rel(self, res.directions["Y"].displacements[N_CANT + 1][1], abs(expected_tip), rel=1e-4)

    def test_base_shear_equals_effective_mass_times_spectral_acceleration(self):
        """برش پایه (واکنش‌ها در جهت Y) = m_eff·Sa = Γ²·Sa برای تک‌مود."""
        _, omega1, gamma, _ = _exact_mode()
        Sa = 10.0
        res = solve_space_frame_spectrum(_cantilever(), ResponseSpectrum((0.001, 100.0), (Sa, Sa)),
                                         directions=("Y",), n_modes=1)
        base_shear = res.directions["Y"].reactions[1][1]
        _rel(self, base_shear, gamma * gamma * Sa, rel=1e-4)

    def test_cqc_and_srss_agree_for_well_separated_cantilever_modes(self):
        spec = ResponseSpectrum((0.001, 100.0), (10.0, 10.0))
        cqc = solve_space_frame_spectrum(_cantilever(), spec, directions=("Y",), n_modes=4, method="CQC")
        srss = solve_space_frame_spectrum(_cantilever(), spec, directions=("Y",), n_modes=4, method="SRSS")
        a = cqc.directions["Y"].displacements[N_CANT + 1][1]
        b = srss.directions["Y"].displacements[N_CANT + 1][1]
        _rel(self, a, b, rel=1e-2)

    def test_directions_without_participation_give_zero(self):
        res = solve_space_frame_spectrum(_cantilever(), ResponseSpectrum((0.001, 100.0), (10.0, 10.0)),
                                         directions=("X", "Y", "Z"), n_modes=4)
        self.assertLess(res.directions["Z"].mass_ratio, 1e-12)
        for nid in range(1, N_CANT + 2):
            self.assertAlmostEqual(res.directions["Z"].displacements[nid][2], 0.0, delta=1e-12)

    def test_srss_of_three_directions_combines_magnitudes(self):
        res = solve_space_frame_spectrum(_cantilever(), ResponseSpectrum((0.001, 100.0), (10.0, 10.0)),
                                         directions=("X", "Y", "Z"), n_modes=4)
        tip = N_CANT + 1
        expected = math.sqrt(sum(res.directions[d].displacements[tip][c] ** 2
                                 for d, c in (("X", 0), ("Y", 1), ("Z", 2))))
        _rel(self, res.combined_srss["displacements"][tip][1] ** 2 + res.combined_srss["displacements"][tip][0] ** 2
             + res.combined_srss["displacements"][tip][2] ** 2, expected ** 2, rel=1e-12)


class MassParticipationControlTest(unittest.TestCase):

    def test_too_few_modes_trigger_a_warning(self):
        res = solve_space_frame_spectrum(_cantilever(), ResponseSpectrum((0.001, 100.0), (10.0, 10.0)),
                                         directions=("Y",), n_modes=1, min_mass_participation=0.9)
        self.assertTrue(res.directions["Y"].warnings)
        self.assertIn("مشارکت جرمی", res.directions["Y"].warnings[0])

    def test_enough_modes_remove_the_warning(self):
        res = solve_space_frame_spectrum(_cantilever(), ResponseSpectrum((0.001, 100.0), (10.0, 10.0)),
                                         directions=("Y",), n_modes=10, min_mass_participation=0.9)
        self.assertGreaterEqual(res.directions["Y"].mass_ratio, 0.9)
        self.assertFalse(res.directions["Y"].warnings)

    def test_participation_sum_increases_monotonically_with_mode_count(self):
        spec = ResponseSpectrum((0.001, 100.0), (10.0, 10.0))
        ratios = [solve_space_frame_spectrum(_cantilever(), spec, directions=("Y",), n_modes=k).directions["Y"].mass_ratio
                  for k in (1, 2, 4, 8)]
        self.assertTrue(all(ratios[i] <= ratios[i + 1] + 1e-12 for i in range(len(ratios) - 1)))
        self.assertLess(ratios[0], 0.7)


class InputValidationTest(unittest.TestCase):

    def test_invalid_damping_method_direction_and_participation_are_rejected(self):
        spec = ResponseSpectrum((0.001, 100.0), (10.0, 10.0))
        m = _cantilever()
        with self.assertRaises(ValueError):
            solve_space_frame_spectrum(m, spec, damping=1.2)
        with self.assertRaises(ValueError):
            solve_space_frame_spectrum(m, spec, method="ABS")
        with self.assertRaises(ValueError):
            solve_space_frame_spectrum(m, spec, directions=("W",))
        with self.assertRaises(ValueError):
            solve_space_frame_spectrum(m, spec, min_mass_participation=0.0)

    def test_period_outside_spectrum_is_an_explicit_error(self):
        narrow = ResponseSpectrum((0.5, 1.0), (10.0, 10.0))
        with self.assertRaises(ValueError) as ctx:
            solve_space_frame_spectrum(_cantilever(), narrow, directions=("Y",), n_modes=1)
        self.assertIn("خارج از بازهٔ طیف", str(ctx.exception))

class OmegaSquaredErrorDetectionTest(unittest.TestCase):
    """تشخیص خطای تقسیم اضافی بر ω² در بار اینرسی (سه تست مستقل در این فایل).

    اگر در src/structpin/fem/frame3d_spectrum.py مقیاس بار به‌صورت Γ·Sa/ω²·Mφ اعمال شود،
    این تست‌ها (و همچنین test_tip_displacement_matches_exact_single_mode_response و
    test_base_shear_equals_effective_mass_times_spectral_acceleration) شکست می‌خورند.
    """

    def test_unmutated_solver_matches_analytic_response(self):
        phi, omega1, gamma, _ = _exact_mode()
        Sa = 10.0
        res = solve_space_frame_spectrum(_cantilever(), ResponseSpectrum((0.001, 100.0), (Sa, Sa)),
                                         directions=("Y",), n_modes=1)
        expected = abs(gamma * Sa / omega1 ** 2 * phi(L))
        _rel(self, res.directions["Y"].displacements[N_CANT + 1][1], expected, rel=1e-4)


if __name__ == "__main__":
    unittest.main()
