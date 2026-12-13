"""تست‌های مستقل بار متمرکز داخل عضو در Frame3D (مرجع: روابط تحلیلی و تعادل).

قرارداد علامت‌ها: مطابق frame3d_element.py و internal_forces_3d.py.
بار متمرکز (px, py, pz) محلی در فاصلهٔ a از گره i، با 0 < a < L.
قرارداد نیروهای داخلی در x = a: مقدار حد چپ (فقط بارهای a < x لحاظ می‌شوند).

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_point_loads.py" -v
"""

import math
import unittest

from structpin.fem.frame3d import solve_space_frame
from structpin.fem.frame3d_element import consistent_point_load_local, member_axes
from structpin.fem.internal_forces_3d import member_internal_forces_3d
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError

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
# ۱. بار معادل گرهی: ایستایی (مستقل از حل‌گر)
# ----------------------------------------------------------------------

class ConsistentPointVectorTest(unittest.TestCase):

    def test_transverse_y_resultant_and_moment(self):
        L, a, P = 5.0, 1.7, 3.0
        f = consistent_point_load_local(0.0, P, 0.0, a, L)
        _rel(self, f[1] + f[7], P)                        # برآیند
        _rel(self, f[5] + f[11] + L * f[7], P * a)        # لنگر حول گرهٔ ۱

    def test_transverse_z_resultant_and_moment_follow_ty_convention(self):
        L, a, P = 5.0, 1.7, 3.0
        f = consistent_point_load_local(0.0, 0.0, P, a, L)
        _rel(self, f[2] + f[8], P)
        _rel(self, f[4] + f[10] - L * f[8], -P * a)       # M_y = −r×F؛ ty = −dw/dx

    def test_axial_splits_by_lever_arms(self):
        L, a, P = 5.0, 1.7, 3.0
        f = consistent_point_load_local(P, 0.0, 0.0, a, L)
        _rel(self, f[0], P * (L - a) / L)
        _rel(self, f[6], P * a / L)


# ----------------------------------------------------------------------
# ۲. تیر دوسر ساده: بار وسط و بار خارج از مرکز
# ----------------------------------------------------------------------

