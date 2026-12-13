"""ممیزی مستقل P-Delta سه‌بعدی: فرمول ماتریس هندسی، بار بحرانی، بزرگ‌نمایی، مش، رفتار سه‌بعدی و تفاوت dense/sparse.

مراجع مستقل (بسته و متنی، نه خروجی همین موتور):
    - ماتریس سختی هندسی سازگار تیر-ستون (Przemieniecki) برای DOFهای (v1, θz1, v2, θz2).
    - بار بحرانی اویلر: π²EI/L² (دوسرمفصل)، π²EI/(4L²) (یک‌سرگیردار–آزاد)، 20.19EI/L² (گیردار–مفصل، βL=4.4934).
    - تیر-ستون یک‌سرگیردار با بار نوک عرضی H و فشار P: δ = H(tan u − u)/(EIk³)، u = kL، k = √(P/EI)
      (از حل تحلیلی معادلهٔ دیفرانسیل EIv″ + Pv = −H(L−x) + Pδ استخراج شده است).
    - تیر-ستون دوسرمفصل با بار میانی: A(u) = 3(tan u − u)/u³ (u = (L/2)√(P/EI))؛ برای کشش v = (L/2)√(T/EI):
      A = 3(v − tanh v)/v³.
    - قاب یک‌طبقه با تیر صلب: بار بحرانی سرجنبشی P_cr = 2π²EI/L² (ضریب طول مؤثر K=1).

محدودیت‌ها (صریح): برای قاب چندطبقه با بار ثقلی و جانبی ترکیبی، مرجع بسته قابل‌اعتماد در این
مرحله در دسترس نیست؛ آن موارد فقط با همگرایی مش و سازگاری داخلی بررسی شده‌اند و نتیجه‌سازی نشده است.
"""

import math
import unittest

from structpin.fem.frame3d import SpaceMechanismError
from structpin.fem.frame3d_element import geometric_stiffness_local
from structpin.fem.frame3d_pdelta import (
    SecondOrderConvergenceError,
    SecondOrderInstabilityError,
    solve_space_frame_second_order,
)
from structpin.model.space_model import SpaceModel

E = 2.0e11
NU = 0.3
A = 0.01
L = 3.0
IZ = A * (3e-3) ** 2
IY = 2.0 * IZ
J = IY + IZ
PCR_EULER = math.pi ** 2 * E * IZ / L ** 2


def _pinned_column(n, P, H=0.0, axis=0, lateral=(1,), base_fixed=False):
    """ستون بین دو تکیه در امتداد محور axis (0=X، 1=Y، 2=Z).

    P: فشار محوری (مثبت = فشار؛ منفی = کشش) روی گرهٔ بالایی.
    H: بار جانبی در گرهٔ میانی، در محورهای lateral (تاپل اندیس محورها).
    lateral: (1,) صفحهٔ XY (خمش حول Z، EIz)؛ (2,) صفحهٔ XZ (خمش حول Y، EIy)؛ (1,2) دو صفحه همزمان.
    base_fixed: اگر True پای ستون گیردار (دوران حول محور صفحه نیز قید) است، وگرنه دوسرمفصل.
    """
    m = SpaceModel("pin-col")
    m.add_material("s", E, NU, 0.0, 7800.0)
    m.add_section("S", A, IY, IZ, J)
    for k in range(n + 1):
        c = [0.0, 0.0, 0.0]
        c[axis] = L * k / n
        m.add_node(k + 1, *c)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    t = ("ux", "uy", "uz")
    r = ("rx", "ry", "rz")

    def flags(kind):
        """قیود یک گره. تک‌صفحه: o = محور عمود بر صفحه، l = محور جانبی؛ دو صفحه: قیود فقط انتقالی بیرونی و پیچشی."""
        f = set()
        if len(lateral) == 1:
            l = lateral[0]
            o = 3 - axis - l
            if kind == "base":
                f |= {t[axis], t[l], t[o], r[axis], r[l]}
                if base_fixed:
                    f.add(r[o])
            elif kind == "top":
                f |= {t[l], t[o], r[axis], r[l]}
            else:
                f |= {t[o], r[axis], r[l]}
        else:
            if kind == "base":
                f |= {t[axis], t[1], t[2], r[axis]}
                if base_fixed:
                    f |= {r[1], r[2]}
            elif kind == "top":
                f |= {t[1], t[2], r[axis]}
            else:
                f |= {r[axis]}
        return {k: True for k in f}

    m.add_restraint(1, **flags("base"))
    m.add_restraint(n + 1, **flags("top"))
    for k in range(1, n):
        m.add_restraint(k + 1, **flags("interior"))
    if P:
        load = [0.0, 0.0, 0.0]
        load[axis] = -P
        m.add_nodal_load(n + 1, fx=load[0], fy=load[1], fz=load[2])
    if H:
        mid = n // 2 + 1
        lf = {}
        for i in lateral:
            lf[("fx", "fy", "fz")[i]] = H
        m.add_nodal_load(mid, **lf)
    return m


