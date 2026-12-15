"""تست‌های مستقل تحلیل مودال خطی Frame3D (مرجع: روابط بسته و تعامد مودها).

قرارداد: شکل‌مودها جرم‌نرمال (φᵀMφ = 1)، صفر در DOFهای مقید، فرکانس‌ها صعودی.
جرم سازگار شامل اینرسی دورانی (ρI/(30L)) است؛ بنابراین مرجع خمشی تیر مفصلی
مدل Rayleigh است: ω_n = (nπ)²√(EI/ρAL⁴) / √(1 + (nπr/L)²)، r² = I/A.
برای حد Euler-Bernoulli از مقطع لاغر (r/L = 1e-3) استفاده می‌شود.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_modal.py" -v
"""

import math
import unittest

from structpin.fem.frame3d import solve_space_frame
from structpin.fem.frame3d_element import consistent_mass_local
from structpin.fem.frame3d_modal import assemble_mass_matrix, solve_space_frame_modal
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError

E, NU, RHO = 2.0e11, 0.3, 7800.0
G = E / (2.0 * (1.0 + NU))
A = 0.01
L = 3.0


def _sec(r):
    I = A * r * r
    return I, I, 2.0 * I  # مقطع دایروی لاغر: Iy = Iz = I، J = Iy + Iz


def _bar(n, support, rho=RHO, iy=None, iz=None, j=None, releases=()):
    if iy is None:
        iy, iz, j = _sec(1e-3 * L)
    m = SpaceModel("bar")
    m.add_material("s", E, NU, 0.0, rho)
    m.add_section("S", A, iy, iz, j)
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    for mid, end, dofs in releases:
        m.add_member_release(mid, end, dofs)
    support(m, n)
    return m


def _cant(m, n):
    m.add_restraint(1, True, True, True, True, True, True)


def _pinned(m, n):
    # ستون مفصلی در صفحهٔ xy؛ ux در هر دو سر مقید است تا مود محوری (کمترین فرکانس در غیر این صورت)
    # از مودهای خمشی جدا شود. خمش در xy با Iz، و خارج از صفحه همه‌جا مقید.
    for k in range(n + 1):
        m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    m.add_restraint(1, ux=True, uy=True)
    m.add_restraint(n + 1, ux=True, uy=True)


def _fixed_free_axial(m, n):
    # ریشه کاملاً مقید؛ همهٔ گره‌های دیگر فقط ux و rx آزاد (خمش حذف شود تا مود محوری/پیچشی جدا شود)
    m.add_restraint(1, True, True, True, True, True, True)
    for k in range(2, n + 2):
        m.add_restraint(k, uy=True, uz=True, ry=True, rz=True)


def _axial_only(m, n):
    # محوری تنها: خمش و پیچش حذف (rx آزاد نگه داشته می‌شود تا پیچش هم حذف شود)
    m.add_restraint(1, True, True, True, True, True, True)
    for k in range(2, n + 2):
        m.add_restraint(k, uy=True, uz=True, ry=True, rz=True, rx=True)


def _rel(test, actual, expected, rel):
    test.assertTrue(
        math.isclose(actual, expected, rel_tol=rel, abs_tol=1e-18),
        msg=f"actual={actual!r} expected={expected!r} rel={abs(actual / expected - 1):.3e}",
    )


class ConsistentMassTest(unittest.TestCase):

    def test_translational_and_polar_totals_match_rho_A_L_and_rho_Ip_L(self):
        iy, iz, j = _sec(0.05)
        M = consistent_mass_local(RHO, A, iy, iz, L)
        for dof in ((0, 6), (1, 7), (2, 8)):
            total = sum(M[a][b] for a in dof for b in dof)
            _rel(self, total, RHO * A * L, rel=1e-12)
        total_t = sum(M[a][b] for a in (3, 9) for b in (3, 9))
        _rel(self, total_t, RHO * (iy + iz) * L, rel=1e-12)

    def test_local_mass_is_symmetric(self):
        M = consistent_mass_local(RHO, A, 2e-5, 5e-5, L)
        for r in range(12):
            for c in range(12):
                self.assertAlmostEqual(M[r][c], M[c][r], delta=1e-9)

    def test_assembled_global_mass_conserves_total_mass_in_each_direction(self):
        m = _bar(4, _cant)
        M, node_ids = assemble_mass_matrix(m)
        total = RHO * A * L
        for comp in (0, 1, 2):
            s = sum(M[6 * a + comp][6 * b + comp] for a in range(len(node_ids)) for b in range(len(node_ids)))
            _rel(self, s, total, rel=1e-12)


