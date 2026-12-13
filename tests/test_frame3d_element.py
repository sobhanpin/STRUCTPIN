"""تست‌های عنصر تیر-ستون فضایی سه‌بعدی (محورهای محلی، ماتریس سختی، تبدیل، حرکت صلب).

این تست‌ها به نمایشگر یا tkinter نیاز ندارند.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_element.py" -v
"""

import math
import unittest

from structpin.fem.frame3d_element import (
    POLE_TOL,
    check_local_stiffness,
    element_stiffness_global,
    element_stiffness_local,
    is_sign_sensitive,
    member_axes,
    near_vertical_ratio,
    transformation_12,
)
from structpin.model.structural_model import ModelError


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _assert_vec_close(test, actual, expected, places=12):
    test.assertEqual(len(actual), len(expected))
    for a, e in zip(actual, expected):
        test.assertAlmostEqual(a, e, places=places)


RIGID_REL_TOL = 1e-12


def _rigid_modes():
    modes = []
    for t in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
        modes.append((t, (0, 0, 0)))
    for w in ((1, 0, 0), (0, 1, 0), (0, 0, 1)):
        modes.append(((0, 0, 0), w))
    return modes


def rigid_body_residuals(E, G, A, Iy, Iz, J, p_i, p_j, ref=None):
    """برای شش حرکت صلب مستقل، باقیماندهٔ نسبی K·d و کران مجاز را برمی‌گرداند.

    باقیماندهٔ نسبی = max|K·d| / (max|K| · max|d|)؛ کران = RIGID_REL_TOL · max|K| · max|d|.
    این تابع در تست عادی و در بررسی جهش (mutation) با همان منطق استفاده می‌شود.
    """
    x, y, z, L = member_axes(p_i, p_j, ref=ref)
    k_local = element_stiffness_local(E, G, A, Iy, Iz, J, L)
    T = transformation_12((x, y, z))
    K = element_stiffness_global(k_local, T)
    scale = max(abs(v) for row in K for v in row)

    rows = []
    for trans, omega in _rigid_modes():
        d = []
        for p in (p_i, p_j):
            wp = _cross(omega, p)
            d.extend(trans[k] + wp[k] for k in range(3))
            d.extend(omega)
        d_norm = max(abs(v) for v in d)
        residual_vec = [sum(K[r][c] * d[c] for c in range(12)) for r in range(12)]
        residual = max(abs(v) for v in residual_vec) / (scale * d_norm)
        rows.append((trans, omega, residual, RIGID_REL_TOL))
    return rows


class MemberAxesTest(unittest.TestCase):

    def test_horizontal_member_along_x_uses_global_z_as_local_z(self):
        x, y, z, L = member_axes((0, 0, 0), (3, 0, 0))
        self.assertAlmostEqual(L, 3.0)
        _assert_vec_close(self, x, (1.0, 0.0, 0.0))
        _assert_vec_close(self, y, (0.0, 1.0, 0.0))
        _assert_vec_close(self, z, (0.0, 0.0, 1.0))

    def test_vertical_member_uses_global_x_as_local_z(self):
        x, y, z, L = member_axes((0, 0, 0), (0, 0, 3))
        self.assertAlmostEqual(L, 3.0)
        _assert_vec_close(self, x, (0.0, 0.0, 1.0))
        _assert_vec_close(self, z, (1.0, 0.0, 0.0))
        _assert_vec_close(self, y, (0.0, -1.0, 0.0))

    def test_inclined_member_with_reference_gives_expected_local_z(self):
        # x = (0.6, 0, 0.8)؛ مؤلفهٔ عمود Z بر x برابر (-0.8, 0, 0.6) است.
        x, y, z, L = member_axes((0, 0, 0), (3, 0, 4), ref=(0, 0, 1))
        self.assertAlmostEqual(L, 5.0)
        _assert_vec_close(self, x, (0.6, 0.0, 0.8))
        _assert_vec_close(self, z, (-0.8, 0.0, 0.6))
        _assert_vec_close(self, y, _cross(z, x))

    def test_axes_are_orthonormal_and_right_handed(self):
        cases = [
            ((1, 2, 3), (4, -1, 2)),
            ((0, 0, 0), (-2, 5, 1)),
            ((5, -3, 2), (5, -3, -4)),
        ]
        for p_i, p_j in cases:
            x, y, z, _ = member_axes(p_i, p_j)
            for a in (x, y, z):
                self.assertAlmostEqual(_dot(a, a), 1.0, places=12)
            self.assertAlmostEqual(_dot(x, y), 0.0, places=12)
            self.assertAlmostEqual(_dot(y, z), 0.0, places=12)
            self.assertAlmostEqual(_dot(x, z), 0.0, places=12)
            _assert_vec_close(self, _cross(x, y), z)

    def test_reference_parallel_to_member_is_rejected(self):
        with self.assertRaises(ModelError):
            member_axes((0, 0, 0), (3, 0, 0), ref=(1, 0, 0))

    def test_zero_length_member_is_rejected(self):
        with self.assertRaises(ModelError):
            member_axes((1, 1, 1), (1, 1, 1))

    def test_zero_reference_vector_is_rejected(self):
        with self.assertRaises(ModelError):
            member_axes((0, 0, 0), (3, 0, 0), ref=(0, 0, 0))