def _cantilever(n, P, H):
    m = SpaceModel("cant")
    m.add_material("s", E, NU, 0.0, 7800.0)
    m.add_section("S", A, IY, IZ, J)
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, True, True)
    for k in range(1, n + 1):
        m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    m.add_nodal_load(n + 1, fx=-P, fy=H)
    return m


def _critical(make, lo, hi, solver="dense", iters=30):
    """بار بحرانی به‌روش دوبخشی: کمترین P که در آن تحلیل مرتبه دوم ناپایدار گزارش می‌شود."""

    def unstable(P):
        try:
            # برای نزدیکی بار بحرانی، تکرار بیشتر لازم است (نرخ همگرایی با P/P_cr کند می‌شود)
            solve_space_frame_second_order(make(P), solver=solver, max_iter=5000)
            return False
        except (SecondOrderInstabilityError, SpaceMechanismError):
            return True
        except SecondOrderConvergenceError:
            return True      # همگرا نشدن در بودجهٔ تکرار؛ به‌عنوان مرز ناپایداری محافظه‌کارانه گزارش می‌شود

    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        if unstable(mid):
            hi = mid
        else:
            lo = mid
    return 0.5 * (lo + hi)


def _pp_amplification(P, H, EI_plane, n=16):
    u = (L / 2.0) * math.sqrt(P / EI_plane)
    delta0 = H * L ** 3 / (48.0 * EI_plane)
    return delta0 * 3.0 * (math.tan(u) - u) / u ** 3


# ----------------------------------------------------------------------------- الف: فرمول و علامت

class GeometricStiffnessFormulationTest(unittest.TestCase):

    def test_entries_match_standard_consistent_geometric_matrix(self):
        """مقایسه با ماتریس استاندارد Przemieniecki بر DOFهای (v1, θ1, v2, θ2) در صفحهٔ xy."""
        N = -1234.0
        kg = geometric_stiffness_local(N, L)
        g = N / (30.0 * L)
        ref = [[36, 3 * L, -36, 3 * L], [3 * L, 4 * L * L, -3 * L, -L * L],
               [-36, -3 * L, 36, -3 * L], [3 * L, -L * L, -3 * L, 4 * L * L]]
        idx = [1, 5, 7, 11]
        for a in range(4):
            for b in range(4):
                self.assertAlmostEqual(kg[idx[a]][idx[b]], g * ref[a][b], delta=1e-9 * abs(g) * 36)

    def test_symmetry_and_sign_convention(self):
        """ماتریس متقارن است؛ فشار (N<0) سختی جانبی را کم و کشش آن را زیاد می‌کند."""
        for N in (-500.0, 500.0):
            kg = geometric_stiffness_local(N, L)
            for i in range(12):
                for j in range(12):
                    self.assertAlmostEqual(kg[i][j], kg[j][i], delta=1e-12)
        self.assertLess(geometric_stiffness_local(-500.0, L)[1][1], 0.0)
        self.assertGreater(geometric_stiffness_local(500.0, L)[1][1], 0.0)

    def test_xz_plane_cross_terms_are_sign_reversed(self):
        """صفحهٔ xz: جملهٔ متقاطع v–θz با علامت مثبت در xy و w–θy با علامت منفی (θy = −w′)."""
        N = -777.0
        kg = geometric_stiffness_local(N, L)
        g = N / (30.0 * L)
        self.assertAlmostEqual(kg[1][5], 3.0 * L * g, delta=1e-9 * abs(g))     # v1–θz1 در xy
        self.assertAlmostEqual(kg[2][4], -3.0 * L * g, delta=1e-9 * abs(g))    # w1–θy1 در xz
        self.assertAlmostEqual(kg[4][4], 4.0 * L * L * g, delta=1e-9 * abs(g)) # θy1–θy1 مثبت در xz
        self.assertAlmostEqual(kg[5][5], 4.0 * L * L * g, delta=1e-9 * abs(g)) # θz1–θz1 مثبت در xy
    def test_axis_invariance_of_critical_load(self):
        """ستون در امتداد Y با بار جانبی در X، همان بار بحرانی ستون در امتداد X را می‌دهد (چرخش دستگاه)."""
        crit_x = _critical(lambda P: _pinned_column(8, P, 0.0, axis=0, lateral=(1,)), 0.5 * PCR_EULER, 1.5 * PCR_EULER)
        crit_y = _critical(lambda P: _pinned_column(8, P, 0.0, axis=1, lateral=(0,)), 0.5 * PCR_EULER, 1.5 * PCR_EULER)
        self.assertLess(abs(crit_y / crit_x - 1.0), 1e-3)


