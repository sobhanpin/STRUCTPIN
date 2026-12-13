"""تحلیل مرتبه دوم P-Delta با حل‌گر پراکنده (solver="sparse") در برابر مسیر متراکم (solver="dense").

مراجع مستقل:
    - ستون اویلر دوسرمفصل: بار بحرانی P_cr = π²EI/L².
    - ستون دوسرمفصل با بار عرضی H در میانه و نیروی محوری فشاری P (تیر-ستون دقیق):
      δ_mid = (HL³/48EI)·3(tan u − u)/u³ با u = (L/2)√(P/EI)؛ نسبت بزرگ‌نمایی A(u) = 3(tan u − u)/u³.
    - پیوستگی و تشخیص: ناپایداری بالاتر از P_cr، عدم همگرایی با max_iter کم، تکینگی مکانیزم.

قاب دوبعدی به‌صورت قاب سه‌بعدی مسطح (صفحهٔ XY، مدل با قیود مسطح) نمایش داده شده است.
"""

import math
import unittest

from structpin.fem.frame3d import SpaceMechanismError, solve_space_frame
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
IZ = A * (3e-3) ** 2          # مقطع لاغر: اثر برشی و اینرسی دورانی ناچیز
IY = 2.0 * IZ
J = IY + IZ
PCR = math.pi ** 2 * E * IZ / L ** 2


