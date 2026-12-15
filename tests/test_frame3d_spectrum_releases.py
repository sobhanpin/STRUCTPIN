"""تحلیل طیف پاسخ Frame3D با End Release (opt-in، allow_releases=True).

محدودیت مهم: مدل‌های گیردار–مفصلی و تیر ساده با آزادسازی در انتهای آزاد عضو تکی، آزادسازی‌شان بی‌اثر است
(پاسخ با و بدون آزادسازی یکسان است). آن‌ها فقط صحت پاسخ طیفی همین سازه‌ها را می‌سنجند. اثر واقعی مفصل
با مدل دو دهانهٔ ساده با گرهٔ میانی قائم‌شده در کلاس TwoSpanSpectrumTest بررسی می‌شود.

مراجع مستقل (روابط بسته):
    - تیر ساده: φₙ = √(2/(ρAL))·sin(nπx/L)، ωₙ = (nπ)²·√(EI/(ρAL⁴))، Γₙ = ∫ρA φₙ dx.
    - تیر گیردار–مفصلی: φ(x) = cosh bx − cos bx − σ(sinh bx − sin bx)، b = β₁/L،
      σ = (cosh β₁L − cos β₁L)/(sinh β₁L − sin β₁L)، β₁L = 3.926602312؛ جرم‌نرمال با انتگرال عددی.
    - پاسخ طیفی تک‌مودی: u(x) = Γ·φ(x)·Sa/ω²؛ برای طیف ثابت Sa = 1 م/ث².

خارج از دامنهٔ اعتبارسنجی: قاب چندعضوی و تیرهای با بیش از یک آزادسازی؛ تقلیل جرم Guyan به‌صورت
تقریب مرتبهٔ گسسته‌سازی است و فقط در مراجع تیر ساده و گیردار–مفصلی بررسی شده است.
"""

import math
import unittest

try:
    import tests.test_frame3d_modal_releases as MR
except ImportError:  # اجرا با discover -s tests
    import test_frame3d_modal_releases as MR

from structpin.fem.frame3d_modal import solve_space_frame_modal
from structpin.fem.frame3d_spectrum import ResponseSpectrum, solve_space_frame_spectrum
from structpin.model.structural_model import ModelError

E, RHO, A, L = MR.E, MR.RHO, MR.A, MR.L
IZ = MR.IZ
EI = E * IZ
FLAT = ResponseSpectrum((0.001, 100.0), (1.0, 1.0))
N = 16


def _fp_shape(x, bl=MR.BETA_FP):
    b = bl / L
    s = (math.cosh(bl) - math.cos(bl)) / (math.sinh(bl) - math.sin(bl))
    bx = b * x
    return math.cosh(bx) - math.cos(bx) - s * (math.sinh(bx) - math.sin(bx))


def _integrate(fn, a=0.0, b=L, n=4000):
    h = (b - a) / n
    xs = [a + i * h for i in range(n + 1)]
    return h / 3 * (fn(xs[0]) + fn(xs[-1]) + 4 * sum(fn(xs[i]) for i in range(1, n, 2))
                    + 2 * sum(fn(xs[i]) for i in range(2, n, 2)))


def _fp_mode():
    """(ω₁، Γ₁، تابع جرم‌نرمال φ₁) برای گیردار–مفصلی."""
    norm = math.sqrt(_integrate(lambda x: RHO * A * _fp_shape(x) ** 2))
    gamma = _integrate(lambda x: RHO * A * _fp_shape(x) / norm)
    omega = MR.BETA_FP ** 2 * math.sqrt(EI / (RHO * A * L ** 4))
    return omega, gamma, (lambda x: _fp_shape(x) / norm)


def _pp_modes(count):
    out = []
    for n in range(1, count + 1):
        omega = (n * math.pi) ** 2 * math.sqrt(EI / (RHO * A * L ** 4))   # ω_n = (nπ)²√(EI/ρAL⁴)
        norm = math.sqrt(2.0 / (RHO * A * L))
        gamma = RHO * A * norm * L * (1.0 - math.cos(n * math.pi)) / (n * math.pi)
        out.append((omega, gamma, (lambda x, n=n, norm=norm: norm * math.sin(n * math.pi * x / L))))
    return out