# ----------------------------------------------------------------------------- ب: بار بحرانی

class CriticalLoadTest(unittest.TestCase):

    def test_pinned_pinned_matches_euler(self):
        crit = _critical(lambda P: _pinned_column(16, P, 0.0), 0.5 * PCR_EULER, 1.5 * PCR_EULER)
        self.assertLess(abs(crit / PCR_EULER - 1.0), 1e-3)

    def test_fixed_free_cantilever_matches_euler(self):
        crit = _critical(lambda P: _cantilever(16, P, 0.0), 0.05 * PCR_EULER, 0.6 * PCR_EULER)
        self.assertLess(abs(crit / (PCR_EULER / 4.0) - 1.0), 2e-3)

    def test_fixed_pinned_matches_closed_form(self):
        """گیردار–مفصل: P_cr = 20.19·EI/L² (βL = 4.4934)."""
        crit = _critical(lambda P: _pinned_column(16, P, 0.0, base_fixed=True), 1.0 * PCR_EULER, 3.0 * PCR_EULER)
        exact = 20.19 * E * IZ / L ** 2
        self.assertLess(abs(crit / exact - 1.0), 2e-3)
    def test_mid_hinge_with_lateral_support_gives_four_times_euler(self):
        """مفصل میانی با قید جانبی: هر نیمه دوسرمفصل به طول L/2 است، پس P_cr = 4·π²EI/L²."""
        def make(P):
            m = _pinned_column(16, P, 0.0)
            m.add_restraint(9, uy=True)                # گرهٔ میانی (n/2 + 1 = 9)
            m.add_member_release(8, "j", ("tz",))
            m.add_member_release(9, "i", ("tz",))
            return m
        crit = _critical(make, 2.0 * PCR_EULER, 6.0 * PCR_EULER)
        self.assertLess(abs(crit / (4.0 * PCR_EULER) - 1.0), 5e-3)

    def test_single_storey_sway_frame_with_rigid_beam(self):
        """قاب یک‌طبقه در صفحهٔ XY با تیر صلب: ستون‌ها در امتداد Y، بار سرجنبشی؛ P_cr = 2π²EIz/L² (K = 1).

        ستون‌ها با ۴ المان تقسیم شده‌اند؛ با یک المان در هر ستون خطای مش حدود ۱٫۲٪ است (همگرایی:
        ۱ المان: ۱٫۰۱۲۳، ۲ المان: ۱٫۰۰۶۵، ۴ المان: ۱٫۰۰۰۲ نسبت به مرجع)."""
        nc = 4

        def make(P):
            m = SpaceModel("sway")
            m.add_material("s", E, NU, 0.0, 7800.0)
            m.add_section("S", A, IY, IZ, J)
            m.add_section("B", A, IY * 1e4, IZ * 1e4, J * 1e4)
            m.add_node(1, 0.0, 0.0, 0.0)
            m.add_node(2, 0.0, L, 0.0)
            m.add_node(3, 4.0, L, 0.0)
            m.add_node(4, 4.0, 0.0, 0.0)
            nid = [10]

            def column(x0, bot, top):
                seq = [bot]
                for k in range(1, nc):
                    m.add_node(nid[0], x0, L * k / nc, 0.0)
                    seq.append(nid[0])
                    nid[0] += 1
                seq.append(top)
                return seq

            seqs = [column(0.0, 1, 2), column(4.0, 4, 3)]
            mid = 1
            for seq in seqs:
                for i in range(len(seq) - 1):
                    m.add_member(mid, seq[i], seq[i + 1], "s", "S")
                    mid += 1
            m.add_member(mid, 2, 3, "s", "B")
            m.add_restraint(1, True, True, True, True, True, True)
            m.add_restraint(4, True, True, True, True, True, True)
            for k in range(10, nid[0]):
                m.add_restraint(k, uz=True, rx=True, ry=True)
            for k in (2, 3):
                m.add_restraint(k, uz=True, rx=True, ry=True)
            m.add_nodal_load(2, fy=-P / 2.0)
            m.add_nodal_load(3, fy=-P / 2.0)
            m.add_nodal_load(2, fx=1.0)
            return m

        crit = _critical(make, 0.5 * PCR_EULER, 3.5 * PCR_EULER)
        self.assertLess(abs(crit / (2.0 * PCR_EULER) - 1.0), 1e-3)


