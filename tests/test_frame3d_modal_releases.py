"""تحلیل مودال Frame3D با End Release (opt-in، allow_releases=True).

نکتهٔ اعتبارسنجی: در تیر گیردار–مفصلی و تیر ساده‌ای که آزادسازی در انتهای آزاد یک عضو تکی است، آزادسازی
عملاً بی‌اثر است (لنگر انتهای آزاد خودبه‌خود صفر است؛ اختلاف نسبی حدود ۱۰⁻⁸). بنابراین آن‌ها فقط صحت
شکل‌ها و فرکانس‌های این سازه‌ها را می‌سنجند. اثر واقعی مفصل در کلاس TwoSpanHingeOracleTest با مفصل میانی
در یک گرهٔ دو عضوی بررسی می‌شود.

مرجع‌های مستقل (روابط بسته تیر اویلر–برنولی):
    - تیر گیردار–مفصلی: β₁L = 3.9266، ω₁ = (β₁L)²·√(EI/(ρAL⁴)).
    - تیر ساده (دو مفصل): ω₁ = π²·√(EI/(ρAL⁴)).

جرم عضوهای آزادسازی‌شده با تقلیل استاتیکی همسان سختی (P) کاهش می‌یابد؛ این یک تقریب مرتبهٔ
گسسته‌سازی است و خطای آن در مرجع‌های بالا اندازه‌گیری شده است.
"""

import math
import unittest

from structpin.fem.frame3d_element import element_stiffness_local
from structpin.fem.frame3d_modal import (
    assemble_mass_matrix,
    release_mass_projection,
    solve_space_frame_modal,
)
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError

E, NU, RHO = 2.0e11, 0.3, 7800.0
A, L = 0.01, 3.0
RZ = 3e-3
IZ = A * RZ * RZ
IY = 2.0 * IZ
J = IY + IZ
EI_Z = E * IZ
BETA_FP = 3.926602312    # β₁L گیردار–مفصلی (ریشهٔ tan βL = tanh βL)
W_FP = BETA_FP ** 2 * math.sqrt(E * IZ / (RHO * A * L ** 4))
W_PP = math.pi ** 2 * math.sqrt(E * IZ / (RHO * A * L ** 4))


def _fixed_pinned(n):
    m = SpaceModel("fixed-pinned")
    m.add_material("s", E, NU, 0.0, RHO)
    m.add_section("S", A, IY, IZ, J)
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, True, True)
    for k in range(1, n):
        m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    m.add_restraint(n + 1, uy=True, uz=True, rx=True, ry=True)
    m.add_member_release(n, "j", ("tz",))
    return m


def _pinned_pinned(n):
    m = SpaceModel("pinned-pinned")
    m.add_material("s", E, NU, 0.0, RHO)
    m.add_section("S", A, IY, IZ, J)
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, False, False)
    m.add_restraint(1, uy=True, uz=True, rx=True, ry=True)
    for k in range(1, n):
        m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    m.add_restraint(n + 1, uy=True, uz=True, rx=True, ry=True)
    m.add_member_release(1, "i", ("tz",))
    m.add_member_release(n, "j", ("tz",))
    return m


L2 = 1.5 * L             # دهانهٔ دوم (طول متفاوت تا فرکانس‌ها مشترک نشوند)


def _two_span_hinged(n, hinge=True):
    """دو دهانهٔ ساده با گرهٔ میانی قائم‌شده؛ در صورت hinge، لنگر در گرهٔ میانی آزادشده است."""
    m = SpaceModel("two-span")
    m.add_material("s", E, NU, 0.0, RHO)
    m.add_section("S", A, IY, IZ, J)
    xs = [L * k / n for k in range(n + 1)] + [L + L2 * k / n for k in range(1, n + 1)]
    for i, x in enumerate(xs):
        m.add_node(i + 1, x, 0.0, 0.0)
    N_EL = len(xs) - 1
    for k in range(N_EL):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, False, False)
    m.add_restraint(1, uy=True, uz=True, rx=True, ry=True)
    for k in range(1, N_EL):
        m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    m.add_restraint(n + 1, uy=True)                                  # تکیهٔ قائم گرهٔ میانی
    m.add_restraint(N_EL + 1, uy=True, uz=True, rx=True, ry=True)
    if hinge:
        m.add_member_release(n, "j", ("tz",))
        m.add_member_release(n + 1, "i", ("tz",))
    return m


def _element_k_local():
    G = E / (2.0 * (1.0 + NU))
    return element_stiffness_local(E, G, A, IY, IZ, J, L)


