"""تست‌های مهندسی مستقل قاب فضایی سه‌بعدی (مرجع: روابط تحلیلی و تعادل).

قرارداد علامت‌ها (ثابت، مطابق frame3d_element):
    - جابه‌جایی و دوران سراسری با قاعدهٔ دست‌راست؛ rz مثبت یعنی پادساعت‌گرد حول Z.
    - member_end_actions[m] = (q_i, q_j)؛ q نیرویی است که گره‌ها بر عضو وارد می‌کنند،
      در دستگاه محلی عضو با مؤلفه‌های (N, Vy, Vz, T, My, Mz).
      N مثبت یعنی کشش؛ در انتهای j کشش به صورت N = +P ظاهر می‌شود.
    - واکنش‌ها: نیرویی که تکیه‌گاه بر سازه وارد می‌کند، در دستگاه سراسری.
    - محورهای محلی: x از i به j؛ z پیش‌فرض Z سراسری (برای قائم دقیق X)؛ y = z × x.

محدودیت‌های موتور که این فایل آن‌ها را تست نمی‌کند (گزارش‌شده):
    - بار گسترده‌ی داخل عضو پشتیبانی نمی‌شود؛ تیر دوسر ساده با بار گسترده تست نشده است.
    - فنر، نشست تکیه‌گاه و قید مایل پشتیبانی نمی‌شوند.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_engineering.py" -v
"""

import math
import unittest

from structpin.fem.frame3d import solve_space_frame
from structpin.fem.frame3d_element import member_axes
from structpin.fem.linalg import SingularSystemError
from structpin.model.space_model import SpaceModel

E = 2.0e11
NU = 0.3
G = E / (2.0 * (1.0 + NU))
A = 0.01
IY = 2.0e-5
IZ = 5.0e-5
J = 3.0e-5


def _model(name, iy=IY, iz=IZ, j=J, a=A):
    m = SpaceModel(name)
    m.add_material("steel", E, NU)
    m.add_section("S", a, iy, iz, j)
    return m


def _rel(test, actual, expected, rel=1e-9, abs_tol=1e-15):
    test.assertTrue(
        math.isclose(actual, expected, rel_tol=rel, abs_tol=abs_tol),
        msg=f"actual={actual!r} expected={expected!r}",
    )


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _global_force(axes, q):
    """نیروی سراسری (۶ مؤلفه) متناظر با نیروی انتهایی محلی q؛ g = Rᵀ · q برای ترجمه و لنگر."""
    x, y, z = axes
    g = [0.0] * 6
    for part in (0, 1):
        for c in range(3):
            g[part * 3 + c] = x[c] * q[part * 3 + 0] + y[c] * q[part * 3 + 1] + z[c] * q[part * 3 + 2]
    return g


# ----------------------------------------------------------------------
# ۱. تیر دوسر ساده، بار متمرکز در وسط
# ----------------------------------------------------------------------