class DefaultRejectionTest(unittest.TestCase):

    def test_release_model_is_rejected_by_default(self):
        with self.assertRaises(ModelError) as ctx:
            solve_space_frame_spectrum(MR._fixed_pinned(8), FLAT, directions=("Y",), n_modes=2)
        self.assertIn("End Release", str(ctx.exception))

    def test_model_without_release_gives_identical_results_with_and_without_flag(self):
        m = MR._fixed_pinned(8)
        m.member_releases.clear()
        a = solve_space_frame_spectrum(m, FLAT, directions=("Y",), n_modes=3)
        b = solve_space_frame_spectrum(m, FLAT, directions=("Y",), n_modes=3, allow_releases=True)
        self.assertEqual(a.directions["Y"].periods, b.directions["Y"].periods)
        self.assertEqual(a.directions["Y"].displacements, b.directions["Y"].displacements)
        self.assertEqual(a.combined_srss, b.combined_srss)


def _isolated_simple_span(n):
    """تیر ساده منفرد با همان مقطع و طول دهانهٔ اول (بدون آزادسازی)."""
    from structpin.model.space_model import SpaceModel
    m = SpaceModel("isolated-span")
    m.add_material("s", E, MR.NU, 0.0, RHO)
    m.add_section("S", A, MR.IY, MR.IZ, MR.J)
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, False, False)
    m.add_restraint(1, uy=True, uz=True, rx=True, ry=True)
    for k in range(1, n):
        m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    m.add_restraint(n + 1, uy=True, uz=True, rx=True, ry=True)
    return m


