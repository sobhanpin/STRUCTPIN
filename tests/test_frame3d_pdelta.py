"""تست‌های تحلیل مرتبه دوم P-Delta در Frame3D (مرجع: روابط بستهٔ تیر-ستون و تعادل).

قرارداد: N کشش مثبت. فشار N<0 سختی جانبی را کاهش و کشش آن را افزایش می‌دهد.
بار بحرانی اویلر (مفصل-مفصل) P_cr = π²EI/L²؛ محور خمشی در صفحهٔ xy با Iz.

مرجع‌های بسته:
    طره با بار جانبی H در نوک و محوری P (فشار): δ = H(tan kL − kL)/(P k)، k² = P/EI
    طره با کشش P: δ = H(kL − tanh kL)/(P k)
    ستون مفصل-مفصل با بار جانبی وسط H و فشار P: δ_وسط = (HL³/48EI)·3(tan u − u)/u³، u = kL/2

محدودیت‌ها: N ثابت در هر عضو (میانگین دو انتها)؛ اثر پیچشی روی ماتریس هندسی نیست؛
ماتریس هندسی تقریب مدل المان محدود است و خطای آن با مش کاهش می‌یابد.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_pdelta.py" -v
"""

import math
import unittest

from structpin.fem.frame3d import solve_space_frame
from structpin.fem.frame3d_element import geometric_stiffness_local
from structpin.fem.frame3d_pdelta import (
    SecondOrderConvergenceError,
    SecondOrderInstabilityError,
    solve_space_frame_second_order,
)
from structpin.model.space_model import SpaceModel
from structpin.services.load_combinations_3d import LoadCase, LoadCombination, analyze_combinations

E, NU = 2.0e11, 0.3
G = E / (2.0 * (1.0 + NU))
A, IY, IZ, J = 0.01, 2.0e-5, 5.0e-5, 3.0e-5
H = 10.0


def _mat():
    m = SpaceModel("pd")
    m.add_material("s", E, NU)
    m.add_section("S", A, IY, IZ, J)
    return m


def _cantilever(n, L, fx=0.0, fy=0.0):
    m = _mat()
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, True, True)
    m.add_nodal_load(n + 1, fx=fx, fy=fy)
    return m


