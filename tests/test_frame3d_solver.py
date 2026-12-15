"""تست‌های حل‌گر قاب فضایی سه‌بعدی: جواب‌های تحلیلی، همارزی با موتور دوبعدی، تعادل،
تشخیص ناپایداری و اعتبارسنجی مدل.

این تست‌ها به نمایشگر یا tkinter نیاز ندارند.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_solver.py" -v
"""

import math
import unittest
from unittest import mock

from structpin.fem.frame2d import solve_frame
from structpin.fem.frame3d import solve_space_frame
from structpin.fem.frame3d_element import member_axes, transformation_12
from structpin.fem.linalg import SingularSystemError
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError, StructuralModel

E = 2.0e11
NU = 0.3
G = E / (2.0 * (1.0 + NU))
A = 0.01
IY = 2.0e-5
IZ = 5.0e-5
J = 3.0e-5
L = 3.0
P = 1000.0


def _space_model(name="m"):
    m = SpaceModel(name)
    m.add_material("steel", E, NU)
    m.add_section("S", A, IY, IZ, J)
    return m


def _rel_close(test, actual, expected, rel=1e-9, abs_tol=1e-15):
    test.assertTrue(
        math.isclose(actual, expected, rel_tol=rel, abs_tol=abs_tol),
        msg=f"actual={actual!r} expected={expected!r}",
    )


def _cantilever_column(load_kwargs):
    """ستون قائم از (0,0,0) تا (0,0,L) با پای گیردار و بار نوک."""
    m = _space_model("column")
    m.add_node(1, 0.0, 0.0, 0.0)
    m.add_node(2, 0.0, 0.0, L)
    m.add_member(1, 1, 2, "steel", "S")
    m.add_restraint(1, True, True, True, True, True, True)
    m.add_nodal_load(2, **load_kwargs)
    return m


class ClosedFormCantileverTest(unittest.TestCase):

    def test_vertical_axial_load_matches_PL_over_EA(self):
        m = _cantilever_column({"fz": P})
        r = solve_space_frame(m)
        _rel_close(self, r.displacements[2][2], P * L / (E * A))
        _rel_close(self, r.reactions[1][2], -P)

    def test_lateral_load_along_X_uses_Iy_and_gives_PL3_over_3EIy(self):
        """ستون قائم با reference پیش‌فرض X: محور محلی z = X، پس خمش در X با Iy است."""
        m = _cantilever_column({"fx": P})
        r = solve_space_frame(m)
        _rel_close(self, r.displacements[2][0], P * L ** 3 / (3.0 * E * IY))
        _rel_close(self, r.reactions[1][0], -P)
        _rel_close(self, abs(r.reactions[1][4]), P * L)

    def test_lateral_load_along_Y_uses_Iz_and_gives_PL3_over_3EIz(self):
        """ستون قائم با reference پیش‌فرض X: محور محلی y = -Y، پس خمش در Y با Iz است."""
        m = _cantilever_column({"fy": P})
        r = solve_space_frame(m)
        _rel_close(self, abs(r.displacements[2][1]), P * L ** 3 / (3.0 * E * IZ))
        # بار در جهت Y: واکنش نیرویی -P در Y و لنگر پای ستون حول X برابر P·L است؛ لنگر حول Z صفر است.
        _rel_close(self, r.reactions[1][1], -P)
        _rel_close(self, abs(r.reactions[1][3]), P * L)
        _rel_close(self, r.reactions[1][5], 0.0, abs_tol=1e-9)

    def test_torsion_matches_TL_over_GJ(self):
        m = _space_model("torsion")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, L, 0.0, 0.0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        T_MOMENT = 100.0
        m.add_nodal_load(2, mx=T_MOMENT)
        r = solve_space_frame(m)
        _rel_close(self, r.displacements[2][3], T_MOMENT * L / (G * J))
        _rel_close(self, r.reactions[1][3], -T_MOMENT)


