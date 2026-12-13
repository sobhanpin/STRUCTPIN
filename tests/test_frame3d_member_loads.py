"""تست‌های بار گسترده‌ی داخل عضو در Frame3D (مرجع: روابط تحلیلی، تعادل و موتور دوبعدی مستقل).

قرارداد علامت‌ها: مطابق frame3d_element.py و internal_forces_3d.py (هم‌راستا با دوبعدی).
بار گسترده روی تمام طول عضو و در مؤلفه‌های محلی (qx، qy، qz) است.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_member_loads.py" -v
"""

import math
import unittest

from structpin.fem.frame2d import solve_frame
from structpin.fem.frame3d import solve_space_frame
from structpin.fem.frame3d_element import consistent_udl_loads_local
from structpin.fem.internal_forces import member_internal_forces
from structpin.fem.internal_forces_3d import member_internal_forces_3d
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError, StructuralModel

E, NU = 2.0e11, 0.3
G = E / (2.0 * (1.0 + NU))
A, IY, IZ, J = 0.01, 2.0e-5, 5.0e-5, 3.0e-5


def _model(name="m"):
    m = SpaceModel(name)
    m.add_material("steel", E, NU)
    m.add_section("S", A, IY, IZ, J)
    return m


def _rel(test, actual, expected, rel=1e-9, abs_tol=1e-12):
    test.assertTrue(
        math.isclose(actual, expected, rel_tol=rel, abs_tol=abs_tol),
        msg=f"actual={actual!r} expected={expected!r}",
    )


# ----------------------------------------------------------------------
# ۱. بار معادل گرهی: مقدارها و تعادل ایستایی (مستقل از حل‌گر)
# ----------------------------------------------------------------------

class ConsistentLoadVectorTest(unittest.TestCase):

    def test_axial_load_splits_equally(self):
        L, qx = 2.0, 3.0
        f = consistent_udl_loads_local(qx, 0.0, 0.0, L)
        _rel(self, f[0], qx * L / 2)
        _rel(self, f[6], qx * L / 2)

    def test_y_load_resultant_and_moment_about_start_node(self):
        """برآیند نیروهای معادل = qL، و لنگر حول گرهٔ ۱ = ∫ x·q dx = qL²/2 (تعادل ایستایی)."""
        L, q = 2.0, 3.0
        f = consistent_udl_loads_local(0.0, q, 0.0, L)
        _rel(self, f[1] + f[7], q * L)
        _rel(self, f[5] + f[11] + L * f[7], q * L * L / 2.0)

    def test_z_load_moment_sign_follows_ty_convention(self):
        """برای بار در z، لنگر حول y از r×F: M_y = −∫ x·q dx = −qL²/2 (ty = −dw/dx)."""
        L, q = 2.0, 3.0
        f = consistent_udl_loads_local(0.0, 0.0, q, L)
        _rel(self, f[2] + f[8], q * L)
        _rel(self, f[4] + f[10] - L * f[8], -q * L * L / 2.0)


# ----------------------------------------------------------------------
# ۲. طره با بار گسترده در دو صفحهٔ خمش (جواب بسته)
# ----------------------------------------------------------------------

class CantileverUDLTest(unittest.TestCase):
    """طره با تکیهٔ گیردار در ۱ و بار گسترده‌ی q در امتداد محلی عرضی.

    جواب بسته (Euler-Bernoulli):
        δ_نوک = q L⁴ / (8 E I)،  R = qL،  M_پای = qL²/2،  V(x) = q(L−x)،  M(x) = −q(L−x)²/2
    """

    L = 3.0
    q = 1000.0

    def _beam_x(self, qy=0.0, qz=0.0):
        m = _model("cant-x")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, self.L, 0.0, 0.0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_member_udl(1, qy=qy, qz=qz)
        return m

    def test_tip_deflection_in_xy_plane_uses_Iz(self):
        r = solve_space_frame(self._beam_x(qy=-self.q))
        _rel(self, r.displacements[2][1], -self.q * self.L ** 4 / (8 * E * IZ))

    def test_tip_deflection_in_xz_plane_uses_Iy(self):
        r = solve_space_frame(self._beam_x(qz=-self.q))
        _rel(self, r.displacements[2][2], -self.q * self.L ** 4 / (8 * E * IY))

    def test_root_reaction_and_moment(self):
        r = solve_space_frame(self._beam_x(qy=-self.q))
        _rel(self, r.reactions[1][1], self.q * self.L)
        _rel(self, abs(r.reactions[1][5]), self.q * self.L ** 2 / 2)

    def test_internal_shear_and_moment_diagrams(self):
        r = solve_space_frame(self._beam_x(qy=-self.q))
        f = member_internal_forces_3d(self._beam_x(qy=-self.q), r, n_points=10)[1]
        for x, V, M, N, T in zip(f["x"], f["Vy"], f["Mz"], f["N"], f["T"]):
            _rel(self, V, self.q * (self.L - x), abs_tol=1e-6)
            _rel(self, M, -self.q * (self.L - x) ** 2 / 2, abs_tol=1e-6)
            self.assertAlmostEqual(N, 0.0, places=6)
            self.assertAlmostEqual(T, 0.0, places=6)
        self.assertAlmostEqual(f["Vy"][-1], 0.0, places=6)  # نوک آزاد
        self.assertAlmostEqual(f["Mz"][-1], 0.0, places=6)

    def test_internal_moment_in_xz_plane_follows_equilibrium(self):
        """My(x) = −q(L−x)²/2 در صفحهٔ xz (با علامت محلی y): |My| = q(L−x)²/2 و My(L)=0."""
        r = solve_space_frame(self._beam_x(qz=-self.q))
        f = member_internal_forces_3d(self._beam_x(qz=-self.q), r, n_points=10)[1]
        for x, Vz, My in zip(f["x"], f["Vz"], f["My"]):
            _rel(self, abs(Vz), self.q * (self.L - x), abs_tol=1e-6)
            _rel(self, abs(My), self.q * (self.L - x) ** 2 / 2, abs_tol=1e-6)
        self.assertAlmostEqual(f["My"][-1], 0.0, places=6)


