"""یکپارچگی زیرسیستم Frame3D: تعامل واقعی بارها، End Release، P-Delta، مودال، طیف و تاریخچه زمانی.

مراجع مستقل (بسته، نه خروجی همین موتور):
    - تیر ساده با بار گسترده: δ_mid = 5qL⁴/(384EI).
    - تیر ساده با بار متمرکز میانه: واکنش‌های P/2 (تعادل ایستا).
    - تیر ساده تحت گرادیان حرارتی (آزاد از لنگر): انحنای κ = α·gy، خیز میانه κL²/8.
    - تیر-ستون دوسرمفصل با بار گسترده عرضی و فشار محوری P: خیز میانه از حل تحلیلی معادلهٔ
      EIv″ + Pv = −(q/2)x(L−x) با شرط‌های مرزی v(0)=v(L)=0 (ضرایب در تابع مرجع داده شده‌اند).
    - ستون گیردار–گیردار با افزایش یکنواخت دما: نیروی محوری N = −EAαΔT؛ ناپایداری مرتبهٔ دوم
      در بار اویلر گیردار–گیردار P_cr = 4π²EI/L².
    - مدل مودال و طیفی: بارهای ایستای مدل نباید در پاسخ دینامیکی نشت کنند (مقایسهٔ دقیق با و بدون بار).

محدودیت‌ها: مرجع‌های بالا برای تیرها و ستون‌های منفرد هستند؛ قاب‌های ترکیبی سه‌بعدی فقط با مقایسهٔ
dense/sparse و سازگاری داخلی بررسی شده‌اند.
"""

import math
import unittest

from structpin.fem.frame3d import SpaceMechanismError, solve_space_frame
from structpin.fem.frame3d_modal import solve_space_frame_modal
from structpin.fem.frame3d_pdelta import SecondOrderInstabilityError, solve_space_frame_second_order
from structpin.fem.frame3d_spectrum import ResponseSpectrum, solve_space_frame_spectrum
from structpin.fem.frame3d_time_history import GroundMotion, solve_space_frame_time_history
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError

E = 2.0e11
NU = 0.3
A = 0.01
L = 3.0
IZ = A * (3e-3) ** 2
IY = 1.6 * IZ
J = IY + IZ
ALPHA = 1.2e-5
SPECTRUM = ResponseSpectrum((0.01, 0.5, 10.0), (0.5, 1.0, 0.3))


def _span(n=1, rel=False, alpha=0.0, loads=()):
    """تیر ساده در امتداد X (گره‌های i و j نقطه‌ای)؛ rel: آزادسازی تیغهٔ tz در دو سر (مفصل ساده)."""
    m = SpaceModel("span")
    m.add_material("s", E, NU, alpha, 7800.0)
    m.add_section("S", A, IY, IZ, J)
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, False, False)
    m.add_restraint(1, uy=True, uz=True, rx=True, ry=True)
    m.add_restraint(n + 1, uy=True, uz=True, rx=True, ry=True)
    for k in range(1, n):
        m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    if rel:
        m.add_member_release(1, "i", ("tz",))
        m.add_member_release(n, "j", ("tz",))
    for load in loads:
        load(m, n)
    return m


def _udl(q):
    def apply(m, n):
        for k in range(n):
            m.add_member_udl(k + 1, 0.0, q, 0.0)
    return apply


def _thermal(gy):
    def apply(m, n):
        for k in range(n):
            m.add_member_thermal(k + 1, 0.0, gy, 0.0)
    return apply