class InclinedMemberTest(unittest.TestCase):

    def _inclined(self, load_kwargs):
        # x = (0.6, 0, 0.8)، z_local = (-0.8, 0, 0.6) با ref = Z، طول = 5
        m = _space_model("inclined")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 3.0, 0.0, 4.0)
        m.add_member(1, 1, 2, "steel", "S", ref_vector=(0, 0, 1))
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_nodal_load(2, **load_kwargs)
        return m

    def test_axial_load_on_inclined_member_matches_FL_over_EA(self):
        Lm = 5.0
        m = self._inclined({"fx": 0.6 * P, "fz": 0.8 * P})
        r = solve_space_frame(m)
        ux, uz = r.displacements[2][0], r.displacements[2][2]
        axial = ux * 0.6 + uz * 0.8
        _rel_close(self, axial, P * Lm / (E * A))

    def test_transverse_load_in_local_z_uses_Iy_and_gives_PL3_over_3EIy(self):
        Lm = 5.0
        m = self._inclined({"fx": -0.8 * P, "fz": 0.6 * P})
        r = solve_space_frame(m)
        ux, uy, uz = r.displacements[2][0:3]
        along_z = -0.8 * ux + 0.6 * uz
        along_y = uy
        _rel_close(self, along_z, P * Lm ** 3 / (3.0 * E * IY))
        self.assertLess(abs(along_y), 1e-12)


class PlanarEquivalenceWithTwoDEngineTest(unittest.TestCase):
    """قاب مسطح در صفحهٔ xy باید با موتور دوبعدی موجود (frame2d) یکسان حل شود.

    مؤلفه‌های خارج از صفحه (uz، rx، ry) برای همه گره‌ها مقید می‌شوند تا مسئله
    دقیقاً به حالت دوبعدی تقلیل یابد. مقدار I دوبعدی برابر Iz مقطع فضایی است.
    """

    def test_portal_frame_matches_frame2d_displacements_and_reactions(self):
        coords = {1: (0.0, 0.0), 2: (0.0, 4.0), 3: (6.0, 4.0), 4: (6.0, 0.0)}
        members = [(1, 1, 2), (2, 2, 3), (3, 3, 4)]
        loads = {2: (10.0, -20.0, 5.0), 3: (0.0, -8.0, 0.0)}
        fixed_base = (1, 4)

        two_d = StructuralModel("portal2d")
        two_d.add_material("steel", E)
        two_d.add_section("S", A, IZ)
        for nid, (x, y) in coords.items():
            two_d.add_node(nid, x, y)
        for mid, ni, nj in members:
            two_d.add_member(mid, ni, nj, "steel", "S")
        for nid in fixed_base:
            two_d.add_restraint(nid, ux=True, uy=True, rz=True)
        for nid, (fx, fy, mz) in loads.items():
            two_d.add_nodal_load(nid, fx=fx, fy=fy, mz=mz)
        res2 = solve_frame(two_d)

        three_d = _space_model("portal3d")
        for nid, (x, y) in coords.items():
            three_d.add_node(nid, x, y, 0.0)
        for mid, ni, nj in members:
            three_d.add_member(mid, ni, nj, "steel", "S")
        for nid in coords:
            out_of_plane = nid in fixed_base
            three_d.add_restraint(
                nid,
                ux=nid in fixed_base, uy=nid in fixed_base, uz=True,
                rx=True, ry=True, rz=out_of_plane,
            )
        for nid, (fx, fy, mz) in loads.items():
            three_d.add_nodal_load(nid, fx=fx, fy=fy, mz=mz)
        res3 = solve_space_frame(three_d)

        for nid in coords:
            d2 = res2.displacements[nid]
            d3 = res3.displacements[nid]
            _rel_close(self, d3[0], d2[0], rel=1e-8, abs_tol=1e-14)
            _rel_close(self, d3[1], d2[1], rel=1e-8, abs_tol=1e-14)
            _rel_close(self, d3[5], d2[2], rel=1e-8, abs_tol=1e-14)
        for nid in fixed_base:
            r2 = res2.reactions[nid]
            r3 = res3.reactions[nid]
            _rel_close(self, r3[0], r2[0], rel=1e-8, abs_tol=1e-9)
            _rel_close(self, r3[1], r2[1], rel=1e-8, abs_tol=1e-9)
            _rel_close(self, r3[5], r2[2], rel=1e-8, abs_tol=1e-9)