def _column(n, L, P, H_mid):
    """ستون مفصل-مفصل روی X؛ فشار P در انتهای راست، بار جانبی H در وسط (Y)."""
    m = _mat()
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    for k in range(n + 1):
        m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    m.add_restraint(1, ux=True, uy=True)
    m.add_restraint(n + 1, uy=True)
    m.add_nodal_load(n // 2 + 1, fy=H_mid)
    if P:
        m.add_nodal_load(n + 1, fx=-P)
    return m


def _rel(test, actual, expected, rel):
    test.assertTrue(
        math.isclose(actual, expected, rel_tol=rel, abs_tol=1e-18),
        msg=f"actual={actual!r} expected={expected!r} rel={abs(actual / expected - 1):.3e}",
    )


class GeometricStiffnessTest(unittest.TestCase):

    def test_symmetric_and_zero_without_axial_force(self):
        kg = geometric_stiffness_local(1000.0, 3.0)
        for r in range(12):
            for c in range(12):
                self.assertAlmostEqual(kg[r][c], kg[c][r], places=9)
        for row in geometric_stiffness_local(0.0, 3.0):
            self.assertEqual(max(abs(v) for v in row), 0.0)

    def test_tension_stiffens_and_compression_softens_both_planes(self):
        L, N = 3.0, 1000.0
        self.assertAlmostEqual(geometric_stiffness_local(N, L)[1][1], 36 * N / (30 * L), places=9)
        self.assertAlmostEqual(geometric_stiffness_local(N, L)[2][2], 36 * N / (30 * L), places=9)
        self.assertLess(geometric_stiffness_local(-N, L)[1][1], 0.0)


class CantileverBeamColumnTest(unittest.TestCase):
    """طره: تحلیل مرتبه دوم در برابر جواب بستهٔ تیر-ستون (فشار و کشش)."""

    L = 3.0
    n = 16

    def test_compression_tip_deflection_matches_closed_form(self):
        Pcr_cant = math.pi ** 2 * E * IZ / (4 * self.L ** 2)
        P = 0.3 * Pcr_cant
        res, info = solve_space_frame_second_order(_cantilever(self.n, self.L, fx=-P, fy=H))
        k = math.sqrt(P / (E * IZ))
        exact = H * (math.tan(k * self.L) - k * self.L) / (P * k)
        _rel(self, res.displacements[self.n + 1][1], exact, rel=1e-6)
        self.assertTrue(info.converged)

    def test_tension_tip_deflection_matches_closed_form(self):
        P = 0.3 * math.pi ** 2 * E * IZ / (4 * self.L ** 2)
        res, _ = solve_space_frame_second_order(_cantilever(self.n, self.L, fx=P, fy=H))
        k = math.sqrt(P / (E * IZ))
        exact = H * (k * self.L - math.tanh(k * self.L)) / (P * k)
        _rel(self, res.displacements[self.n + 1][1], exact, rel=1e-6)

    def test_compression_increases_and_tension_decreases_tip_deflection_vs_linear(self):
        P = 0.3 * math.pi ** 2 * E * IZ / (4 * self.L ** 2)
        lin = solve_space_frame(_cantilever(self.n, self.L, fy=H)).displacements[self.n + 1][1]
        comp = solve_space_frame_second_order(_cantilever(self.n, self.L, fx=-P, fy=H))[0].displacements[self.n + 1][1]
        tens = solve_space_frame_second_order(_cantilever(self.n, self.L, fx=P, fy=H))[0].displacements[self.n + 1][1]
        self.assertGreater(comp, lin)
        self.assertLess(tens, lin)

    def test_zero_axial_load_reproduces_linear_solution(self):
        lin = solve_space_frame(_cantilever(self.n, self.L, fy=H))
        pd, info = solve_space_frame_second_order(_cantilever(self.n, self.L, fy=H))
        _rel(self, pd.displacements[self.n + 1][1], lin.displacements[self.n + 1][1], rel=1e-12)
        self.assertEqual(info.iterations, 1)


class PinnedColumnAmplificationTest(unittest.TestCase):
    """ستون مفصل-مفصل با بار جانبی وسط: بزرگ‌نمایی دقیق 3(tan u − u)/u³."""

    L = 4.0
    n = 16

    def _exact(self, P):
        k = math.sqrt(P / (E * IZ))
        u = k * self.L / 2
        return H * self.L ** 3 / (48 * E * IZ) * 3 * (math.tan(u) - u) / u ** 3

    def test_midspan_deflection_matches_amplification_formula(self):
        Pcr = math.pi ** 2 * E * IZ / self.L ** 2
        # دقت مرتبه‌ی دوم با مش n=16 برای نسبت‌های بار: هرچه به بار بحرانی نزدیک‌تر، خطای المان بیشتر
        for frac, rel in ((0.3, 1e-5), (0.6, 1e-4), (0.9, 1e-3)):
            with self.subTest(P_over_Pcr=frac):
                P = frac * Pcr
                res, info = solve_space_frame_second_order(_column(self.n, self.L, P, H))
                _rel(self, res.displacements[self.n // 2 + 1][1], self._exact(P), rel=rel)
                self.assertTrue(info.converged)

    def test_compression_amplifies_midspan_deflection(self):
        Pcr = math.pi ** 2 * E * IZ / self.L ** 2
        lin = solve_space_frame(_column(self.n, self.L, 0.0, H)).displacements[self.n // 2 + 1][1]
        pd = solve_space_frame_second_order(_column(self.n, self.L, 0.6 * Pcr, H))[0].displacements[self.n // 2 + 1][1]
        self.assertGreater(pd, lin)


class StabilityAndConvergenceTest(unittest.TestCase):

    L = 4.0
    n = 16

    def test_load_above_euler_is_reported_as_unstable(self):
        Pcr = math.pi ** 2 * E * IZ / self.L ** 2
        with self.assertRaises(SecondOrderInstabilityError) as ctx:
            solve_space_frame_second_order(_column(self.n, self.L, 1.1 * Pcr, H))
        self.assertIn("معین مثبت", str(ctx.exception))

    def test_load_just_below_euler_converges(self):
        Pcr = math.pi ** 2 * E * IZ / self.L ** 2
        res, info = solve_space_frame_second_order(_column(self.n, self.L, 0.95 * Pcr, H))
        self.assertTrue(info.converged)
        self.assertGreater(abs(res.displacements[self.n // 2 + 1][1]), 0.0)

    def test_convergence_criteria_are_met_at_reported_iteration(self):
        Pcr = math.pi ** 2 * E * IZ / self.L ** 2
        _, info = solve_space_frame_second_order(_column(self.n, self.L, 0.6 * Pcr, H), tol=1e-10)
        self.assertLessEqual(info.displacement_change, 1e-10)
        self.assertLessEqual(info.axial_change, 1e-10)

    def test_insufficient_iterations_raise_convergence_error(self):
        Pcr = math.pi ** 2 * E * IZ / self.L ** 2
        with self.assertRaises(SecondOrderConvergenceError):
            solve_space_frame_second_order(_column(self.n, self.L, 0.6 * Pcr, H), tol=1e-14, max_iter=1)

    def test_invalid_tolerance_and_iteration_count_are_rejected(self):
        with self.assertRaises(ValueError):
            solve_space_frame_second_order(_cantilever(4, 3.0, fy=H), tol=0.0)
        with self.assertRaises(ValueError):
            solve_space_frame_second_order(_cantilever(4, 3.0, fy=H), max_iter=0)


class PortalSwayTest(unittest.TestCase):
    """قاب پورتال: بار قائم (فشار) روی ستون‌ها و بار جانبی در تراز تیر.

    مرجع بسته برای این قاب موجود نیست؛ این تست جهت و تعادل را می‌سنجد، نه مقدار عددی را.
    """

    def _portal(self, P, H_side):
        m = _mat()
        coords = {1: (0.0, 0.0), 2: (0.0, 4.0), 3: (6.0, 4.0), 4: (6.0, 0.0)}
        for nid, (x, y) in coords.items():
            m.add_node(nid, x, y, 0.0)
        for mid, ni, nj in [(1, 1, 2), (2, 2, 3), (3, 3, 4)]:
            m.add_member(mid, ni, nj, "s", "S")
        for nid in (1, 4):
            m.add_restraint(nid, True, True, True, True, True, True)
        for nid in (2, 3):
            m.add_restraint(nid, uz=True, rx=True, ry=True)
        m.add_nodal_load(2, fx=H_side)
        if P:
            m.add_nodal_load(2, fy=-P)
            m.add_nodal_load(3, fy=-P)
        return m

    def test_compression_increases_sway_and_equilibrium_holds(self):
        H_side = 50.0
        lin = solve_space_frame(self._portal(0.0, H_side)).displacements[2][0]
        res, info = solve_space_frame_second_order(self._portal(2.0e5, H_side))
        self.assertTrue(info.converged)
        self.assertGreater(res.displacements[2][0], lin)
        total_x = res.reactions[1][0] + res.reactions[4][0] + H_side
        self.assertAlmostEqual(total_x, 0.0, delta=1e-6)
        total_y = res.reactions[1][1] + res.reactions[4][1] - 2 * 2.0e5
        self.assertAlmostEqual(total_y, 0.0, delta=1e-6)


class SecondOrderInCombinationsTest(unittest.TestCase):

    def test_combination_with_second_order_matches_direct_solution(self):
        L = 4.0
        Pcr = math.pi ** 2 * E * IZ / L ** 2
        base = _column(16, L, 0.0, 0.0)
        base.nodal_loads.clear()  # مدل پایه بدون بار؛ بارها فقط در LoadCase هستند
        cases = [LoadCase("Mid", nodal=((9, 0.0, H, 0.0, 0.0, 0.0, 0.0),)),
                 LoadCase("Axial", nodal=((17, -0.5 * Pcr, 0.0, 0.0, 0.0, 0.0, 0.0),))]
        combo = [LoadCombination("ULT", (("Mid", 1.0), ("Axial", 1.0)))]
        res = analyze_combinations(base, cases, combo, second_order=True)
        direct, _ = solve_space_frame_second_order(_column(16, L, 0.5 * Pcr, H))
        _rel(self, res["ULT"].displacements[9][1], direct.displacements[9][1], rel=1e-9)


if __name__ == "__main__":
    unittest.main()