class StaticLoadIntegrationTest(unittest.TestCase):

    def test_uniform_load_with_releases_matches_simply_supported_closed_form(self):
        q = -1000.0
        n = 4
        for solver in ("dense", "sparse"):
            for rel in (True, False):
                with self.subTest(solver=solver, rel=rel):
                    r = solve_space_frame(_span(n, rel, loads=(_udl(q),)), solver=solver)
                    mid = r.displacements[n // 2 + 1][1]
                    exact = 5.0 * q * L ** 4 / (384.0 * E * IZ)
                    self.assertLess(abs(mid / exact - 1.0), 1e-9)

    def test_point_load_reactions_with_release_are_half_load(self):
        P = 2000.0
        for solver in ("dense", "sparse"):
            m = SpaceModel("pt")
            m.add_material("s", E, NU, 0.0, 7800.0)
            m.add_section("S", A, IY, IZ, J)
            m.add_node(1, 0.0, 0.0, 0.0)
            m.add_node(2, L, 0.0, 0.0)
            m.add_member(1, 1, 2, "s", "S")
            m.add_restraint(1, True, True, True, True, False, False)
            m.add_restraint(1, uy=True, uz=True, rx=True, ry=True)
            m.add_restraint(2, uy=True, uz=True, rx=True, ry=True)
            m.add_member_release(1, "i", ("tz",))
            m.add_member_release(1, "j", ("tz",))
            m.add_member_point(1, L / 2, 0.0, -P, 0.0)
            r = solve_space_frame(m, solver=solver)
            self.assertAlmostEqual(r.reactions[1][1], P / 2, delta=1e-9 * P)
            self.assertAlmostEqual(r.reactions[2][1], P / 2, delta=1e-9 * P)
            self.assertAlmostEqual(r.reactions[1][5], 0.0, delta=1e-9 * P * L)

    def test_thermal_gradient_on_released_span_gives_free_curvature(self):
        gy = 20.0
        kappa = ALPHA * gy
        for solver in ("dense", "sparse"):
            r = solve_space_frame(_span(8, True, alpha=ALPHA, loads=(_thermal(gy),)), solver=solver)
            mid = r.displacements[5][1]
            self.assertLess(abs(abs(mid) / (kappa * L * L / 8.0) - 1.0), 1e-9, msg=solver)
            self.assertAlmostEqual(r.member_end_actions[1][0][5], 0.0, delta=1e-9)

    def test_combined_model_static_dense_sparse_parity(self):
        m = _combined()
        d = solve_space_frame(_combined(), solver="dense")
        s = solve_space_frame(m, solver="sparse")
        scale = max(abs(v) for comps in d.displacements.values() for v in comps)
        worst = max(abs(a - b) for n in d.displacements for a, b in zip(d.displacements[n], s.displacements[n]))
        self.assertLess(worst / scale, 1e-9)


class PdeltaLoadIntegrationTest(unittest.TestCase):

    def test_uniform_lateral_load_with_compression_matches_exact_beam_column(self):
        n = 8
        q = -1000.0
        P = 0.3 * math.pi ** 2 * E * IZ / L ** 2
        k = math.sqrt(P / (E * IZ))
        C = E * IZ * q / P ** 2
        x = L / 2.0
        B = C
        Aa = C * (1.0 - math.cos(k * L)) / math.sin(k * L)
        exact = (q / (2.0 * P)) * (x * x - L * x) - C + Aa * math.sin(k * x) + B * math.cos(k * x)
        for solver in ("dense", "sparse"):
            with self.subTest(solver=solver):
                m = _span(n, False, loads=(_udl(q),))
                m.add_nodal_load(n + 1, fx=-P)
                r, _ = solve_space_frame_second_order(m, solver=solver)
                self.assertLess(abs(r.displacements[n // 2 + 1][1] / exact - 1.0), 1e-4)

    def test_thermal_buckling_of_fixed_fixed_column_matches_euler(self):
        """کاهش ΔT تا ناپایداری: N = −EAαΔT؛ بار بحرانی گیردار–گیردار 4π²EI/L²."""
        n = 8
        Pcr = 4.0 * math.pi ** 2 * E * IZ / L ** 2
        dT_exact = Pcr / (A * E * ALPHA)

        def col(dT):
            m = SpaceModel("tc")
            m.add_material("s", E, NU, ALPHA, 7800.0)
            m.add_section("S", A, IY, IZ, J)
            for k in range(n + 1):
                m.add_node(k + 1, L * k / n, 0.0, 0.0)
            for k in range(n):
                m.add_member(k + 1, k + 1, k + 2, "s", "S")
            m.add_restraint(1, True, True, True, True, True, True)
            m.add_restraint(n + 1, True, True, True, True, True, True)
            for k in range(1, n):
                m.add_restraint(k + 1, uz=True, rx=True, ry=True)
            for k in range(n):
                m.add_member_thermal(k + 1, dT, 0.0, 0.0)
            return m

        for solver in ("dense", "sparse"):
            lo, hi = 0.5 * dT_exact, 2.0 * dT_exact
            for _ in range(40):
                mid = 0.5 * (lo + hi)
                try:
                    solve_space_frame_second_order(col(mid), solver=solver)
                    lo = mid
                except (SecondOrderInstabilityError, SpaceMechanismError):
                    # نزدیک بار بحرانی، مسیر dense تکینگی را «مکانیزم» گزارش می‌کند (رفتار مستند)؛ هر دو ناپایداری‌اند
                    hi = mid
            self.assertLess(abs(0.5 * (lo + hi) / dT_exact - 1.0), 1e-2, msg=solver)


class ModalSpectrumIntegrationTest(unittest.TestCase):

    def test_static_loads_do_not_leak_into_spectral_response(self):
        full = _combined()
        bare = _combined()
        bare.member_udls = []
        bare.member_thermals = []
        bare.member_points = []
        bare.nodal_loads = []
        a = solve_space_frame_spectrum(full, SPECTRUM, directions=("X", "Y", "Z"), n_modes=4,
                                       allow_releases=True)
        b = solve_space_frame_spectrum(bare, SPECTRUM, directions=("X", "Y", "Z"), n_modes=4,
                                       allow_releases=True)
        for k in ("X", "Y", "Z"):
            self.assertEqual(a.directions[k].displacements, b.directions[k].displacements, msg=k)

    def test_spectral_dense_sparse_parity_on_combined_model(self):
        d = solve_space_frame_spectrum(_combined(), SPECTRUM, directions=("X", "Y", "Z"), n_modes=4,
                                       allow_releases=True)
        s = solve_space_frame_spectrum(_combined(), SPECTRUM, directions=("X", "Y", "Z"), n_modes=4,
                                       allow_releases=True, solver="sparse")
        for k in ("X", "Y", "Z"):
            scale = max(abs(v) for comps in d.directions[k].displacements.values() for v in comps)
            worst = max(abs(a - b) for n in d.directions[k].displacements
                        for a, b in zip(d.directions[k].displacements[n], s.directions[k].displacements[n]))
            self.assertLess(worst / scale, 1e-7, msg=k)

    def test_modal_frequencies_dense_sparse_on_combined_model(self):
        d = solve_space_frame_modal(_combined(), n_modes=4, allow_releases=True)
        s = solve_space_frame_modal(_combined(), n_modes=4, allow_releases=True, solver="sparse")
        for a, b in zip(d.omega, s.omega):
            self.assertLess(abs(a - b) / a, 1e-8)


class TimeHistoryIntegrationTest(unittest.TestCase):

    def test_loaded_released_model_is_rejected_explicitly(self):
        m = _combined()
        with self.assertRaises(ModelError):
            solve_space_frame_time_history(m, GroundMotion(0.002, {"Y": (0.0, 0.0)}), allow_releases=True)

    def test_unloaded_released_model_dense_sparse_parity(self):
        m = _span(4, True)
        gm = GroundMotion(0.002, {"Y": tuple(0.3 * k for k in range(60))})
        d = solve_space_frame_time_history(m, gm, damping=0.05, allow_releases=True)
        s = solve_space_frame_time_history(_span(4, True), gm, damping=0.05, allow_releases=True, solver="sparse")
        scale = max(abs(v) for row in d.displacements[3] for v in row) or 1.0
        worst = max(abs(a - b) for row1, row2 in zip(d.displacements[3], s.displacements[3])
                    for a, b in zip(row1, row2))
        self.assertLess(worst / scale, 1e-9)


def _combined():
    """قاب سه‌بعدی نامتقارن با آزادسازی، بار گسترده، حرارتی، متمرکز میانی و بار گرهی (ترکیب بارها)."""
    m = SpaceModel("combo")
    m.add_material("s", E, NU, ALPHA, 7800.0)
    m.add_section("S", A, IY, IZ, J)
    pts = {1: (0, 0, 0), 2: (0, 0, 3), 3: (4.3, 0, 3), 4: (0, 2.6, 3), 5: (4.3, 2.6, 3), 6: (4.3, 0, 0)}
    for k, p in pts.items():
        m.add_node(k, *p)
    m.add_member(1, 1, 2, "s", "S")
    m.add_member(2, 2, 3, "s", "S")
    m.add_member(3, 2, 4, "s", "S")
    m.add_member(4, 3, 5, "s", "S")
    m.add_member(5, 4, 5, "s", "S")
    m.add_member(6, 6, 3, "s", "S")
    m.add_restraint(1, True, True, True, True, True, True)
    m.add_restraint(6, True, True, True, True, True, True)
    m.add_restraint(4, True, True, True, False, False, False)
    m.add_member_release(3, "j", ("tz",))
    m.add_member_udl(2, 0.0, 0.0, -500.0)
    m.add_member_thermal(5, 15.0, 0.0, 0.0)
    m.add_member_point(4, 0.5, 0.0, 300.0, 0.0)
    m.add_nodal_load(5, fx=2.0, fy=-1.0)
    return m


if __name__ == "__main__":
    unittest.main()