class SpatialEquilibriumTest(unittest.TestCase):
    """سه‌پایهٔ فضایی: تعادل کلی و تعادل هر گره آزاد، با بار ترکیبی نیرو و لنگر."""

    def _tripod(self):
        m = _space_model("tripod")
        base = {
            1: (3.0, 0.0, 0.0),
            2: (-1.5, 2.598076211353316, 0.0),
            3: (-1.5, -2.598076211353316, 0.0),
        }
        apex = 4
        for nid, (x, y, z) in base.items():
            m.add_node(nid, x, y, z)
            m.add_restraint(nid, True, True, True, True, True, True)
        m.add_node(apex, 0.0, 0.0, 3.0)
        for mid, nid in enumerate(base, start=1):
            m.add_member(mid, nid, apex, "steel", "S")
        apex_load = (5.0, -7.0, -20.0, 1.0, 2.0, -1.0)
        m.add_nodal_load(apex, *apex_load)
        return m, base, apex, apex_load

    @staticmethod
    def _global_end_force(axes, q6):
        """تبدیل نیروی انتهایی محلی شش‌تایی به سراسری: g_c = Σ_k axes[k][c] · q_k (برای هر دو قسمت)."""
        g = [0.0] * 6
        for part in (0, 1):
            for c in range(3):
                g[part * 3 + c] = sum(axes[k][c] * q6[part * 3 + k] for k in range(3))
        return g

    def test_global_force_and_moment_balance(self):
        m, base, apex, apex_load = self._tripod()
        r = solve_space_frame(m)
        total_force = [0.0] * 6
        for nid in base:
            for k in range(6):
                total_force[k] += r.reactions[nid][k]
        for k in range(6):
            total_force[k] += apex_load[k]
        for k in range(3):
            self.assertAlmostEqual(total_force[k], 0.0, delta=1e-7)

        moment_sum = [0.0, 0.0, 0.0]
        for nid, (x, y, z) in base.items():
            Rf = r.reactions[nid][0:3]
            Rm = r.reactions[nid][3:6]
            cross = (y * Rf[2] - z * Rf[1], z * Rf[0] - x * Rf[2], x * Rf[1] - y * Rf[0])
            for k in range(3):
                moment_sum[k] += cross[k] + Rm[k]
        ax, ay, az = m.nodes[apex].x, m.nodes[apex].y, m.nodes[apex].z
        fx, fy, fz = apex_load[0:3]
        cross_apex = (ay * fz - az * fy, az * fx - ax * fz, ax * fy - ay * fx)
        for k in range(3):
            moment_sum[k] += cross_apex[k] + apex_load[3 + k]
        for k in range(3):
            self.assertAlmostEqual(moment_sum[k], 0.0, delta=1e-6)

    def test_joint_equilibrium_at_free_apex_node(self):
        """در گرهٔ آزاد، مجموع نیروهای سراسری انتهایی اعضا باید برابر بار اعمالی گره باشد."""
        m, base, apex, apex_load = self._tripod()
        r = solve_space_frame(m)
        total = [0.0] * 6
        for mem in m.members.values():
            if apex not in (mem.node_i, mem.node_j):
                continue
            ni = m.nodes[mem.node_i]
            nj = m.nodes[mem.node_j]
            x, y, z, _ = member_axes((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z), mem.ref_vector)
            q_i, q_j = r.member_end_actions[mem.id]
            q = q_i if mem.node_i == apex else q_j
            g = self._global_end_force((x, y, z), q)
            for k in range(6):
                total[k] += g[k]
        for k in range(6):
            self.assertAlmostEqual(total[k], apex_load[k], delta=1e-6)