class SimplySupportedBeamTest(unittest.TestCase):
    """تیر روی محور X با تکیه‌گاه ساده در دو سر و بار قائم P در وسط (جهت Y).

    خمش در صفحهٔ xy است، پس ممان اینرسی خمشی Iz است.
    مراجع:
        δ_وسط = P L³ / (48 E Iz)
        R_تکیه‌گاه = P / 2
        M_وسط  = P L / 4
    """

    L = 6.0
    P = 1000.0

    def _beam(self, npts=3):
        m = _model("ss-beam")
        nodes = [(0.0, 0.0, 0.0), (self.L / 2, 0.0, 0.0), (self.L, 0.0, 0.0)]
        for k, (x, y, z) in enumerate(nodes, start=1):
            m.add_node(k, x, y, z)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_member(2, 2, 3, "steel", "S")
        # تکیهٔ ساده: گرهٔ ۱ انتقال کامل و دوران حول X مقید (جلوگیری از پیچش صلب)؛
        # گرهٔ ۳ فقط در Y و Z مقید (غلتکی در X). دوران حول Y و Z آزاد است.
        m.add_restraint(1, ux=True, uy=True, uz=True, rx=True)
        m.add_restraint(3, uy=True, uz=True)
        m.add_nodal_load(2, fy=-self.P)
        return m

    def test_midspan_deflection_matches_PL3_over_48EIz(self):
        r = solve_space_frame(self._beam())
        delta_exact = -self.P * self.L ** 3 / (48.0 * E * IZ)
        _rel(self, r.displacements[2][1], delta_exact)
        self.assertAlmostEqual(r.displacements[2][0], 0.0, places=12)
        self.assertAlmostEqual(r.displacements[2][2], 0.0, places=12)

    def test_support_reactions_are_half_the_load(self):
        r = solve_space_frame(self._beam())
        _rel(self, r.reactions[1][1], self.P / 2.0)
        _rel(self, r.reactions[3][1], self.P / 2.0)
        self.assertAlmostEqual(r.reactions[1][1] + r.reactions[3][1], self.P, places=6)
        # پیچش و لنگر خمشی روی تکیه‌گاه ساده صفر است؛ گرهٔ ۱ تنها مقیدِ پیچشی را دارد
        self.assertAlmostEqual(r.reactions[1][3], 0.0, places=6)

    def test_midspan_moment_is_PL_over_4_and_pin_moments_vanish(self):
        r = solve_space_frame(self._beam())
        M_mid = self.P * self.L / 4.0
        _, q1j = r.member_end_actions[1]
        q2i, _ = r.member_end_actions[2]
        _rel(self, abs(q1j[5]), M_mid)
        _rel(self, abs(q2i[5]), M_mid)
        q1i, _ = r.member_end_actions[1]
        _, q2j = r.member_end_actions[2]
        self.assertAlmostEqual(q1i[5], 0.0, places=6)  # تکیهٔ ساده: لنگر صفر
        self.assertAlmostEqual(q2j[5], 0.0, places=6)

    def test_joint_equilibrium_at_midspan_node(self):
        """جمع نیروهای انتهایی اعضا در گرهٔ میانی برابر بار اعمالی است (لنگر کل صفر)."""
        r = solve_space_frame(self._beam())
        q1i, q1j = r.member_end_actions[1]
        q2i, q2j = r.member_end_actions[2]
        for k in range(6):
            total = q1j[k] + q2i[k]
            expected = -self.P if k == 1 else 0.0
            self.assertAlmostEqual(total, expected, places=6, msg=f"component {k}")

    def test_global_equilibrium_of_forces_and_moments(self):
        m = self._beam()
        r = solve_space_frame(m)
        applied = [0.0, -self.P, 0.0, 0.0, 0.0, 0.0]
        total_f = [0.0] * 6
        for nid in (1, 3):
            for k in range(6):
                total_f[k] += r.reactions[nid][k]
        for k in range(6):
            total_f[k] += applied[k]
        for k in range(6):
            self.assertAlmostEqual(total_f[k], 0.0, delta=1e-6)


# ----------------------------------------------------------------------
# ۲. قاب سه‌بعدی واقعی در دو صفحهٔ متفاوت (L با اعضای روی XY و XZ)
# ----------------------------------------------------------------------