class BendingFrequencyTest(unittest.TestCase):

    def test_cantilever_first_bending_frequency_matches_euler_bernoulli(self):
        iy, iz, j = _sec(1e-3 * L)
        res = solve_space_frame_modal(_bar(8, _cant), n_modes=2)
        ex = 1.875104069 ** 2 * math.sqrt(E * iz / (RHO * A * L ** 4))
        _rel(self, res.omega[0], ex, rel=1e-5)

    def test_pinned_pinned_frequencies_match_rayleigh_reference(self):
        r = 1e-3 * L
        iy, iz, j = _sec(r)
        EB = math.sqrt(E * iz / (RHO * A * L ** 4))
        res = solve_space_frame_modal(_bar(16, _pinned), n_modes=2)
        for mode, rel in ((1, 1e-5), (2, 1e-4)):
            with self.subTest(mode=mode):
                ray = (mode * math.pi) ** 2 * EB / math.sqrt(1.0 + (mode * math.pi * r / L) ** 2)
                _rel(self, res.omega[mode - 1], ray, rel=rel)

    def test_rotary_inertia_is_checked_on_a_moderate_section(self):
        """r/L = 0.05 (اثر Rayleigh حدود ۱٪): اینرسی دورانی باید با مرجع Rayleigh تطابق دهد.

        مقطع لاغر اثر اینرسی دورانی را پنهان می‌کند؛ این تست آن را مستقیماً می‌سنجد.
        """
        r = 0.05 * L
        iy, iz, j = _sec(r)
        EB = math.sqrt(E * iz / (RHO * A * L ** 4))
        res = solve_space_frame_modal(_bar(16, _pinned, iy=iy, iz=iz, j=j), n_modes=2)
        for mode, rel in ((1, 1e-4), (2, 5e-4)):
            with self.subTest(mode=mode):
                ray = (mode * math.pi) ** 2 * EB / math.sqrt(1.0 + (mode * math.pi * r / L) ** 2)
                _rel(self, res.omega[mode - 1], ray, rel=rel)
                # مرجع Euler-Bernoulli (بدون اینرسی دورانی) باید به‌وضوح متفاوت باشد
                eb_mode = (mode * math.pi) ** 2 * EB
                self.assertGreater(abs(res.omega[mode - 1] / eb_mode - 1.0), 5e-3)

    def test_pinned_pinned_second_to_first_ratio_is_about_four(self):
        res = solve_space_frame_modal(_bar(16, _pinned), n_modes=2)
        self.assertAlmostEqual(res.omega[1] / res.omega[0], 4.0, delta=0.02)


class AxialAndTorsionTest(unittest.TestCase):

    def _errors(self, support, exact, meshes=(8, 16)):
        out = []
        for n in meshes:
            res = solve_space_frame_modal(_bar(n, support), n_modes=1)
            out.append(abs(res.omega[0] / exact - 1.0))
        return out

    def test_fixed_free_axial_rod_first_frequency_converges_at_second_order(self):
        """ω1 = (π/2L)·√(E/ρ): عنصر خطی دو-گرهی خطای مرتبهٔ h² دارد؛ کاهش خطا با دوبرابرکردن مش بررسی می‌شود."""
        exact = (math.pi / (2 * L)) * math.sqrt(E / RHO)
        e8, e16 = self._errors(_axial_only, exact)
        self.assertLess(e16, 1e-3)
        self.assertLess(e16, e8 / 3.0)  # مرتبهٔ همگرایی تقریباً ۲

    def test_fixed_free_torsion_first_frequency(self):
        """ω1 = (π/2L)·√(GJ/(ρ I_p)) با I_p = Iy + Iz (مرجع پیچشی)."""
        iy, iz, j = _sec(0.05)
        exact = (math.pi / (2 * L)) * math.sqrt(G * j / (RHO * (iy + iz)))

        def _torsion_only(mm, n):
            mm.add_restraint(1, True, True, True, True, True, True)
            for k in range(2, n + 2):
                mm.add_restraint(k, ux=False, uy=True, uz=True, ry=True, rz=True)
        e8 = abs(solve_space_frame_modal(_bar(8, _torsion_only, iy=iy, iz=iz, j=j), n_modes=1).omega[0] / exact - 1.0)
        e16 = abs(solve_space_frame_modal(_bar(16, _torsion_only, iy=iy, iz=iz, j=j), n_modes=1).omega[0] / exact - 1.0)
        self.assertLess(e16, 1e-3)
        self.assertLess(e16, e8 / 3.0)