class StabilityAndValidationTest(unittest.TestCase):

    def test_no_restraints_is_reported_as_unstable(self):
        m = _space_model("free")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 0.0, 0.0, L)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_nodal_load(2, fz=P)
        with self.assertRaises(SingularSystemError) as ctx:
            solve_space_frame(m)
        self.assertIn("unstable", str(ctx.exception))
        self.assertIn("no restraints", str(ctx.exception))

    def test_base_restrained_only_in_translation_is_singular(self):
        """پای ستون فقط در انتقال مقید است؛ دوران آزاد می‌تواند حرکت صلب ایجاد کند."""
        m = _space_model("hinge_only")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 0.0, 0.0, L)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, True, True, True, False, False, False)
        m.add_nodal_load(2, fx=P)
        with self.assertRaises(SingularSystemError):
            solve_space_frame(m)

    def test_member_with_missing_node_is_rejected(self):
        m = _space_model("bad_ref")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_member(1, 1, 99, "steel", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        with self.assertRaises(ModelError):
            solve_space_frame(m)

    def test_disconnected_node_is_rejected(self):
        m = _cantilever_column({"fz": P})
        m.add_node(3, 5.0, 5.0, 5.0)
        with self.assertRaises(ModelError):
            solve_space_frame(m)

    def test_parallel_reference_vector_is_rejected(self):
        m = _space_model("parallel")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, L, 0.0, 0.0)
        m.add_member(1, 1, 2, "steel", "S", ref_vector=(1, 0, 0))
        m.add_restraint(1, True, True, True, True, True, True)
        with self.assertRaises(ModelError):
            solve_space_frame(m)

    def test_nonpositive_modulus_is_rejected(self):
        m = SpaceModel("badE")
        m.add_material("bad", 0.0, 0.3)
        m.add_section("S", A, IY, IZ, J)
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 0.0, 0.0, L)
        m.add_member(1, 1, 2, "bad", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        with self.assertRaises(ModelError):
            solve_space_frame(m)

    def test_invalid_poisson_ratio_is_rejected(self):
        m = SpaceModel("badnu")
        m.add_material("bad", E, 0.6)
        m.add_section("S", A, IY, IZ, J)
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 0.0, 0.0, L)
        m.add_member(1, 1, 2, "bad", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        with self.assertRaises(ModelError):
            solve_space_frame(m)


class NonFiniteInputRejectionTest(unittest.TestCase):
    """هیچ ورودی عددی غیرمتناهی (NaN، +inf، -inf) نباید به مونتاژ یا حل‌گر برسد.

    solve_dense با patch جایگزین می‌شود تا ثابت شود رد شدن قبل از حل انجام می‌شود.
    """

    BAD_VALUES = (float("nan"), float("inf"), float("-inf"))

    def _assert_rejected_before_solver(self, model):
        with mock.patch("structpin.fem.frame3d.solve_dense", side_effect=AssertionError("reached solver")):
            with self.assertRaises(ModelError):
                solve_space_frame(model)

    def test_nonfinite_nodal_load_components_are_rejected(self):
        for comp in ("fx", "fy", "fz", "mx", "my", "mz"):
            for value in self.BAD_VALUES:
                with self.subTest(component=comp, value=value):
                    m = _cantilever_column({comp: value})
                    self._assert_rejected_before_solver(m)

    def test_nonfinite_node_coordinates_are_rejected(self):
        for axis in range(3):
            for value in self.BAD_VALUES:
                with self.subTest(axis=axis, value=value):
                    m = _space_model("badcoord")
                    coords = [0.0, 0.0, L]
                    coords[axis] = value
                    m.add_node(1, 0.0, 0.0, 0.0)
                    m.add_node(2, *coords)
                    m.add_member(1, 1, 2, "steel", "S")
                    m.add_restraint(1, True, True, True, True, True, True)
                    self._assert_rejected_before_solver(m)

    def test_nonfinite_material_and_section_values_are_rejected(self):
        for value in self.BAD_VALUES:
            for field in ("E", "nu"):
                with self.subTest(material=field, value=value):
                    m = SpaceModel("badmat")
                    E_v = value if field == "E" else E
                    nu_v = value if field == "nu" else NU
                    m.add_material("steel", E_v, nu_v)
                    m.add_section("S", A, IY, IZ, J)
                    m.add_node(1, 0.0, 0.0, 0.0)
                    m.add_node(2, 0.0, 0.0, L)
                    m.add_member(1, 1, 2, "steel", "S")
                    m.add_restraint(1, True, True, True, True, True, True)
                    self._assert_rejected_before_solver(m)
            for field in ("A", "Iy", "Iz", "J"):
                with self.subTest(section=field, value=value):
                    vals = {"A": A, "Iy": IY, "Iz": IZ, "J": J}
                    vals[field] = value
                    m = SpaceModel("badsec")
                    m.add_material("steel", E, NU)
                    m.add_section("S", vals["A"], vals["Iy"], vals["Iz"], vals["J"])
                    m.add_node(1, 0.0, 0.0, 0.0)
                    m.add_node(2, 0.0, 0.0, L)
                    m.add_member(1, 1, 2, "steel", "S")
                    m.add_restraint(1, True, True, True, True, True, True)
                    self._assert_rejected_before_solver(m)

    def test_nonfinite_ref_vector_components_are_rejected(self):
        for comp in range(3):
            for value in self.BAD_VALUES:
                with self.subTest(component=comp, value=value):
                    ref = [0.0, 0.0, 1.0]
                    ref[comp] = value
                    m = _space_model("badref")
                    m.add_node(1, 0.0, 0.0, 0.0)
                    m.add_node(2, 3.0, 0.0, 4.0)
                    m.add_member(1, 1, 2, "steel", "S", ref_vector=tuple(ref))
                    m.add_restraint(1, True, True, True, True, True, True)
                    self._assert_rejected_before_solver(m)


class RestraintFlagValidationTest(unittest.TestCase):
    """هر شش پرچم قید باید bool واقعی باشد؛ مقادیر دیگر پیش از حل‌گر رد می‌شوند."""

    BAD_FLAGS = (1, 0, None, "True", 1.0, [True])
    FLAGS = ("ux", "uy", "uz", "rx", "ry", "rz")

    def test_non_bool_restraint_flag_is_rejected_before_solver(self):
        for flag in self.FLAGS:
            for bad in self.BAD_FLAGS:
                with self.subTest(flag=flag, value=bad):
                    m = _space_model("badflag")
                    m.add_node(1, 0.0, 0.0, 0.0)
                    m.add_node(2, 0.0, 0.0, L)
                    m.add_member(1, 1, 2, "steel", "S")
                    m.add_restraint(1, **{flag: bad}, **{f: True for f in self.FLAGS if f != flag})
                    m.add_nodal_load(2, fz=P)
                    with mock.patch("structpin.fem.frame3d.solve_dense", side_effect=AssertionError("reached solver")):
                        with self.assertRaises(ModelError):
                            solve_space_frame(m)

    def test_all_bool_flags_still_solve(self):
        """کنترل مثبت: همان مدل با پرچم‌های bool واقعی حل می‌شود."""
        m = _cantilever_column({"fz": P})
        r = solve_space_frame(m)
        _rel_close(self, r.displacements[2][2], P * L / (E * A))


class OverflowRejectionTest(unittest.TestCase):
    """سرریز یا زیرسرریز عددی باید پیش از حل‌گر با ModelError رد شود."""

    def _assert_rejected_before_solver(self, model):
        with mock.patch("structpin.fem.frame3d.solve_dense", side_effect=AssertionError("reached solver")):
            with self.assertRaises(ModelError):
                solve_space_frame(model)

    def test_coordinate_difference_overflow_is_rejected(self):
        m = _space_model("coordovf")
        m.add_node(1, -1e308, 0.0, 0.0)
        m.add_node(2, 1e308, 0.0, 0.0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        self._assert_rejected_before_solver(m)

    def test_length_scale_underflow_is_rejected(self):
        m = _space_model("hugeL")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 1e200, 0.0, 0.0)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_nodal_load(2, fx=1.0)
        self._assert_rejected_before_solver(m)

    def test_modulus_area_overflow_is_rejected(self):
        m = SpaceModel("EAovf")
        m.add_material("steel", 1e308, NU)
        m.add_section("S", 1e10, IY, IZ, J)
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 0.0, 0.0, L)
        m.add_member(1, 1, 2, "steel", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_nodal_load(2, fz=P)
        self._assert_rejected_before_solver(m)

    def test_nodal_load_sum_overflow_is_rejected(self):
        m = _cantilever_column({"fz": 1e308})
        m.add_nodal_load(2, fz=1e308)
        self._assert_rejected_before_solver(m)


class NonFiniteLoadRuleTest(unittest.TestCase):
    """قاعدهٔ validate مستقیماً آزموده می‌شود (نه فقط از طریق لایه‌های دیگر)."""

    def test_validate_reports_every_nonfinite_nodal_load_component(self):
        for comp in ("fx", "fy", "fz", "mx", "my", "mz"):
            for value in (float("nan"), float("inf"), float("-inf")):
                with self.subTest(component=comp, value=value):
                    m = _cantilever_column({comp: value})
                    errors = m.validate()
                    self.assertTrue(
                        any(comp in e and "must be finite" in e for e in errors),
                        msg=f"validate() did not flag {comp}={value}: {errors}",
                    )

    def test_validate_accepts_finite_loads_including_zero_and_negative(self):
        m = _cantilever_column({"fx": -0.0, "fz": -1e6, "mz": 0.0})
        self.assertEqual(m.validate(), [])


class AxisSignInvarianceP1Test(unittest.TestCase):
    """T5 و T6 و هشدارها: ناوردایی چرخش π، علامت نیروی محوری، و هشدار نزدیک قائم."""

    S = (1, -1, -1, 1, -1, -1)  # تبدیل نیروهای محلی تحت چرخش π حول محور عضو

    @staticmethod
    def _member(ref, load):
        m = _space_model("pi")
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 3.0, 0.0, 4.0)
        m.add_member(1, 1, 2, "steel", "S", ref_vector=ref)
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_nodal_load(2, **load)
        return m

    # T5: دو ref که z و −z می‌دهند (همان هندسه) → پاسخ سراسری یکسان؛ V و M علامت عوض می‌کنند
    def test_T5_pi_rotation_leaves_global_response_and_flips_only_transverse_local_signs(self):
        load = {"fx": -800.0, "fz": 600.0}
        ra = solve_space_frame(self._member((0, 0, 1), load))
        rb = solve_space_frame(self._member((0.8, 0.0, -0.6), load))
        for k in range(6):
            _rel_close(self, rb.displacements[2][k], ra.displacements[2][k], rel=1e-12, abs_tol=1e-18)
            _rel_close(self, rb.reactions[1][k], ra.reactions[1][k], rel=1e-12, abs_tol=1e-9)
        for end in (0, 1):
            qa = ra.member_end_actions[1][end]
            qb = rb.member_end_actions[1][end]
            for k in range(6):
                _rel_close(self, qb[k], self.S[k] * qa[k], rel=1e-10, abs_tol=1e-6)

    # T6: علامت نیروی محوری: کشش یعنی q_j[0] = +P و q_i[0] = −P
    def test_T6_axial_tension_sign_vertical_horizontal_inclined(self):
        P_ = 1000.0
        m_v = _cantilever_column({"fz": P_})  # قائم، بار کششی در +Z
        m_h = _space_model("h")
        m_h.add_node(1, 0, 0, 0); m_h.add_node(2, 3, 0, 0)
        m_h.add_member(1, 1, 2, "steel", "S")
        m_h.add_restraint(1, True, True, True, True, True, True)
        m_h.add_nodal_load(2, fx=P_)  # افقی، بار کششی در +X
        m_i = self._member(None, {"fx": 0.6 * P_, "fz": 0.8 * P_})  # مایل، بار کششی در امتداد عضو
        for name, m in (("vertical", m_v), ("horizontal", m_h), ("inclined", m_i)):
            with self.subTest(case=name):
                r = solve_space_frame(m)
                qi, qj = r.member_end_actions[1]
                _rel_close(self, qj[0], P_, rel=1e-9)   # کشش: N در انتهای j مثبت است
                _rel_close(self, qi[0], -P_, rel=1e-9)  # و در انتهای i منفی

    def test_warning_for_near_vertical_default_reference(self):
        m = _cantilever_column({"fz": P})
        m.nodes[2] = type(m.nodes[2])(2, 5e-7 * L, 0.0, L)  # tilt 5e-7 rad
        r = solve_space_frame(m)
        self.assertEqual(len(r.warnings), 1)
        self.assertIn("member 1", r.warnings[0])
        self.assertIn("ref_vector", r.warnings[0])

    def test_no_warning_for_exact_vertical_or_round_off_or_moderate_tilt(self):
        cases = {
            "exact": (0.0, L),
            "roundoff": (5e-13 * L, L),
            "moderate": (1e-3 * L, L),
        }
        for name, (xoff, zt) in cases.items():
            with self.subTest(case=name):
                m = _cantilever_column({"fz": P})
                m.nodes[2] = type(m.nodes[2])(2, xoff, 0.0, zt)
                self.assertEqual(solve_space_frame(m).warnings, ())

    def test_no_warning_when_explicit_reference_is_given(self):
        m = _cantilever_column({"fz": P})
        m.nodes[2] = type(m.nodes[2])(2, 5e-7 * L, 0.0, L)
        m.members[1] = type(m.members[1])(1, 1, 2, "steel", "S", (1.0, 0.0, 0.0))
        self.assertEqual(solve_space_frame(m).warnings, ())

    def test_global_response_is_continuous_across_the_pole(self):
        """پاسخ سراسری در دو طرف قائم با انحراف ±5e-7 باید تقریباً یکسان باشد."""
        tips = []
        for sgn in (1.0, -1.0):
            m = _cantilever_column({"fx": P})
            m.nodes[2] = type(m.nodes[2])(2, sgn * 5e-7 * L, 0.0, L)
            tips.append(solve_space_frame(m).displacements[2][0])
        self.assertTrue(math.isclose(tips[0], tips[1], rel_tol=1e-5))


if __name__ == "__main__":
    unittest.main()