class ElementStiffnessTest(unittest.TestCase):

    E, G, A, Iy, Iz, J, L = 2.0e11, 7.5e10, 0.01, 2.0e-5, 5.0e-5, 3.0e-5, 3.0

    def _k(self):
        return element_stiffness_local(self.E, self.G, self.A, self.Iy, self.Iz, self.J, self.L)

    def test_local_matrix_is_symmetric(self):
        k = self._k()
        for r in range(12):
            for c in range(12):
                self.assertAlmostEqual(k[r][c], k[c][r], places=6)

    def test_axial_torsion_and_bending_entries_match_closed_forms(self):
        k = self._k()
        E, A, L, Iy, Iz, J, G = self.E, self.A, self.L, self.Iy, self.Iz, self.J, self.G
        self.assertAlmostEqual(k[0][0], E * A / L, places=3)
        self.assertAlmostEqual(k[0][6], -E * A / L, places=3)
        self.assertAlmostEqual(k[3][3], G * J / L, places=3)
        self.assertAlmostEqual(k[3][9], -G * J / L, places=3)
        # خمش در صفحهٔ xy با Iz: v1 و tz1
        self.assertAlmostEqual(k[1][1], 12 * E * Iz / L ** 3, places=3)
        self.assertAlmostEqual(k[1][5], 6 * E * Iz / L ** 2, places=3)
        self.assertAlmostEqual(k[5][5], 4 * E * Iz / L, places=3)
        # خمش در صفحهٔ xz با Iy: w1 و ty1
        self.assertAlmostEqual(k[2][2], 12 * E * Iy / L ** 3, places=3)
        self.assertAlmostEqual(k[2][4], -6 * E * Iy / L ** 2, places=3)
        self.assertAlmostEqual(k[4][4], 4 * E * Iy / L, places=3)

    def test_transformation_matrix_is_orthogonal(self):
        x, y, z, _ = member_axes((0, 0, 0), (3, 0, 4), ref=(0, 0, 1))
        T = transformation_12((x, y, z))
        for r in range(12):
            for c in range(12):
                s = sum(T[r][k] * T[c][k] for k in range(12))
                self.assertAlmostEqual(s, 1.0 if r == c else 0.0, places=12)

    def test_rigid_body_modes_produce_no_nodal_forces(self):
        """حرکت صلب (انتقال و دوران) نباید نیرو تولید کند: K_global · d_rigid = 0.

        معیار: خطای نسبی باقیمانده (max|K·d| / (max|K|·max|d|)) باید از RIGID_REL_TOL کمتر باشد.
        """
        for trans, omega, residual, bound in rigid_body_residuals(
            self.E, self.G, self.A, self.Iy, self.Iz, self.J,
            (1.0, 2.0, 0.5), (4.0, -1.0, 3.0), ref=(0.2, 0.1, 1.0),
        ):
            self.assertLessEqual(
                residual, bound,
                msg=f"rigid mode trans={trans} rot={omega}: residual={residual:.3e} > bound={bound:.3e}",
            )