class TwoSpanSpectrumTest(unittest.TestCase):

    def test_periods_match_closed_form_union_of_spans(self):
        model = MR._two_span_hinged(8, True)
        r = solve_space_frame_spectrum(model, FLAT, directions=("Y",), n_modes=3, allow_releases=True)
        c1 = math.sqrt(EI / (RHO * A * L ** 4))
        c2 = math.sqrt(EI / (RHO * A * MR.L2 ** 4))
        ex = sorted([(k * math.pi) ** 2 * c1 for k in range(1, 8)]
                    + [(k * math.pi) ** 2 * c2 for k in range(1, 8)])[:3]
        for k in range(3):
            w_fe = 2 * math.pi / r.directions["Y"].periods[k]
            self.assertLess(abs(w_fe / ex[k] - 1.0), 2e-3, msg=f"mode {k + 1}")

    def test_hinged_two_span_response_equals_isolated_simple_span(self):
        """مفصل میانی دو دهانه را جدا می‌کند: پاسخ دهانهٔ اول با مفصل = تیر ساده منفرد همان دهانه.

        این مرجع مستقل است (مدل جداگانهٔ یک تیر ساده، بدون آزادسازی و بدون دهانهٔ دوم). اختلاف با
        مدل‌های معیوب (مثلاً نبود کپی آزادسازی در مدل استاتیکی مودها) بزرگ است.
        """
        n = 8
        hinged = solve_space_frame_spectrum(MR._two_span_hinged(n, True), FLAT, directions=("Y",),
                                            n_modes=14, allow_releases=True)
        iso = solve_space_frame_spectrum(_isolated_simple_span(n), FLAT, directions=("Y",),
                                         n_modes=8, allow_releases=True)
        for k in (n, n // 2):
            a = abs(hinged.directions["Y"].displacements[k][1])
            b = abs(iso.directions["Y"].displacements[k][1])
            self.assertLess(abs(a - b) / a, 1e-4, msg=f"node {k}")

    def test_hinge_changes_response_compared_with_continuous_beam(self):
        """مدل پیوسته (بدون مفصل) در گرهٔ مجاور مفصل پاسخ متفاوتی دارد؛ آزادسازی مؤثر است."""
        hinged = solve_space_frame_spectrum(MR._two_span_hinged(8, True), FLAT, directions=("Y",),
                                            n_modes=6, allow_releases=True)
        cont = solve_space_frame_spectrum(MR._two_span_hinged(8, False), FLAT, directions=("Y",),
                                          n_modes=6, allow_releases=True)
        k = 8
        a = abs(hinged.directions["Y"].displacements[k][1])
        b = abs(cont.directions["Y"].displacements[k][1])
        self.assertGreater(abs(a - b) / max(a, b), 0.05)

    def test_default_rejects_two_span_hinged_model(self):
        with self.assertRaises(ModelError):
            solve_space_frame_spectrum(MR._two_span_hinged(8, True), FLAT, directions=("Y",), n_modes=3)


class ReleaseSpectrumOracleTest(unittest.TestCase):

    def test_allowed_run_returns_finite_results(self):
        r = solve_space_frame_spectrum(MR._fixed_pinned(N), FLAT, directions=("Y",), n_modes=2,
                                       allow_releases=True)
        self.assertTrue(all(math.isfinite(v) for v in r.directions["Y"].displacements[N // 2 + 1]))

    def test_fixed_pinned_period_and_shape(self):
        omega_ex, _g, phi_ex = _fp_mode()
        model = MR._fixed_pinned(N)
        modal = solve_space_frame_modal(model, n_modes=1, allow_releases=True)
        self.assertLess(abs(modal.omega[0] / omega_ex - 1.0), 1e-3)
        self.assertLess(abs(modal.periods[0] / (2 * math.pi / omega_ex) - 1.0), 1e-3)
        # شکل مود: نسبت‌ها به میانهٔ دهانه، مستقل از علامت و مقیاس
        mid_ex = phi_ex(L / 2)
        mid_fe = modal.shapes[0][N // 2 + 1][1]
        for k in range(1, N + 1):
            fe = modal.shapes[0][k + 1][1] / mid_fe
            ex = phi_ex(L * k / N) / mid_ex
            self.assertLess(abs(fe - ex), 1e-2 * max(1.0, abs(ex)), msg=f"node {k + 1}")

    def test_fixed_pinned_single_mode_response_matches_closed_form(self):
        omega, gamma, phi = _fp_mode()
        r = solve_space_frame_spectrum(MR._fixed_pinned(N), FLAT, directions=("Y",), n_modes=1,
                                       allow_releases=True)
        for k in (N // 4, N // 2, 3 * N // 4):
            x = L * k / N
            ex = abs(gamma * phi(x) / omega ** 2)
            fe = abs(r.directions["Y"].displacements[k + 1][1])
            self.assertLess(abs(fe - ex), 1e-2 * ex, msg=f"node {k + 1}")

    def test_pinned_pinned_period_and_srss_response_at_quarter_span(self):
        """SRSS سه مود در ربع دهانه با مجموع مودی تحلیلی مقایسه می‌شود (طیف ثابت Sa = 1)."""
        modes = _pp_modes(3)
        model = MR._pinned_pinned(N)
        r = solve_space_frame_spectrum(model, FLAT, directions=("Y",), n_modes=3,
                                       method="SRSS", allow_releases=True)
        self.assertLess(abs(r.directions["Y"].periods[0] / (2 * math.pi / modes[0][0]) - 1.0), 1e-3)
        k = N // 4
        x = L * k / N
        ex = math.sqrt(sum((g * phi(x) / w ** 2) ** 2 for w, g, phi in modes))
        fe = abs(r.directions["Y"].displacements[k + 1][1])
        self.assertLess(abs(fe - ex) / ex, 1e-2)

    def test_srss_and_cqc_agree_for_separated_modes(self):
        model = MR._pinned_pinned(N)
        srss = solve_space_frame_spectrum(model, FLAT, directions=("Y",), n_modes=3, method="SRSS",
                                          allow_releases=True)
        cqc = solve_space_frame_spectrum(model, FLAT, directions=("Y",), n_modes=3, method="CQC",
                                         allow_releases=True)
        k = N // 4 + 1
        a = srss.directions["Y"].displacements[k][1]
        b = cqc.directions["Y"].displacements[k][1]
        self.assertLess(abs(a - b) / abs(a), 1e-3)
        self.assertEqual(srss.method, "SRSS")
        self.assertEqual(cqc.method, "CQC")

if __name__ == "__main__":
    unittest.main()