def _column(n, load_p, load_h=0.0):
    """ستون دوسرمفصل در امتداد X؛ فشار محوری P (نیروی گرهی فشاری) و بار عرضی H در میانه."""
    m = SpaceModel("column")
    m.add_material("s", E, NU, 0.0, 7800.0)
    m.add_section("S", A, IY, IZ, J)
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, False, False)   # ux,uy,uz,rx (ry,rz آزاد)
    m.add_restraint(1, uy=True, uz=True, rx=True, ry=True)
    for k in range(1, n):
        m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    m.add_restraint(n + 1, uy=True, uz=True, rx=True, ry=True)
    if load_p:
        m.add_nodal_load(n + 1, fx=-load_p)
    if load_h:
        m.add_nodal_load(n // 2 + 1, fy=load_h)
    return m


def _amplification(u):
    return 3.0 * (math.tan(u) - u) / u ** 3


def _mid_deflection(res, n):
    return res.displacements[n // 2 + 1][1]


def _building(nx, ny, nz, bay=4.0, h=3.2):
    m = SpaceModel("bldg")
    m.add_material("c", 3e10, 0.2, 1e-5, 2400.0)
    m.add_section("S", 0.09, 6.75e-4, 6.75e-4, 1.1e-3)

    def nid(i, j, k):
        return 1 + i + (nx + 1) * (j + (ny + 1) * k)

    for k in range(nz + 1):
        for j in range(ny + 1):
            for i in range(nx + 1):
                m.add_node(nid(i, j, k), i * bay, j * bay, k * h)
    mid = 1
    for k in range(nz):
        for j in range(ny + 1):
            for i in range(nx + 1):
                m.add_member(mid, nid(i, j, k), nid(i, j, k + 1), "c", "S")
                mid += 1
    for k in range(1, nz + 1):
        for j in range(ny + 1):
            for i in range(nx):
                m.add_member(mid, nid(i, j, k), nid(i + 1, j, k), "c", "S")
                mid += 1
        for j in range(ny):
            for i in range(nx + 1):
                m.add_member(mid, nid(i, j, k), nid(i, j + 1, k), "c", "S")
                mid += 1
    for j in range(ny + 1):
        for i in range(nx + 1):
            m.add_restraint(nid(i, j, 0), True, True, True, True, True, True)
    for j in range(ny + 1):
        for i in range(nx + 1):
            m.add_nodal_load(nid(i, j, nz), fx=8.0, fy=-2.0)
            m.add_nodal_load(nid(i, j, nz), fz=-25.0)
    return m


class SparseDensePdeltaParityTest(unittest.TestCase):

    def test_planar_column_with_axial_and_lateral_load(self):
        n = 8
        model = _column(n, 0.3 * PCR, 500.0)
        rd, idd = solve_space_frame_second_order(model)
        rs, ids = solve_space_frame_second_order(model, solver="sparse")
        self.assertEqual(idd.iterations, ids.iterations)
        self.assertTrue(ids.converged)
        scale = max(abs(v) for comps in rd.displacements.values() for v in comps)
        worst = max(abs(a - b) for nid in rd.displacements
                    for a, b in zip(rd.displacements[nid], rs.displacements[nid]))
        self.assertLess(worst / scale, 1e-9)
        for mid in rd.member_end_actions:
            for ea, eb in zip(rd.member_end_actions[mid][0], rs.member_end_actions[mid][0]):
                self.assertLess(abs(ea - eb), 1e-7 * max(1.0, abs(ea)))

    def test_three_dimensional_building_with_gravity_and_lateral(self):
        model = _building(2, 2, 2)
        rd, idd = solve_space_frame_second_order(model)
        rs, ids = solve_space_frame_second_order(model, solver="sparse")
        self.assertEqual(idd.iterations, ids.iterations)
        scale = max(abs(v) for comps in rd.displacements.values() for v in comps)
        worst = max(abs(a - b) for nid in rd.displacements
                    for a, b in zip(rd.displacements[nid], rs.displacements[nid]))
        self.assertLess(worst / scale, 1e-8)


class SparsePdeltaAnalyticTest(unittest.TestCase):

    def test_midspan_amplification_matches_exact_beam_column(self):
        n = 8
        H = 300.0
        delta0 = H * L ** 3 / (48.0 * E * IZ)
        for ratio in (0.2, 0.5, 0.8):
            P = ratio * PCR
            u = (L / 2.0) * math.sqrt(P / (E * IZ))
            exact = delta0 * _amplification(u)
            for solver in ("dense", "sparse"):
                res, info = solve_space_frame_second_order(_column(n, P, H), solver=solver)
                self.assertTrue(info.converged)
                fe = _mid_deflection(res, n)
                self.assertLess(abs(fe / exact - 1.0), 2e-2, msg=f"{solver} P/Pcr={ratio}")

    def test_sparse_and_dense_amplification_increase_with_load(self):
        n = 8
        H = 300.0
        values = []
        for ratio in (0.1, 0.4, 0.7):
            res, _ = solve_space_frame_second_order(_column(n, ratio * PCR, H), solver="sparse")
            values.append(_mid_deflection(res, n))
        self.assertLess(values[0], values[1])
        self.assertLess(values[1], values[2])

    def test_linear_limit_recovers_first_order_solution(self):
        n = 8
        H = 300.0
        lin = solve_space_frame(_column(n, 0.0, H))
        res, _ = solve_space_frame_second_order(_column(n, 1e-6 * PCR, H), solver="sparse")
        self.assertLess(abs(_mid_deflection(res, n) / _mid_deflection(lin, n) - 1.0), 1e-4)


class SparsePdeltaControlsTest(unittest.TestCase):

    def test_nonconvergence_is_reported_for_both_paths(self):
        for solver in ("dense", "sparse"):
            with self.subTest(solver=solver):
                with self.assertRaises(SecondOrderConvergenceError):
                    solve_space_frame_second_order(_column(8, 0.9 * PCR, 300.0), max_iter=1, solver=solver)

    def test_instability_above_critical_load_is_reported_for_both_paths(self):
        for solver in ("dense", "sparse"):
            with self.subTest(solver=solver):
                with self.assertRaises(SecondOrderInstabilityError):
                    solve_space_frame_second_order(_column(8, 1.05 * PCR, 300.0), solver=solver)

    def test_linear_mechanism_is_reported_as_singular_for_both_paths(self):
        for solver in ("dense", "sparse"):
            with self.subTest(solver=solver):
                m = _column(4, 0.0, 10.0)
                m.restraints = [r for r in m.restraints if r.node != 1]
                with self.assertRaises(SpaceMechanismError):
                    solve_space_frame_second_order(m, solver=solver)

    def test_invalid_arguments_rejected(self):
        m = _column(4, 0.0, 10.0)
        with self.assertRaises(ValueError):
            solve_space_frame_second_order(m, solver="magic")
        with self.assertRaises(ValueError):
            solve_space_frame_second_order(m, tol=0.0, solver="sparse")
        with self.assertRaises(ValueError):
            solve_space_frame_second_order(m, max_iter=0, solver="sparse")

    def test_end_release_parity_and_mechanism_detection(self):
        """مفصل میانی بدون قید جانبی یک مکانیزم است (هر دو مسیر آن را گزارش می‌کنند)؛
        با قید جانبی در گرهٔ مفصل، دو مسیر باید نتیجهٔ یکسان بدهند."""
        mech = _column(4, 0.2 * PCR, 50.0)
        mech.add_member_release(2, "j", ("tz",))
        for solver in ("dense", "sparse"):
            with self.subTest(solver=solver, case="unsupported hinge"):
                with self.assertRaises(SpaceMechanismError):
                    solve_space_frame_second_order(mech, solver=solver)

        def supported():
            m = _column(4, 0.2 * PCR, 50.0)
            m.add_restraint(3, uy=True)            # قید جانبی گرهٔ مفصل
            m.add_member_release(2, "j", ("tz",))
            return m
        rd, idd = solve_space_frame_second_order(supported(), solver="dense")
        rs, ids = solve_space_frame_second_order(supported(), solver="sparse")
        self.assertEqual(idd.iterations, ids.iterations)
        scale = max(abs(v) for comps in rd.displacements.values() for v in comps)
        worst = max(abs(a - b) for nid in rd.displacements
                    for a, b in zip(rd.displacements[nid], rs.displacements[nid]))
        self.assertLess(worst / scale, 1e-9)
        for mid in (2, 3):
            self.assertLess(abs(rs.member_end_actions[mid][0][5]), 1e-9 * max(1.0, abs(rd.member_end_actions[mid][0][5])) + 1e-9)

    def test_default_is_dense_and_identical_to_explicit_dense(self):
        m = _column(6, 0.4 * PCR, 200.0)
        a, ia = solve_space_frame_second_order(m)
        b, ib = solve_space_frame_second_order(m, solver="dense")
        self.assertEqual(a.displacements, b.displacements)
        self.assertEqual(ia, ib)


if __name__ == "__main__":
    unittest.main()