class SpaceLFrameTest(unittest.TestCase):
    """L فضایی: عضو a روی X (صفحهٔ XY) و عضو b روی Z (صفحهٔ XZ).

    A = (0,0,0) گیردار؛ B = (a,0,0)؛ C = (a,0,b). بار P در جهت Y در C.
    با قضیهٔ کاستیلیانو (ممان‌ها: عضو a: Mz=(a−x)P، T=bP؛ عضو b: Mz=(b−z)P):
        δ_Y(C) = P [ a b²/(G J) + a³/(3 E Iz) + b³/(3 E Iz) ]
    مؤلفه‌های ux و uz در C صفر است، و واکنش‌ها از استاتیک:
        R_A = (0, −P, 0)،  M_A = (bP, 0, −aP).
    """

    a = 3.0
    b = 2.0
    P = 1000.0

    def _frame(self):
        m = _model("L-frame")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, self.a, 0.0, 0.0)
        m.add_node(3, self.a, 0.0, self.b)
        m.add_member(1, 1, 2, "steel", "S")  # عضو روی X (صفحهٔ XY)
        m.add_member(2, 2, 3, "steel", "S")  # عضو روی Z (صفحهٔ XZ)
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_nodal_load(3, fy=self.P)
        return m

    def test_members_lie_in_two_different_planes(self):
        m = self._frame()
        r1 = m.nodes[2]; r0 = m.nodes[1]; r2 = m.nodes[3]
        self.assertAlmostEqual(r1.y - r0.y, 0.0); self.assertAlmostEqual(r1.z - r0.z, 0.0)  # عضو ۱ در XY
        self.assertAlmostEqual(r2.x - r1.x, 0.0); self.assertAlmostEqual(r2.y - r1.y, 0.0)  # عضو ۲ در XZ

    def test_tip_deflection_matches_castigliano(self):
        r = solve_space_frame(self._frame())
        a, b, P = self.a, self.b, self.P
        delta_exact = P * (a * b ** 2 / (G * J) + a ** 3 / (3 * E * IZ) + b ** 3 / (3 * E * IZ))
        _rel(self, r.displacements[3][1], delta_exact, rel=1e-9)

    def test_out_of_plane_components_at_tip_vanish(self):
        r = solve_space_frame(self._frame())
        delta = self.P * (self.a * self.b ** 2 / (G * J) + (self.a ** 3 + self.b ** 3) / (3 * E * IZ))
        self.assertLess(abs(r.displacements[3][0]), 1e-9 * delta)
        self.assertLess(abs(r.displacements[3][2]), 1e-9 * delta)

    def test_fixed_support_reactions_match_statics(self):
        r = solve_space_frame(self._frame())
        a, b, P = self.a, self.b, self.P
        _rel(self, r.reactions[1][1], -P, abs_tol=1e-6)
        for k, exp in enumerate((0.0, -P, 0.0)):
            self.assertAlmostEqual(r.reactions[1][k], exp, places=6)
        self.assertAlmostEqual(r.reactions[1][3], b * P, places=6)  # M_A,x = bP
        self.assertAlmostEqual(r.reactions[1][4], 0.0, places=6)
        self.assertAlmostEqual(r.reactions[1][5], -a * P, places=6)  # M_A,z = −aP

    def test_three_direction_force_and_moment_equilibrium(self):
        """تعادل کل حول مبدأ: F_تکیه + F_بار = 0 و M_تکیه + (r_C × F_بار) + M_بار = 0."""
        r = solve_space_frame(self._frame())
        a, b, P = self.a, self.b, self.P
        F = (0.0, P, 0.0)
        rC = (a, 0.0, b)
        r_cross_F = (rC[1] * F[2] - rC[2] * F[1], rC[2] * F[0] - rC[0] * F[2], rC[0] * F[1] - rC[1] * F[0])
        applied = [F[0], F[1], F[2], r_cross_F[0], r_cross_F[1], r_cross_F[2]]
        total = [r.reactions[1][k] + applied[k] for k in range(6)]
        for k in range(6):
            self.assertAlmostEqual(total[k], 0.0, delta=1e-6, msg=f"component {k}")


# ----------------------------------------------------------------------
# ۳. مکانیزم خارج از صفحه و پایداری
# ----------------------------------------------------------------------