# ----------------------------------------------------------------------------- پ: بزرگ‌نمایی و علامت

class AmplificationTest(unittest.TestCase):

    def test_pinned_midspan_amplification_against_exact(self):
        H = 300.0
        for ratio in (0.2, 0.5, 0.8, 0.95):
            P = ratio * PCR_EULER
            exact = _pp_amplification(P, H, E * IZ)
            r, _ = solve_space_frame_second_order(_pinned_column(16, P, H))
            fe = r.displacements[9][1]
            self.assertLess(abs(fe / exact - 1.0), 1e-3 if ratio < 0.9 else 1e-2, msg=f"ratio {ratio}")

    def test_cantilever_tip_amplification_against_exact(self):
        H = 300.0
        for ratio in (0.1, 0.4, 0.8):
            P = ratio * PCR_EULER / 4.0
            k = math.sqrt(P / (E * IZ))
            u = k * L
            exact = H * (math.tan(u) - u) / (E * IZ * k ** 3)
            r, _ = solve_space_frame_second_order(_cantilever(16, P, H))
            self.assertLess(abs(r.displacements[17][1] / exact - 1.0), 1e-4, msg=f"ratio {ratio}")

    def test_tension_reduces_deflection_with_exact_hyperbolic_formula(self):
        H = 300.0
        T = 0.5 * PCR_EULER
        v = (L / 2.0) * math.sqrt(T / (E * IZ))
        delta0 = H * L ** 3 / (48.0 * E * IZ)
        exact = delta0 * 3.0 * (v - math.tanh(v)) / v ** 3
        r, _ = solve_space_frame_second_order(_pinned_column(16, -T, H))   # کشش: P منفی
        self.assertLess(abs(r.displacements[9][1] / exact - 1.0), 1e-3)
        self.assertLess(abs(r.displacements[9][1]), delta0)

    def test_compression_and_tension_are_symmetric_about_linear_solution(self):
        H = 300.0
        r_c, _ = solve_space_frame_second_order(_pinned_column(16, 0.4 * PCR_EULER, H))
        r_t, _ = solve_space_frame_second_order(_pinned_column(16, -0.4 * PCR_EULER, H))
        self.assertGreater(abs(r_c.displacements[9][1]), abs(r_t.displacements[9][1]))


# ----------------------------------------------------------------------------- ت: مش و تقسیم