class ScaleRobustnessTest(unittest.TestCase):
    """ایمنی عددی: بزرگی یا کوچکی بردار مرجع، سرریز طول و مقادیر میانی."""

    def test_huge_reference_vector_gives_same_axes_as_unit_reference(self):
        """بردار مرجع ۱e200 نباید به‌اشتباه موازی شناخته شود؛ جهت آن مهم است، نه اندازه‌اش."""
        x, y, z, _ = member_axes((0, 0, 0), (3, 0, 0), ref=(1e200, 0, 1e200))
        _assert_vec_close(self, x, (1.0, 0.0, 0.0))
        _assert_vec_close(self, z, (0.0, 0.0, 1.0))
        _assert_vec_close(self, y, (0.0, 1.0, 0.0))

    def test_tiny_reference_vector_is_normalized(self):
        x, y, z, _ = member_axes((0, 0, 0), (3, 0, 0), ref=(1e-200, 0, 1e-200))
        _assert_vec_close(self, z, (0.0, 0.0, 1.0))

    def test_huge_parallel_reference_is_still_rejected(self):
        with self.assertRaises(ModelError):
            member_axes((0, 0, 0), (3, 0, 0), ref=(1e200, 0, 0))

    def test_nonfinite_reference_component_is_rejected(self):
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaises(ModelError):
                    member_axes((0, 0, 0), (3, 0, 0), ref=(value, 0, 1))

    def test_coordinate_difference_overflow_is_rejected_not_nan(self):
        """قبلاً اختلاف سرریز شده محورهای NaN بی‌صدا تولید می‌کرد؛ اکنون باید ModelError باشد."""
        with self.assertRaises(ModelError):
            member_axes((-1e308, 0, 0), (1e308, 0, 0))

    def test_large_but_representable_length_gives_finite_axes(self):
        x, y, z, L = member_axes((0, 0, 0), (1e200, 0, 0))
        _assert_vec_close(self, x, (1.0, 0.0, 0.0))
        self.assertTrue(math.isfinite(L))

    def test_length_scale_underflow_in_stiffness_is_rejected(self):
        """L = 1e200 ⇒ 12EI/L³ زیرسرریز می‌کند؛ باید ModelError باشد، نه ماتریس با صفر در قطر."""
        E, G, A, Iy, Iz, J = 2.0e11, 7.5e10, 0.01, 2.0e-5, 5.0e-5, 3.0e-5
        k = element_stiffness_local(E, G, A, Iy, Iz, J, 1e200)
        with self.assertRaises(ModelError):
            check_local_stiffness(k, E, G, A, Iy, Iz, J)

    def test_stiffness_overflow_from_modulus_and_area_is_rejected(self):
        E, G, A, Iy, Iz, J = 1e308, 1e308, 1e10, 2.0e-5, 5.0e-5, 3.0e-5
        k = element_stiffness_local(E, G, A, Iy, Iz, J, 3.0)
        with self.assertRaises(ModelError):
            check_local_stiffness(k, E, G, A, Iy, Iz, J)

    def test_normal_element_passes_stiffness_check(self):
        E, G, A, Iy, Iz, J = 2.0e11, 7.5e10, 0.01, 2.0e-5, 5.0e-5, 3.0e-5
        k = element_stiffness_local(E, G, A, Iy, Iz, J, 3.0)
        check_local_stiffness(k, E, G, A, Iy, Iz, J)  # must not raise