class ModalPropertiesTest(unittest.TestCase):

    def setUp(self):
        self.n = 8
        self.m = _bar(self.n, _pinned)
        self.res = solve_space_frame_modal(self.m, n_modes=4)
        self.M, self.node_ids = assemble_mass_matrix(self.m)
        self.lin = solve_space_frame(self.m, keep_tangent=True)
        self.free = list(self.lin.free_dofs)
        self.Kff = self.lin.tangent_free

    def _vec(self, shape):
        full = [0.0] * (6 * len(self.node_ids))
        for k, nid in enumerate(self.node_ids):
            for c in range(6):
                full[6 * k + c] = shape[nid][c]
        return full

    def test_frequencies_are_sorted_ascending(self):
        w = self.res.omega
        self.assertTrue(all(w[i] <= w[i + 1] for i in range(len(w) - 1)))

    def test_mass_normalization_and_mass_orthogonality(self):
        vecs = [self._vec(s) for s in self.res.shapes]
        for i, vi in enumerate(vecs):
            for j, vj in enumerate(vecs):
                mij = sum(vi[a] * self.M[a][b] * vj[b] for a in range(len(vi)) for b in range(len(vj)) if vi[a] and vj[b])
                expected = 1.0 if i == j else 0.0
                self.assertAlmostEqual(mij, expected, delta=1e-8, msg=f"M-orthogonality ({i},{j})")

    def test_stiffness_orthogonality_gives_omega_squared(self):
        vecs = [self._vec(s) for s in self.res.shapes]
        idx = self.free
        for i, vi in enumerate(vecs):
            for j, vj in enumerate(vecs):
                kij = sum(vi[a] * self.Kff[ka][kb] * vj[b]
                          for ka, a in enumerate(idx) for kb, b in enumerate(idx))
                expected = self.res.omega[i] ** 2 if i == j else 0.0
                self.assertAlmostEqual(kij, expected, delta=1e-6 * max(1.0, self.res.omega[i] ** 2),
                                       msg=f"K-orthogonality ({i},{j})")

    def test_restrained_dofs_are_zero_in_every_shape(self):
        fixed = set()
        for r in self.m.restraints:
            for c, flag in enumerate((r.ux, r.uy, r.uz, r.rx, r.ry, r.rz)):
                if flag:
                    fixed.add((r.node, c))
        self.assertTrue(fixed)
        for shape in self.res.shapes:
            for nid in self.node_ids:
                for c in range(6):
                    if (nid, c) in fixed:
                        self.assertEqual(shape[nid][c], 0.0)

    def test_periods_and_hertz_are_consistent_with_omega(self):
        for w, f, T in zip(self.res.omega, self.res.frequencies_hz, self.res.periods):
            self.assertAlmostEqual(f, w / (2 * math.pi), delta=1e-12 * max(1.0, f))
            self.assertAlmostEqual(T * f, 1.0, delta=1e-12)


class ModalRejectionTest(unittest.TestCase):

    def test_end_release_is_rejected_for_modal_analysis(self):
        m = _bar(4, _pinned, releases=[(1, "i", ("tz",))])
        with self.assertRaises(ModelError) as ctx:
            solve_space_frame_modal(m)
        self.assertIn("End Release", str(ctx.exception))

    def test_zero_density_is_rejected(self):
        with self.assertRaises(ModelError):
            solve_space_frame_modal(_bar(4, _cant, rho=0.0))

    def test_mechanism_is_reported_before_eigensolution(self):
        from structpin.fem.frame3d import SpaceMechanismError
        m = _bar(4, lambda mm, n: mm.add_restraint(1, ux=True, uy=True, uz=True))
        with self.assertRaises(SpaceMechanismError):
            solve_space_frame_modal(m)

    def test_invalid_mode_count_is_rejected(self):
        with self.assertRaises(ValueError):
            solve_space_frame_modal(_bar(4, _cant), n_modes=0)


if __name__ == "__main__":
    unittest.main()