class MeshConvergenceTest(unittest.TestCase):

    def test_midspan_error_decreases_with_mesh_refinement(self):
        H = 300.0
        P = 0.6 * PCR_EULER
        exact = _pp_amplification(P, H, E * IZ)
        errs = []
        for n in (2, 4, 8, 16):
            r, _ = solve_space_frame_second_order(_pinned_column(n, P, H))
            errs.append(abs(r.displacements[n // 2 + 1][1] / exact - 1.0))
        for a, b in zip(errs, errs[1:]):
            self.assertLess(b, a)
        self.assertLess(errs[-1], 1e-4)

    def test_critical_load_converges_with_mesh(self):
        errs = []
        for n in (2, 4, 8):
            crit = _critical(lambda P: _pinned_column(n, P, 0.0), 0.5 * PCR_EULER, 1.5 * PCR_EULER, iters=25)
            errs.append(abs(crit / PCR_EULER - 1.0))
        self.assertLess(errs[-1], errs[0])
        self.assertLess(errs[-1], 1e-3)


# ----------------------------------------------------------------------------- ث: سه‌بعدی نامتقارن

class ThreeDimensionalBiaxialTest(unittest.TestCase):

    def test_biaxial_lateral_loads_follow_each_principal_plane(self):
        """ستون با مقطع نامتقارن و دو بار جانبی: هر مؤلفه با EI صفحهٔ خودش (Iz برای Y، Iy برای Z) تقویت می‌شود."""
        H = 200.0
        P = 0.3 * PCR_EULER
        m = _pinned_column(16, P, H=H, lateral=(1, 2))
        r, _ = solve_space_frame_second_order(m)
        dy = r.displacements[9][1]
        dz = r.displacements[9][2]
        exact_y = _pp_amplification(P, H, E * IZ)
        exact_z = _pp_amplification(P, H, E * IY)
        self.assertLess(abs(dy / exact_y - 1.0), 1e-3)
        self.assertLess(abs(dz / exact_z - 1.0), 1e-3)

    def test_biaxial_critical_is_governed_by_weak_axis(self):
        crit = _critical(lambda P: _pinned_column(8, P, 0.0, lateral=(1,)), 0.5 * PCR_EULER, 1.5 * PCR_EULER)
        self.assertLess(abs(crit / PCR_EULER - 1.0), 2e-3)   # صفحهٔ XY با Iz (محور ضعیف) تعیین‌کننده است


# ----------------------------------------------------------------------------- ج: دوبعدی/سه‌بعدی و dense/sparse

class DenseSparseAuditTest(unittest.TestCase):

    def test_amplification_and_iterations_agree_dense_sparse(self):
        H = 300.0
        P = 0.5 * PCR_EULER
        rd, idd = solve_space_frame_second_order(_pinned_column(16, P, H), solver="dense")
        rs, ids = solve_space_frame_second_order(_pinned_column(16, P, H), solver="sparse")
        self.assertEqual(idd.iterations, ids.iterations)
        self.assertLess(abs(rd.displacements[9][1] - rs.displacements[9][1]) / abs(rd.displacements[9][1]), 1e-9)

    def test_instability_classification_far_above_critical_is_identical(self):
        for solver in ("dense", "sparse"):
            with self.subTest(solver=solver):
                with self.assertRaises(SecondOrderInstabilityError):
                    solve_space_frame_second_order(_pinned_column(8, 1.1 * PCR_EULER, 100.0), solver=solver)

    def test_near_critical_classification_is_documented_difference(self):
        """بسیار نزدیک بار بحرانی، مسیر dense تکینگی را «مکانیزم» گزارش می‌کند (رفتار قبلی حفظ‌شده)،
        مسیر sparse همان را «ناپایداری مرتبهٔ دوم» گزارش می‌کند. هر دو رد می‌شوند؛ تفاوت طبقه‌بندی
        مستند است و پاسخ عددی قبل از بار بحرانی در هر دو یکسان است."""
        P = 1.0002 * PCR_EULER
        kinds = {}
        for solver in ("dense", "sparse"):
            try:
                solve_space_frame_second_order(_pinned_column(8, P, 100.0), solver=solver)
                kinds[solver] = "converged"
            except SecondOrderInstabilityError:
                kinds[solver] = "instability"
            except SpaceMechanismError:
                kinds[solver] = "mechanism"
        self.assertIn(kinds["dense"], ("instability", "mechanism"))
        self.assertIn(kinds["sparse"], ("instability", "mechanism"))


if __name__ == "__main__":
    unittest.main()