class AxisConventionP1Test(unittest.TestCase):
    """قرارداد محور محلی P1: قاعدهٔ Z، تکینگی فقط روی قائم دقیق، و پیوستگی در بقیه‌ی فضا."""

    @staticmethod
    def _tilt(theta, length=1.0):
        return member_axes((0.0, 0.0, 0.0), (length * math.sin(theta), 0.0, length * math.cos(theta)))

    # T1: اعضای افقی در چهار جهت
    def test_T1_horizontal_members_in_all_four_directions(self):
        cases = {
            (3, 0, 0): ((1, 0, 0), (0, 0, 1), (0, 1, 0)),
            (-3, 0, 0): ((-1, 0, 0), (0, 0, 1), (0, -1, 0)),
            (0, 3, 0): ((0, 1, 0), (0, 0, 1), (-1, 0, 0)),
            (0, -3, 0): ((0, -1, 0), (0, 0, 1), (1, 0, 0)),
        }
        for d, (ex, ez, ey) in cases.items():
            with self.subTest(direction=d):
                x, y, z, _ = member_axes((0, 0, 0), d)
                _assert_vec_close(self, x, ex)
                _assert_vec_close(self, z, ez)
                _assert_vec_close(self, y, ey)

    # T2: اعضای قائم بالا و پایین (قرارداد قائم دقیق z = +X)
    def test_T2_exact_vertical_members_up_and_down(self):
        x, y, z, _ = member_axes((0, 0, 0), (0, 0, 3))
        _assert_vec_close(self, x, (0, 0, 1)); _assert_vec_close(self, z, (1, 0, 0)); _assert_vec_close(self, y, (0, -1, 0))
        x, y, z, _ = member_axes((0, 0, 3), (0, 0, 0))
        _assert_vec_close(self, x, (0, 0, -1)); _assert_vec_close(self, z, (1, 0, 0)); _assert_vec_close(self, y, (0, 1, 0))

    # T3: اعضای مایل عمومی: متعامد، راست‌گرد، و z به سمت بالا (z·Z ≥ 0)
    def test_T3_generic_members_orthonormal_right_handed_and_upward_z(self):
        for p_j in [(1, 2, 3), (4, -1, 2), (-2, 5, 1), (0.3, -0.7, 0.05), (1e-3, 0, 2)]:
            with self.subTest(p_j=p_j):
                x, y, z, _ = member_axes((0, 0, 0), p_j)
                for a in (x, y, z):
                    self.assertAlmostEqual(_dot(a, a), 1.0, places=12)
                self.assertAlmostEqual(_dot(x, z), 0.0, places=12)
                self.assertAlmostEqual(_dot(x, y), 0.0, places=12)
                self.assertAlmostEqual(_dot(y, z), 0.0, places=12)
                _assert_vec_close(self, _cross(x, y), z)
                self.assertGreaterEqual(z[2], 0.0)

    # T4: پیوستگی روی شبکه‌های متراکم؛ هر سوئیچ ناخواستهٔ محور در هر محلی را آشکار می‌کند.
    # کران: برای قاعدهٔ Z، |∂z/∂x| ≲ 1/s، پس |Δz| ≤ 2·|Δx|/min(s) برای هر جفت مجاور.
    # یک سوئیچ محور (چرخش π) جهش O(1) با Δx کوچک می‌دهد و این کران را نقض می‌کند.
    def test_T4_continuity_near_vertical_both_sides_sign_flip_only_at_pole(self):
        import random

        def check_pair(xa, za, sa, xb, zb, sb, where):
            dx = math.sqrt(sum((p - q) ** 2 for p, q in zip(xa, xb)))
            dz = math.sqrt(sum((p - q) ** 2 for p, q in zip(za, zb)))
            bound = 2.0 * dx / min(sa, sb) + 1e-13
            self.assertLessEqual(dz, bound, msg=f"switch/jump at {where}: dz={dz:.3e} > {bound:.3e}")

        # (1) مسیر XZ دو طرفه، ۲۰۰۰ نمونه‌ی لگاریتمی از ۱e-11 تا ۰.۱
        thetas = [10 ** (-11 + 10.0 * k / 1999) for k in range(2000)]
        for sign in (1.0, -1.0):
            prev = None
            for th in thetas:
                th_s = sign * th
                x, y, z, _ = self._tilt(th_s)
                for a in (x, y, z):
                    self.assertAlmostEqual(_dot(a, a), 1.0, places=12)
                self.assertAlmostEqual(_dot(x, z), 0.0, places=12)
                self.assertAlmostEqual(_dot(y, z), 0.0, places=12)
                self.assertGreaterEqual(z[2], 0.0)
                self.assertGreater(-sign * z[0], 0.0)  # علامت: θ>0 ⇒ z_x<0 ؛ θ<0 ⇒ z_x>0
                if prev is not None:
                    xp, zp, sp, _ = prev
                    check_pair(xp, zp, sp, x, z, th, f"XZ sweep θ={th_s:.3e}")
                prev = (x, z, th, th_s)

        # (2) جاروی آزیموتال حول قطب در چند فاصلهٔ کوچک تا بزرگ
        for s_val in (1e-8, 1e-6, 1e-4, 1e-2, 0.3):
            n = 4000
            pts = []
            for k in range(n + 1):
                phi = 2.0 * math.pi * k / n
                x = (s_val * math.cos(phi), s_val * math.sin(phi), math.sqrt(1.0 - s_val * s_val))
                _, _, z, _ = member_axes((0.0, 0.0, 0.0), x)
                pts.append((x, z))
            for (xa, za), (xb, zb) in zip(pts, pts[1:]):
                check_pair(xa, za, s_val, xb, zb, s_val, f"azimuth sweep s={s_val:g}")

        # (3) نمونه‌های تصادفی روی کره (بذر ثابت) و جفت‌های بسیار نزدیک آن‌ها
        rng = random.Random(20240601)
        checked = 0
        while checked < 300:
            u = [rng.gauss(0.0, 1.0) for _ in range(3)]
            nu = math.sqrt(sum(c * c for c in u))
            x0 = tuple(c / nu for c in u)
            s0 = math.hypot(x0[0], x0[1])
            if s0 < 1e-6:
                continue
            v = [rng.gauss(0.0, 1.0) for _ in range(3)]
            x1 = [x0[k] + 1e-9 * v[k] for k in range(3)]
            n1 = math.sqrt(sum(c * c for c in x1))
            x1 = tuple(c / n1 for c in x1)
            _, _, za, _ = member_axes((0.0, 0.0, 0.0), x0)
            _, _, zb, _ = member_axes((0.0, 0.0, 0.0), x1)
            check_pair(x0, za, s0, x1, zb, math.hypot(x1[0], x1[1]), f"random sample {checked}")
            checked += 1

    def test_T4b_no_jump_at_old_threshold_location(self):
        """قبلاً در ~4.5e-5 رad سوئیچ ناپیوسته رخ می‌داد؛ اکنون باید پیوسته باشد."""
        th0 = 4.6e-5
        _, _, z0, _ = self._tilt(th0)
        _, _, z1, _ = self._tilt(th0 + 1e-9)
        self.assertLess(_m_dist(z0, z1), 3e-9)

    def test_T4c_pole_convention_inside_round_off_region_is_plus_X(self):
        for th in (0.0, 1e-13, -1e-13):
            with self.subTest(theta=th):
                x, y, z, _ = self._tilt(th)
                _assert_vec_close(self, z, (1, 0, 0))
                self.assertFalse(is_sign_sensitive(x, None))

    # T8: ref صریح — با ref خارج از تکینگی، عضو نزدیک قائم پیوسته است؛ ref کاربر رعایت می‌شود
    def test_T8_explicit_reference_gives_continuous_axes_near_vertical(self):
        zs = []
        for th in (1e-6, -1e-6):
            xx = (math.sin(th), 0.0, math.cos(th))
            _, _, z, _ = member_axes((0, 0, 0), xx, ref=(1, 0, 0))
            zs.append(z)
            self.assertGreater(z[0], 0.0)
            self.assertFalse(is_sign_sensitive(xx, (1, 0, 0)))
        self.assertLess(_m_dist(zs[0], zs[1]), 3e-6)

    def test_T8b_explicit_reference_is_honored_exactly(self):
        x, y, z, _ = member_axes((0, 0, 0), (3, 0, 0), ref=(1, 1, 0))
        _assert_vec_close(self, z, (0, 1, 0))
        _assert_vec_close(self, y, (0, 0, -1))  # y = z × x = Y × X = −Z


