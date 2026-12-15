"""تست‌های مستقل End Releases در اعضای Frame3D.

قرارداد (ثابت): محورهای محلی و علامت نیروها همان قرارداد frame3d_element و internal_forces_3d است.
نیروی انتهایی آزادشده صفر است؛ مقاوم‌سازی ایستا (static condensation) با فرمول‌های
    k* = k_ff − k_fr·k_rr⁻¹·k_rf،   f* = f_f − k_fr·k_rr⁻¹·f_r
واحدها: سازگار (N، m، Pa). DOFهای آزادشده فقط در انتهای عضو معنا دارند.

محدودیت‌ها (مستند): اتصال نیمه‌گیردار با سختی دورانی (فنر) پشتیبانی نمی‌شود؛ آزادسازی‌ای که
سختی صفر در یک حرکت صلب خود عضو ایجاد کند (مثلاً آزادسازی هم‌زمان u در هر دو انتها یا پیچش هر دو
انتها) پشتیبانی نمی‌شود و ModelError می‌دهد.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_releases.py" -v
"""

import math
import unittest

from structpin.fem.frame3d import SpaceMechanismError, solve_space_frame
from structpin.fem.frame3d_element import (
    condense_releases,
    element_stiffness_local,
    release_index,
)
from structpin.fem.linalg import SingularSystemError
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError

E, NU = 2.0e11, 0.3
G = E / (2.0 * (1.0 + NU))
A, IY, IZ, J = 0.01, 2.0e-5, 5.0e-5, 3.0e-5
L = 6.0
Q = 1000.0


def _mat(alpha=0.0):
    m = SpaceModel("rel")
    m.add_material("s", E, NU, alpha)
    m.add_section("S", A, IY, IZ, J)
    return m


def _planar_restraints(m, pins_at, rollers_at=None, fixed_at=()):
    """قیود هم‌ارز صفحه‌ی XY: خارج از صفحه همه‌جا مقید؛ گره‌های مفصلی ux,uy مقید (rz آزاد)."""
    for nid in m.nodes:
        m.add_restraint(nid, uz=True, rx=True, ry=True)
    for nid in pins_at:
        m.add_restraint(nid, ux=True, uy=True)
    for nid in (rollers_at or ()):
        m.add_restraint(nid, uy=True)
    for nid in fixed_at:
        m.add_restraint(nid, ux=True, uy=True, rz=True)


def _rel(test, actual, expected, rel=1e-9, abs_tol=1e-9):
    test.assertTrue(
        math.isclose(actual, expected, rel_tol=rel, abs_tol=abs_tol),
        msg=f"actual={actual!r} expected={expected!r}",
    )


def _ss_two_element(loads=None, release=True):
    """تیر ساده‌ی دو عضوی: مفصل در انتهای بیرونی، پیوستگی در وسط."""
    m = _mat()
    m.add_node(1, 0.0, 0.0, 0.0)
    m.add_node(2, L / 2, 0.0, 0.0)
    m.add_node(3, L, 0.0, 0.0)
    m.add_member(1, 1, 2, "s", "S")
    m.add_member(2, 2, 3, "s", "S")
    if release:
        m.add_member_release(1, "i", ("tz",))
        m.add_member_release(2, "j", ("tz",))
    _planar_restraints(m, pins_at=(1,), rollers_at=(3,))
    for mid, ops in (loads or {}).items():
        for kind, args in ops:
            if kind == "udl":
                m.add_member_udl(mid, **args)
            elif kind == "point":
                m.add_member_point(mid, **args)
            elif kind == "thermal":
                m.add_member_thermal(mid, **args)
            elif kind == "nodal":
                m.add_nodal_load(mid, **args)
    return m


# ----------------------------------------------------------------------
# ۱. مقاوم‌سازی ایستا در سطح عنصر
# ----------------------------------------------------------------------