class OutOfPlaneMechanismTest(unittest.TestCase):
    """قاب مسطح در XY با بار افقی. بدون قید خارج از صفحه (uz، rx، ry) مکانیزم است."""

    def _portal(self, out_of_plane):
        m = _model("portal")
        coords = {1: (0.0, 0.0), 2: (0.0, 4.0), 3: (6.0, 4.0), 4: (6.0, 0.0)}
        for nid, (x, y) in coords.items():
            m.add_node(nid, x, y, 0.0)
        for mid, ni, nj in [(1, 1, 2), (2, 2, 3), (3, 3, 4)]:
            m.add_member(mid, ni, nj, "steel", "S")
        # پای ستون‌ها: در صفحه (ux, uy, rz) مقید. خارج از صفحه (uz, rx, ry) فقط در حالت
        # پایدار مقید است؛ در حالت مکانیزم آزاد می‌ماند (ستون‌ها می‌توانند خارج از صفحه بچرخند).
        for nid in (1, 4):
            m.add_restraint(nid, ux=True, uy=True, rz=True,
                            uz=out_of_plane, rx=out_of_plane, ry=out_of_plane)
        m.add_nodal_load(2, fx=10.0)
        return m

    def test_missing_out_of_plane_restraint_is_reported_as_unstable(self):
        with self.assertRaises(SingularSystemError) as ctx:
            solve_space_frame(self._portal(out_of_plane=False))
        self.assertIn("unstable", str(ctx.exception))
        self.assertIn("portal", str(ctx.exception))

    def test_stable_portal_with_out_of_plane_restraints_is_not_flagged(self):
        r = solve_space_frame(self._portal(out_of_plane=True))
        self.assertGreater(abs(r.displacements[2][0]), 0.0)
        self.assertAlmostEqual(r.displacements[2][2], 0.0, places=12)

    def test_stiff_contrast_stable_model_is_not_flagged(self):
        """مدل پایدار با نسبت سختی بزرگ (ستون‌ها ۱e4 برابر تیر) نباید مکانیزم تشخیص داده شود."""
        m = SpaceModel("contrast")
        m.add_material("steel", E, NU)
        m.add_section("col", 1e4 * A, 1e4 * IY, 1e4 * IZ, 1e4 * J)
        m.add_section("beam", A, IY, IZ, J)
        pts = {1: (0.0, 0.0, 0.0), 2: (0.0, 0.0, 3.0), 3: (4.0, 0.0, 3.0), 4: (4.0, 0.0, 0.0)}
        for nid, (x, y, z) in pts.items():
            m.add_node(nid, x, y, z)
        m.add_member(1, 1, 2, "steel", "col")
        m.add_member(2, 2, 3, "steel", "beam")
        m.add_member(3, 3, 4, "steel", "col")
        for nid in (1, 4):
            m.add_restraint(nid, True, True, True, True, True, True)
        m.add_nodal_load(2, fx=1000.0)
        r = solve_space_frame(m)  # نباید SingularSystemError بدهد
        applied = [1000.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        total = [applied[k] + r.reactions[1][k] + r.reactions[4][k] for k in range(6)]
        for k in range(3):
            self.assertAlmostEqual(total[k], 0.0, delta=1e-6)


# ----------------------------------------------------------------------
# ۴. علامت نیروی محوری انتهایی: کشش و فشار
# ----------------------------------------------------------------------

class AxialSignConventionTest(unittest.TestCase):
    """کشش: N>0 (q_j[0] = +N)؛ فشار: N<0. تعادل گرهٔ آزاد با بار اعمالی کنترل می‌شود."""

    def _member(self, direction, P, dir_vec):
        m = _model("axial")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, *direction)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_nodal_load(2, fx=P * dir_vec[0], fy=P * dir_vec[1], fz=P * dir_vec[2])
        return m

    def _check(self, direction, dir_vec, P, expected_N):
        m = self._member(direction, P, dir_vec)
        r = solve_space_frame(m)
        qi, qj = r.member_end_actions[1]
        _rel(self, qj[0], expected_N, rel=1e-9)
        _rel(self, qi[0], -expected_N, rel=1e-9)
        ax = member_axes((0, 0, 0), direction)[0]
        elong = _dot(r.displacements[2][0:3], ax)
        self.assertGreater(elong * expected_N, 0.0)  # کشش ⇒ ازدیاد طول مثبت
        # تعادل گرهٔ آزاد: نیروی سراسری انتهایی j برابر بار اعمالی است
        gj = _global_force(member_axes((0, 0, 0), direction)[:3], qj)
        for k in range(3):
            self.assertAlmostEqual(gj[k], P * dir_vec[k], delta=1e-6 * max(1.0, abs(P)))

    def test_tension_vertical(self):
        self._check((0.0, 0.0, 3.0), (0, 0, 1), +1000.0, +1000.0)

    def test_compression_vertical(self):
        self._check((0.0, 0.0, 3.0), (0, 0, 1), -1000.0, -1000.0)

    def test_tension_horizontal(self):
        self._check((3.0, 0.0, 0.0), (1, 0, 0), +1000.0, +1000.0)

    def test_compression_inclined(self):
        self._check((3.0, 0.0, 4.0), (0.6, 0.0, 0.8), -1000.0, -1000.0)


if __name__ == "__main__":
    unittest.main()