# ----------------------------------------------------------------------
# ۳. تیر دوسر ساده با بار گسترده (جواب بسته)
# ----------------------------------------------------------------------

class SimplySupportedUDLTest(unittest.TestCase):
    """تیر روی X با تکیهٔ ساده، بار گسترده‌ی q در جهت −Y، خمش در صفحهٔ xy با Iz.

    جواب بسته:
        δ_وسط = 5 q L⁴ / (384 E Iz)،  R = qL/2،  M_وسط = qL²/8.
    """

    L = 6.0
    q = 1000.0

    def _beam(self, n):
        m = _model(f"ss-{n}")
        for k in range(n + 1):
            m.add_node(k + 1, self.L * k / n, 0.0, 0.0)
        for k in range(n):
            m.add_member(k + 1, k + 1, k + 2, "steel", "S")
            m.add_member_udl(k + 1, qy=-self.q)
        m.add_restraint(1, ux=True, uy=True, uz=True, rx=True)
        m.add_restraint(n + 1, uy=True, uz=True)
        return m

    def test_midspan_deflection_matches_closed_form_for_several_meshes(self):
        exact = 5 * self.q * self.L ** 4 / (384 * E * IZ)
        for n in (2, 4, 8, 16):
            with self.subTest(elements=n):
                r = solve_space_frame(self._beam(n))
                _rel(self, r.displacements[n // 2 + 1][1], -exact, rel=1e-9)

    def test_reactions_are_half_the_total_load(self):
        r = solve_space_frame(self._beam(8))
        _rel(self, r.reactions[1][1], self.q * self.L / 2)
        _rel(self, r.reactions[9][1], self.q * self.L / 2)

    def test_midspan_moment_is_qL2_over_8(self):
        n = 8
        m = self._beam(n)
        r = solve_space_frame(m)
        f = member_internal_forces_3d(m, r, n_points=1)
        mid_element = f[n // 2]  # عضو ۴ انتهایش در وسط است
        _rel(self, abs(mid_element["Mz"][-1]), self.q * self.L ** 2 / 8)
        self.assertAlmostEqual(f[1]["Mz"][0], 0.0, places=6)  # پای تکیه‌گاه ساده

    def test_joint_equilibrium_at_interior_node_without_nodal_load(self):
        """در گرهٔ داخلی بدون بار گرهی، مجموع نیروهای انتهایی اعضا باید صفر باشد."""
        m = self._beam(4)
        r = solve_space_frame(m)
        qj_left = r.member_end_actions[1][1]
        qi_right = r.member_end_actions[2][0]
        for k in range(6):
            self.assertAlmostEqual(qj_left[k] + qi_right[k], 0.0, delta=1e-6, msg=f"component {k}")


# ----------------------------------------------------------------------
# ۴. مقایسه با موتور دوبعدی مستقل (قاب مسطح)
# ----------------------------------------------------------------------

class PlanarAgreementWithTwoDEngineTest(unittest.TestCase):
    """قاب مسطح در XY با بار گسترده: جابه‌جایی، واکنش و نیروهای داخلی باید با frame2d یکسان باشند."""

    def test_planar_udl_frame_matches_frame2d_including_internal_forces(self):
        n = 8
        L = 6.0
        q = -1000.0
        two = StructuralModel("ss2d")
        two.add_material("s", E)
        two.add_section("S", A, IZ)
        three = _model("ss3d")
        for k in range(n + 1):
            two.add_node(k + 1, L * k / n, 0.0)
            three.add_node(k + 1, L * k / n, 0.0, 0.0)
        for k in range(n):
            two.add_member(k + 1, k + 1, k + 2, "s", "S")
            two.add_member_udl(k + 1, q)
            three.add_member(k + 1, k + 1, k + 2, "steel", "S")
            three.add_member_udl(k + 1, qy=q)
        two.add_restraint(1, ux=True, uy=True)
        two.add_restraint(n + 1, uy=True)
        # قیود هم‌ارز دوبعدی: گره ۱ ux, uy ؛ گره n+1 uy ؛ rz آزاد. درجات خارج از صفحه در همه‌ی گره‌ها
        # مقید است تا مسئله دقیقاً به حالت دوبعدی تقلیل یابد (بدون تغییر در معادلهٔ حل).
        for k in range(n + 1):
            nid = k + 1
            three.add_restraint(
                nid,
                ux=(nid == 1), uy=(nid in (1, n + 1)),
                uz=True, rx=True, ry=True, rz=False,
            )

        r2 = solve_frame(two)
        r3 = solve_space_frame(three)
        f2 = member_internal_forces(two, r2, n_points=4)
        f3 = member_internal_forces_3d(three, r3, n_points=4)

        scale = max(abs(v) for d in r2.displacements.values() for v in d) or 1.0
        for nid in r2.displacements:
            self.assertAlmostEqual(r3.displacements[nid][0], r2.displacements[nid][0], delta=1e-9 * scale)
            self.assertAlmostEqual(r3.displacements[nid][1], r2.displacements[nid][1], delta=1e-9 * scale)
            self.assertAlmostEqual(r3.displacements[nid][5], r2.displacements[nid][2], delta=1e-9 * scale)
        for mid in f2:
            for a, b in zip(f2[mid]["N"], f3[mid]["N"]):
                self.assertAlmostEqual(a, b, delta=1e-6)
            for a, b in zip(f2[mid]["V"], f3[mid]["Vy"]):
                self.assertAlmostEqual(a, b, delta=1e-6)
            for a, b in zip(f2[mid]["M"], f3[mid]["Mz"]):
                self.assertAlmostEqual(a, b, delta=1e-6)


# ----------------------------------------------------------------------
# ۵. تعادل فضایی با بار گسترده و بار گرهی
# ----------------------------------------------------------------------

class SpatialUDLEquilibriumTest(unittest.TestCase):
    """L فضایی: عضو a روی X با بار گسترده qy، و بار متمرکز P در جهت Y در نوک C.

    برآیند بار گسترده روی عضو a: (0, qy·a, 0) در x=a/2؛ لنگر حول مبدأ: (0, 0, qy·a²/2).
    """

    a, b, qy, P = 3.0, 2.0, -800.0, 500.0

    def _frame(self):
        m = _model("L-udl")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, self.a, 0.0, 0.0)
        m.add_node(3, self.a, 0.0, self.b)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_member(2, 2, 3, "steel", "S")
        m.add_member_udl(1, qy=self.qy)
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_nodal_load(3, fy=self.P)
        return m

    def test_three_direction_force_and_moment_equilibrium_with_udl(self):
        r = solve_space_frame(self._frame())
        a, b, qy, P = self.a, self.b, self.qy, self.P
        total_force = (0.0, qy * a + P, 0.0)
        # لنگر حول مبدأ: بار گسترده (0,0,qy·a²/2)، بار نوک r_C × F = (−bP, 0, aP)
        moment_load = (-b * P, 0.0, qy * a * a / 2.0 + a * P)
        applied = [total_force[0], total_force[1], total_force[2], moment_load[0], moment_load[1], moment_load[2]]
        for k in range(6):
            self.assertAlmostEqual(r.reactions[1][k] + applied[k], 0.0, delta=1e-6, msg=f"component {k}")


# ----------------------------------------------------------------------
# ۶. اعتبارسنجی بار عضو
# ----------------------------------------------------------------------

class MemberLoadValidationTest(unittest.TestCase):

    def test_load_on_missing_member_is_rejected(self):
        m = _model("bad")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 3.0, 0.0, 0.0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_member_udl(99, qy=-1.0)
        m.add_restraint(1, True, True, True, True, True, True)
        self.assertTrue(any("missing member" in e for e in m.validate()))
        with self.assertRaises(ModelError):
            solve_space_frame(m)

    def test_nonfinite_member_load_is_rejected(self):
        for value in (float("nan"), float("inf")):
            with self.subTest(value=value):
                m = _model("nf")
                m.add_node(1, 0.0, 0.0, 0.0)
                m.add_node(2, 3.0, 0.0, 0.0)
                m.add_member(1, 1, 2, "steel", "S")
                m.add_member_udl(1, qy=value)
                m.add_restraint(1, True, True, True, True, True, True)
                with self.assertRaises(ModelError):
                    solve_space_frame(m)


if __name__ == "__main__":
    unittest.main()