class ElementCondensationTest(unittest.TestCase):

    def _k(self):
        return element_stiffness_local(E, G, A, IY, IZ, J, L)

    def test_pin_pin_member_is_a_two_force_member(self):
        """عضو با دو انتهای مفصلی فقط محوری است: k_vv = 0، k_uu = EA/L."""
        k2, _ = condense_releases(self._k(), [0.0] * 12,
                                  [release_index("i", "tz"), release_index("j", "tz")], 1)
        _rel(self, k2[0][0], E * A / L)
        _rel(self, k2[0][6], -E * A / L)
        self.assertAlmostEqual(k2[1][1], 0.0, delta=1e-6)
        self.assertAlmostEqual(k2[1][7], 0.0, delta=1e-6)

    def test_released_rows_and_columns_are_exactly_zero(self):
        released = [release_index("i", "tz"), release_index("j", "ty")]
        k2, f2 = condense_releases(self._k(), [1.0] * 12, released, 1)
        for r in released:
            self.assertEqual(max(abs(v) for v in k2[r]), 0.0)
            self.assertEqual(f2[r], 0.0)
            for row in k2:
                self.assertEqual(row[r], 0.0)

    def test_condensed_matrix_is_symmetric(self):
        released = [release_index("i", "tz"), release_index("j", "tz"), release_index("i", "ty")]
        k2, _ = condense_releases(self._k(), [0.0] * 12, released, 1)
        for a in range(12):
            for b in range(12):
                self.assertAlmostEqual(k2[a][b], k2[b][a], delta=1e-6)

    def test_pin_pin_transverse_load_is_carried_by_end_shears_qL_over_2(self):
        """بار یکنواخت روی عضو مفصلی دو سر: برش انتهایی qL/2 بدون لنگر (تعادل ایستایی)."""
        f = [0.0] * 12
        f[1] = f[7] = -Q * L / 2.0
        fl_udl = [0.0] * 12
        # بار معادل یکنواخت عرضی (y): v=qL/2، tz=±qL²/12
        fl_udl[1] = fl_udl[7] = -Q * L / 2.0
        fl_udl[5] = -Q * L * L / 12.0
        fl_udl[11] = Q * L * L / 12.0
        released = [release_index("i", "tz"), release_index("j", "tz")]
        _, f2 = condense_releases(self._k(), fl_udl, released, 1)
        _rel(self, f2[1], -Q * L / 2.0)
        _rel(self, f2[7], -Q * L / 2.0)


# ----------------------------------------------------------------------
# ۲. تیر ساده با مفصل‌های انتهایی
# ----------------------------------------------------------------------

class SimplySupportedReleaseTest(unittest.TestCase):

    def test_midspan_deflection_under_udl_is_5qL4_over_384EI(self):
        m = _ss_two_element({1: [("udl", {"qy": -Q})], 2: [("udl", {"qy": -Q})]})
        r = solve_space_frame(m)
        _rel(self, r.displacements[2][1], -5 * Q * L ** 4 / (384 * E * IZ), rel=1e-9)

    def test_reactions_are_half_the_udl_and_pin_moments_are_zero(self):
        m = _ss_two_element({1: [("udl", {"qy": -Q})], 2: [("udl", {"qy": -Q})]})
        r = solve_space_frame(m)
        _rel(self, r.reactions[1][1], Q * L / 2)
        _rel(self, r.reactions[3][1], Q * L / 2)
        self.assertAlmostEqual(r.member_end_actions[1][0][5], 0.0, delta=1e-6)  # لنگر مفصل i
        self.assertAlmostEqual(r.member_end_actions[2][1][5], 0.0, delta=1e-6)  # لنگر مفصل j

    def test_midspan_point_load_deflection_is_PL3_over_48EI(self):
        P = 1000.0
        m = _ss_two_element({2: [("nodal", {"fy": -P})]})
        r = solve_space_frame(m)
        _rel(self, r.displacements[2][1], -P * L ** 3 / (48 * E * IZ), rel=1e-9)

    def test_point_load_inside_element_gives_statically_determinate_reactions(self):
        P, a = 1000.0, 2.0
        b = L - a
        m = _ss_two_element({1: [("point", {"a": a, "py": -P})]})
        r = solve_space_frame(m)
        _rel(self, r.reactions[1][1], P * b / L)
        _rel(self, r.reactions[3][1], P * a / L)

    def test_gradient_curvature_on_free_simply_supported_beam(self):
        """تیر ساده با انحنای حرارتی آزاد κ = α·gy: میان‌دهانه αgyL²/8، بدون واکنش و لنگر."""
        alpha, gy = 1.2e-5, 100.0
        m = _mat(alpha)
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, L / 2, 0.0, 0.0)
        m.add_node(3, L, 0.0, 0.0)
        m.add_member(1, 1, 2, "s", "S")
        m.add_member(2, 2, 3, "s", "S")
        m.add_member_release(1, "i", ("tz",))
        m.add_member_release(2, "j", ("tz",))
        m.add_member_thermal(1, gy=gy)
        m.add_member_thermal(2, gy=gy)
        _planar_restraints(m, pins_at=(1,), rollers_at=(3,))
        r = solve_space_frame(m)
        _rel(self, abs(r.displacements[2][1]), alpha * gy * L ** 2 / 8, rel=1e-9)
        for nid in (1, 3):
            self.assertAlmostEqual(r.reactions[nid][1], 0.0, delta=1e-6)


# ----------------------------------------------------------------------
# ۳. آزادسازی‌های متفاوت در دو انتهای یک عضو: طره‌ی مقید-مفصلی
# ----------------------------------------------------------------------