class SimplySupportedPointLoadTest(unittest.TestCase):
    """تیر روی X، تکیهٔ ساده، بار قائم P در جهت −Y، خمش در صفحهٔ xy با Iz.

    مراجع (b = L − a):
        R₁ = Pb/L،  R₂ = Pa/L،  M_زیر بار = Pab/L،  دوران‌ها θ₁ = Pb(L²−b²)/(6LEI)،
        θ₂ = Pa(L²−a²)/(6LEI)،  وسط: θ = PL²/(16EI)، M = PL/4.
    """

    L = 6.0
    P = 1000.0

    def _beam(self, a, mesh=1):
        m = _model("ss")
        for k in range(mesh + 1):
            m.add_node(k + 1, self.L * k / mesh, 0.0, 0.0)
        for k in range(mesh):
            m.add_member(k + 1, k + 1, k + 2, "steel", "S")
        # بار در فاصلهٔ a از گرهٔ ۱؛ با mesh>1 بار داخل عضوی است که انتهایش گره نیست
        for k in range(mesh):
            x0, x1 = self.L * k / mesh, self.L * (k + 1) / mesh
            if x0 < a < x1:
                m.add_member_point(k + 1, a - x0, py=-self.P)
        m.add_restraint(1, ux=True, uy=True, uz=True, rx=True)
        m.add_restraint(mesh + 1, uy=True, uz=True)
        return m

    def test_midspan_load_reactions_rotations_and_moment(self):
        r = solve_space_frame(self._beam(self.L / 2))
        _rel(self, r.reactions[1][1], self.P / 2)
        _rel(self, r.reactions[2][1], self.P / 2)
        theta = self.P * self.L ** 2 / (16 * E * IZ)
        _rel(self, abs(r.displacements[1][5]), theta)
        _rel(self, abs(r.displacements[2][5]), theta)
        f = member_internal_forces_3d(self._beam(self.L / 2), r, n_points=4)[1]
        _rel(self, max(abs(v) for v in f["Mz"]), self.P * self.L / 4)

    def test_off_centre_load_reactions_and_end_rotations(self):
        a = self.L / 3
        b = self.L - a
        r = solve_space_frame(self._beam(a))
        _rel(self, r.reactions[1][1], self.P * b / self.L)
        _rel(self, r.reactions[2][1], self.P * a / self.L)
        th1 = self.P * b * (self.L ** 2 - b ** 2) / (6 * self.L * E * IZ)
        th2 = self.P * a * (self.L ** 2 - a ** 2) / (6 * self.L * E * IZ)
        _rel(self, abs(r.displacements[1][5]), th1)
        _rel(self, abs(r.displacements[2][5]), th2)
        self.assertLess(r.displacements[1][5] * r.displacements[2][5], 0.0)  # دوران‌ها هم‌علامت نیستند

    def test_off_centre_shear_jump_and_moment_under_load(self):
        a = self.L / 3
        b = self.L - a
        r = solve_space_frame(self._beam(a))
        f = member_internal_forces_3d(self._beam(a), r, n_points=12)[1]
        R1 = self.P * b / self.L
        for x, V, M in zip(f["x"], f["Vy"], f["Mz"]):
            if x < a - 1e-12:
                _rel(self, V, R1, abs_tol=1e-6)
                _rel(self, M, R1 * x, abs_tol=1e-6)
            elif x > a + 1e-12:
                _rel(self, V, R1 - self.P, abs_tol=1e-6)
        # لنگر زیر بار (پیوسته): Pab/L
        M_under = max(f["Mz"])
        _rel(self, M_under, self.P * a * b / self.L, abs_tol=1e-6)

    def test_internal_loads_in_mesh_with_load_inside_an_element(self):
        """بار داخل عضو ۲ از یک مش سه‌عضوی؛ دوران پای تکیه باید تحلیلی بماند."""
        a = self.L / 2
        r = solve_space_frame(self._beam(a, mesh=3))
        theta = self.P * self.L ** 2 / (16 * E * IZ)
        _rel(self, abs(r.displacements[1][5]), theta, rel=1e-9)


# ----------------------------------------------------------------------
# ۳. طره با بار متمرکز در نقاط مختلف، در دو صفحهٔ خمش و محوری
# ----------------------------------------------------------------------

class CantileverPointLoadTest(unittest.TestCase):
    """طره روی X، گیردار در ۱، بار P در فاصلهٔ a از ریشه.

    مراجع:
        نوک (عرضی، صفحهٔ xy، Iz):  δ = P a²(3L − a)/(6 E Iz)،  θ = P a²/(2 E Iz)
        نوک (عرضی، صفحهٔ xz، Iy):  δ = P a²(3L − a)/(6 E Iy)
        نوک (محوری):              u = P a/(E A)،  N = P برای x<a و 0 برای x>a (کشش)
    """

    L = 3.0
    P = 1000.0

    def _cant(self, a, **kw):
        m = _model("cant")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, self.L, 0.0, 0.0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_member_point(1, a, **kw)
        return m

    def test_tip_deflection_and_rotation_in_xy_plane_at_several_positions(self):
        for frac in (0.25, 0.5, 0.75):
            a = frac * self.L
            with self.subTest(frac=frac):
                r = solve_space_frame(self._cant(a, py=-self.P))
                delta = self.P * a ** 2 * (3 * self.L - a) / (6 * E * IZ)
                theta = self.P * a ** 2 / (2 * E * IZ)
                _rel(self, abs(r.displacements[2][1]), delta)
                _rel(self, abs(r.displacements[2][5]), theta)

    def test_tip_deflection_in_xz_plane_uses_Iy(self):
        for frac in (0.25, 0.5, 0.75):
            a = frac * self.L
            with self.subTest(frac=frac):
                r = solve_space_frame(self._cant(a, pz=-self.P))
                delta = self.P * a ** 2 * (3 * self.L - a) / (6 * E * IY)
                _rel(self, abs(r.displacements[2][2]), delta)

    def test_axial_point_load_gives_PA_over_EA_and_tension_then_zero(self):
        a = 0.4 * self.L
        m = self._cant(a, px=self.P)
        r = solve_space_frame(m)
        _rel(self, r.displacements[2][0], self.P * a / (E * A))
        _rel(self, r.reactions[1][0], -self.P)
        f = member_internal_forces_3d(m, r, n_points=10)[1]
        for x, N in zip(f["x"], f["N"]):
            if x < a - 1e-12:
                _rel(self, N, self.P, abs_tol=1e-6)
            elif x > a + 1e-12:
                self.assertAlmostEqual(N, 0.0, places=6)

    def test_tip_load_limit_equals_PL3_over_3EI(self):
        """بار نزدیک به نوک (a → L) باید به جواب بار نوک PL³/(3EI) میل کند."""
        a = self.L * (1 - 1e-6)
        r = solve_space_frame(self._cant(a, py=-self.P))
        _rel(self, abs(r.displacements[2][1]), self.P * self.L ** 3 / (3 * E * IZ), rel=1e-4)