class ReleaseModalOracleTest(unittest.TestCase):

    def test_fixed_pinned_beam_frequency_converges_to_closed_form(self):
        errs = {}
        for n in (8, 16, 32):
            r = solve_space_frame_modal(_fixed_pinned(n), n_modes=2, allow_releases=True)
            errs[n] = abs(r.omega[0] / W_FP - 1.0)
        # کاهش خطا با ریزترشدن تا کف دقت مرجع (چند میلیونیم)؛ بدون وابستگی یکنواخت در کف
        self.assertLess(errs[8], 1e-3)
        self.assertLess(errs[16], 1e-4)
        self.assertLess(errs[32], 1e-5)

    def test_pinned_pinned_beam_frequency_matches_closed_form(self):
        for n in (8, 16):
            r = solve_space_frame_modal(_pinned_pinned(n), n_modes=2, allow_releases=True)
            self.assertLess(abs(r.omega[0] / W_PP - 1.0), 1e-3, msg=f"n={n}")


class TwoSpanHingeOracleTest(unittest.TestCase):
    """دو دهانهٔ ساده با مفصل میانی: فرکانس‌ها برابر اجتماع فرکانس‌های دو تیر ساده تحلیلی‌اند."""

    @staticmethod
    def _analytic(count):
        c1 = math.sqrt(EI_Z / (RHO * A * L ** 4))
        c2 = math.sqrt(EI_Z / (RHO * A * L2 ** 4))
        return sorted([(k * math.pi) ** 2 * c1 for k in range(1, 8)]
                      + [(k * math.pi) ** 2 * c2 for k in range(1, 8)])[:count]

    def test_hinged_two_span_frequencies_match_closed_form_union(self):
        r = solve_space_frame_modal(_two_span_hinged(8, True), n_modes=4, allow_releases=True)
        ex = self._analytic(4)
        for k in range(4):
            self.assertLess(abs(r.omega[k] / ex[k] - 1.0), 1e-3, msg=f"mode {k + 1}")

    def test_hinge_changes_the_response(self):
        """بدون مفصل (پیوستگی لنگر) فرکانس اول به‌طور محسوس تغییر می‌کند؛ یعنی آزادسازی مؤثر است."""
        hinged = solve_space_frame_modal(_two_span_hinged(8, True), n_modes=1, allow_releases=True)
        cont = solve_space_frame_modal(_two_span_hinged(8, False), n_modes=1, allow_releases=True)
        self.assertGreater(abs(cont.omega[0] / hinged.omega[0] - 1.0), 0.1)


class ReleaseMassProjectionTest(unittest.TestCase):

    def test_released_rows_and_columns_of_projected_mass_are_exactly_zero(self):
        from structpin.fem.frame3d import release_index
        from structpin.fem.frame3d_element import consistent_mass_local
        Ml = consistent_mass_local(RHO, A, IY, IZ, L)
        rel = [release_index("j", "tz")]
        P = release_mass_projection(_element_k_local(), rel)
        Pt = [list(r) for r in zip(*P)]
        M_eff = [[sum(Pt[i][k] * sum(Ml[k][l] * P[l][j] for l in range(12)) for k in range(12))
                  for j in range(12)] for i in range(12)]
        for d in rel:
            self.assertEqual(max(abs(M_eff[d][j]) for j in range(12)), 0.0)
            self.assertEqual(max(abs(M_eff[i][d]) for i in range(12)), 0.0)

    def test_projection_is_identity_without_releases(self):
        P = release_mass_projection(_element_k_local(), [])
        for i in range(12):
            for j in range(12):
                self.assertEqual(P[i][j], 1.0 if i == j else 0.0)

    def test_condensed_assembly_matches_default_when_no_release(self):
        m = _fixed_pinned(4)
        m.member_releases.clear()
        M0, _ = assemble_mass_matrix(m)
        M1, _ = assemble_mass_matrix(m, condense_releases=True)
        self.assertEqual(M0, M1)


class ReleaseOptInBehaviourTest(unittest.TestCase):

    def test_default_still_rejects_releases(self):
        with self.assertRaises(ModelError) as ctx:
            solve_space_frame_modal(_fixed_pinned(4), n_modes=2)
        self.assertIn("End Release", str(ctx.exception))

    def test_opt_in_without_releases_gives_identical_frequencies(self):
        m2 = _fixed_pinned(6)
        m2.member_releases.clear()
        a = solve_space_frame_modal(m2, n_modes=3)
        b = solve_space_frame_modal(m2, n_modes=3, allow_releases=True)
        self.assertEqual(a.omega, b.omega)


if __name__ == "__main__":
    unittest.main()