def _m_dist(a, b):
    return math.sqrt(sum((p - q) ** 2 for p, q in zip(a, b)))


class ExplicitReferenceStabilityTest(unittest.TestCase):
    """پایداری عددی ref صریح: مقیاس‌های بزرگ و کوچک، نزدیک به موازی، و موازی دقیق."""

    def _check_frame(self, x, y, z, ref):
        """باقیماندهٔ تجزیه‌ی ref در پایهٔ (x, z) باید صفر باشد؛ ref فقط روی x و z بسط می‌یابد."""
        rx = _dot(ref, x)
        rz = _dot(ref, z)
        ref_n = math.sqrt(sum(c * c for c in ref))
        resid = [ref[k] / ref_n - (rx * x[k] + rz * z[k]) / ref_n for k in range(3)]
        self.assertLess(math.sqrt(sum(c * c for c in resid)), 1e-13)
        self.assertGreater(rz, 0.0)  # z همسو با مؤلفهٔ عمود ref است

    # مقیاس‌های بزرگ و کوچک: جهت مهم است، اندازه نه
    def test_huge_and_tiny_reference_magnitudes_give_same_axes(self):
        for ref in [(1e200, 0.0, 1e200), (1e-200, 0.0, 1e-200), (1e-300, 0.0, 1e-300), (-1e200, 0.0, 1e200)]:
            with self.subTest(ref=ref):
                x, y, z, _ = member_axes((0, 0, 0), (3, 0, 0), ref=ref)
                _assert_vec_close(self, x, (1, 0, 0))
                expected_z = (0.0, 0.0, 1.0) if ref[2] > 0 or ref[0] < 0 else (0.0, 0.0, -1.0)
                _assert_vec_close(self, z, expected_z)
                self.assertAlmostEqual(_dot(x, z), 0.0, places=15)

    # نزدیک به موازی: مؤلفهٔ عمود بسیار کوچک ولی غیرصفر باید جهت درست بدهد
    def test_near_parallel_reference_gives_accurate_direction(self):
        cases = [
            ((1.0, 1e-12, 0.0), (0.0, 1.0, 0.0)),
            ((1.0, 1e-300, 0.0), (0.0, 1.0, 0.0)),
            ((1.0, 0.0, 1e-300), (0.0, 0.0, 1.0)),
            ((1e200, 1e188, 0.0), (0.0, 1.0, 0.0)),
        ]
        for ref, expected_z in cases:
            with self.subTest(ref=ref):
                x, y, z, _ = member_axes((0, 0, 0), (3, 0, 0), ref=ref)
                _assert_vec_close(self, z, expected_z, places=12)
                self.assertAlmostEqual(_dot(x, z), 0.0, places=15)
                self.assertAlmostEqual(_dot(y, z), 0.0, places=15)
                _assert_vec_close(self, _cross(x, y), z, places=12)

    def test_near_parallel_reference_on_diagonal_member_is_orthogonal_and_in_plane(self):
        d = (1.0, 2.0, 3.0)
        ref = (1.0 + 1e-12, 2.0, 3.0)
        x, y, z, _ = member_axes((0, 0, 0), d, ref=ref)
        self.assertAlmostEqual(_dot(x, z), 0.0, places=15)
        self._check_frame(x, y, z, ref)

    def test_nonfinite_or_zero_references_are_rejected(self):
        for ref in [(0.0, 0.0, 0.0), (float("nan"), 0.0, 1.0), (1.0, float("inf"), 0.0)]:
            with self.subTest(ref=ref):
                with self.assertRaises(ModelError):
                    member_axes((0, 0, 0), (3, 0, 0), ref=ref)

    # موازی دقیق: ModelError مشخص، حتی در مقیاس‌های بزرگ/کوچک و با مختصات بزرگ
    def test_exactly_parallel_references_are_rejected_at_every_scale(self):
        cases = [
            ((0, 0, 0), (3, 0, 0), (2.0, 0.0, 0.0)),
            ((0, 0, 0), (3, 0, 0), (1e200, 0.0, 0.0)),
            ((0, 0, 0), (3, 0, 0), (1e-200, 0.0, 0.0)),
            ((0, 0, 0), (1, 2, 3), (2.0 ** 200, 2.0 ** 201, 3.0 * 2.0 ** 200)),
            ((0, 0, 0), (1e200, 2e200, 3e200), (1.0, 2.0, 3.0)),
        ]
        for p_i, p_j, ref in cases:
            with self.subTest(p_j=p_j, ref=ref):
                with self.assertRaises(ModelError) as ctx:
                    member_axes(p_i, p_j, ref=ref)
                self.assertIn("موازی", str(ctx.exception))

    def test_large_coordinates_with_near_parallel_reference(self):
        x, y, z, _ = member_axes((0.0, 0.0, 0.0), (1e200, 0.0, 0.0), ref=(1.0, 1e-100, 0.0))
        _assert_vec_close(self, z, (0.0, 1.0, 0.0), places=12)
        self.assertAlmostEqual(_dot(x, z), 0.0, places=15)


if __name__ == "__main__":
    unittest.main()