# ----------------------------------------------------------------------
# ۴. تعادل فضایی با چند بار متمرکز داخل عضو
# ----------------------------------------------------------------------

class SpatialPointEquilibriumTest(unittest.TestCase):
    """L فضایی: عضو a روی X، عضو b روی Z. بار P1 داخل a در x=a1 و بار P2 داخل b در فاصلهٔ s از B."""

    a0, b0 = 3.0, 2.0
    a1, s = 1.0, 0.5
    P1, P2 = 700.0, -400.0

    def _frame(self):
        m = _model("L-pt")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, self.a0, 0.0, 0.0)
        m.add_node(3, self.a0, 0.0, self.b0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_member(2, 2, 3, "steel", "S")
        m.add_member_point(1, self.a1, py=self.P1)
        m.add_member_point(2, self.s, py=self.P2)
        m.add_restraint(1, True, True, True, True, True, True)
        return m

    def test_three_direction_force_and_moment_equilibrium(self):
        r = solve_space_frame(self._frame())
        # جهت سراسری بار P2 از محور محلی y عضو b (عضو b قائم است؛ y = −Y سراسری)
        _, yb, _, _ = member_axes((self.a0, 0.0, 0.0), (self.a0, 0.0, self.b0))
        F1 = (0.0, self.P1, 0.0)                       # بار ۱ روی عضو a (محلی y = Y)
        F2 = tuple(self.P2 * c for c in yb)            # بار ۲ روی عضو b
        r1 = (self.a1, 0.0, 0.0)
        r2 = (self.a0, 0.0, self.s)
        cross = lambda u, v: (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        m1, m2 = cross(r1, F1), cross(r2, F2)
        F = tuple(F1[k] + F2[k] for k in range(3))
        M = tuple(m1[k] + m2[k] for k in range(3))
        applied = [F[0], F[1], F[2], M[0], M[1], M[2]]
        for k in range(6):
            self.assertAlmostEqual(r.reactions[1][k] + applied[k], 0.0, delta=1e-6, msg=f"component {k}")


# ----------------------------------------------------------------------
# ۵. اعتبارسنجی موقعیت و مقادیر
# ----------------------------------------------------------------------

class PointLoadValidationTest(unittest.TestCase):

    def _base(self):
        m = _model("v")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 3.0, 0.0, 0.0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        return m

    def test_position_at_or_outside_member_ends_is_rejected(self):
        for a in (0.0, 3.0, -0.5, 3.5):
            with self.subTest(a=a):
                m = self._base()
                m.add_member_point(1, a, py=-1.0)
                with self.assertRaises(ModelError):
                    solve_space_frame(m)

    def test_nonfinite_position_or_component_is_rejected(self):
        for a, comp in ((float("nan"), {"py": 1.0}), (1.0, {"py": float("inf")}), (float("inf"), {"py": 1.0})):
            with self.subTest(a=a, comp=comp):
                m = self._base()
                m.add_member_point(1, a, **comp)
                with self.assertRaises(ModelError):
                    solve_space_frame(m)

    def test_point_load_on_missing_member_is_rejected(self):
        m = self._base()
        m.add_member_point(42, 1.0, py=-1.0)
        with self.assertRaises(ModelError):
            solve_space_frame(m)


if __name__ == "__main__":
    unittest.main()