class PropedCantileverTest(unittest.TestCase):
    """عضو با مفصل در i (tz آزاد) و گیردار در j، تحت UDL.

    مرجع: R_i = 3qL/8، R_j = 5qL/8، M_j = qL²/8.
    """

    def _model(self):
        m = _mat()
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, L, 0.0, 0.0)
        m.add_member(1, 1, 2, "s", "S")
        m.add_member_udl(1, qy=-Q)
        m.add_member_release(1, "i", ("tz",))
        _planar_restraints(m, pins_at=(1,), fixed_at=(2,))
        return m

    def test_reactions_match_classical_propped_cantilever(self):
        r = solve_space_frame(self._model())
        _rel(self, r.reactions[1][1], 3 * Q * L / 8)
        _rel(self, r.reactions[2][1], 5 * Q * L / 8)
        _rel(self, abs(r.reactions[2][5]), Q * L * L / 8)

    def test_pin_end_moment_is_zero_and_fixed_end_moment_is_qL2_over_8(self):
        m = self._model()
        r = solve_space_frame(m)
        self.assertAlmostEqual(r.member_end_actions[1][0][5], 0.0, delta=1e-6)
        _rel(self, abs(r.member_end_actions[1][1][5]), Q * L * L / 8)

    def test_fixed_end_rotation_is_zero(self):
        r = solve_space_frame(self._model())
        self.assertAlmostEqual(r.displacements[2][5], 0.0, places=12)


# ----------------------------------------------------------------------
# ۴. تعادل نیرو و لنگر
# ----------------------------------------------------------------------

class ReleaseEquilibriumTest(unittest.TestCase):

    def test_simply_supported_global_force_and_moment_balance(self):
        P = 800.0
        m = _ss_two_element({1: [("udl", {"qy": -Q})], 2: [("udl", {"qy": -Q})],
                             }, release=True)
        m.add_nodal_load(2, fy=-P)
        r = solve_space_frame(m)
        # برآیند بار قائم: UDL (−QL، در x = L/2) و بار متمرکز (−P، در x = L/2)
        total_y = Q * L + P
        self.assertAlmostEqual(r.reactions[1][1] + r.reactions[3][1], total_y, delta=1e-6)
        # لنگر حول گرهٔ ۱ (در صفحه): R₃·L − P·(L/2) − QL·(L/2) = 0
        moment_about_node1 = r.reactions[3][1] * L - P * (L / 2) - Q * L * (L / 2)
        self.assertAlmostEqual(moment_about_node1, 0.0, delta=1e-4)

    def test_joint_equilibrium_at_continuous_midspan_node(self):
        m = _ss_two_element({1: [("udl", {"qy": -Q})], 2: [("udl", {"qy": -Q})]})
        r = solve_space_frame(m)
        q1j = r.member_end_actions[1][1]
        q2i = r.member_end_actions[2][0]
        for k in range(6):
            self.assertAlmostEqual(q1j[k] + q2i[k], 0.0, delta=1e-6, msg=f"component {k}")


# ----------------------------------------------------------------------
# ۵. مکانیزم ناشی از آزادسازی و اعتبارسنجی
# ----------------------------------------------------------------------

class ReleaseMechanismAndValidationTest(unittest.TestCase):

    def test_pin_pin_member_free_at_one_node_is_reported_as_mechanism(self):
        """عضو دو-نیرویی که یک انتهایش فقط در x مقید است: دوران صلب حول مفصل بدون سختی."""
        m = _mat()
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, L, 0.0, 0.0)
        m.add_member(1, 1, 2, "s", "S")
        m.add_member_release(1, "i", ("tz",))
        m.add_member_release(1, "j", ("tz",))
        m.add_restraint(1, ux=True, uy=True, uz=True, rx=True, ry=True)
        m.add_restraint(2, ux=True, uz=True, rx=True, ry=True)  # uy گره ۲ آزاد است
        m.add_nodal_load(2, fy=-100.0)
        with self.assertRaises(SpaceMechanismError) as ctx:
            solve_space_frame(m)
        self.assertIn("unstable", str(ctx.exception))
        self.assertIsInstance(ctx.exception, SingularSystemError)

    def test_release_creating_zero_stiffness_element_mode_is_rejected_clearly(self):
        """آزادسازی هم‌زمان ux هر دو انتها: عضو هیچ سختی محوری ندارد؛ پیام روشن با برچسب آزادسازی."""
        m = _mat()
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, L, 0.0, 0.0)
        m.add_member(1, 1, 2, "s", "S")
        m.add_member_release(1, "i", ("u",))
        m.add_member_release(1, "j", ("u",))
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_restraint(2, True, True, True, True, True, True)
        with self.assertRaises(ModelError) as ctx:
            solve_space_frame(m)
        self.assertIn("آزادسازی", str(ctx.exception))

    def test_release_validation_rejects_bad_end_dof_or_member(self):
        base = _ss_two_element()
        base.member_releases.append(type(base.member_releases[0])(1, "x", ("tz",)))
        with self.assertRaises(ModelError):
            solve_space_frame(base)

        m = _ss_two_element()
        m.add_member_release(1, "i", ("bogus",))
        with self.assertRaises(ModelError):
            solve_space_frame(m)

        m = _ss_two_element()
        m.add_member_release(99, "i", ("tz",))
        with self.assertRaises(ModelError):
            solve_space_frame(m)

    def test_unknown_dof_name_in_index_mapping_is_rejected(self):
        with self.assertRaises(ModelError):
            release_index("i", "rz")  # نام مجاز: tz


if __name__ == "__main__":
    unittest.main()
