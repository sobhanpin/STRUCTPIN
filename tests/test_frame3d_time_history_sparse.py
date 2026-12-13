"""تاریخچهٔ زمانی Frame3D با حل‌گر پراکنده (solver="sparse") در برابر مسیر متراکم (solver="dense").

مراجع:
    - مسیر متراکم موجود (پیش‌فرض) با مراجع تحلیلی و تعادل دینامیکی قبلاً اعتبارسنجی شده است.
    - مرجع تحلیلی دو دهانهٔ مفصل‌دار (جمع مودی Duhamel) از test_frame3d_time_history_releases.
    - تعادل دینامیکی M a + C v + K u = 0 با ماتریس‌های پراکندهٔ مستقل (از مونتاژ پراکنده، نه متراکم).
    - همگرایی زمانی خود حل‌گر پراکنده (اختلاف متوالی با dt).

نکتهٔ عددی: تجزیهٔ ماتریس مؤثر یک‌بار انجام می‌شود؛ شمارش ساخت SparseCholesky در ماژول تاریخچه زمانی این را کنترل می‌کند.
"""

import math
import unittest
from unittest import mock

try:
    import tests.test_frame3d_modal_releases as MR
    import tests.test_frame3d_time_history_releases as TR
    import tests.test_frame3d_guyan_validation as GV
except ImportError:  # اجرا با discover -s tests
    import test_frame3d_modal_releases as MR
    import test_frame3d_time_history_releases as TR
    import test_frame3d_guyan_validation as GV

import structpin.fem.frame3d_time_history as TH
from structpin.fem.frame3d import assemble_space_frame_stiffness
from structpin.fem.frame3d_modal import assemble_mass_matrix
from structpin.fem.frame3d_time_history import GroundMotion, solve_space_frame_time_history
from structpin.fem.sparse_linalg import sparse_matvec
from structpin.model.structural_model import ModelError


def _sine(n, dt, f=3.0):
    return tuple(math.sin(2.0 * math.pi * f * k * dt) for k in range(n))


def _flatten(x):
    if isinstance(x, (list, tuple)):
        out = []
        for item in x:
            out.extend(_flatten(item))
        return out
    return [x]


def _max_rel(a_items, b_items):
    """بیشینهٔ خطای مطلق نسبت به بیشینهٔ مقدار مرجع، برای ساختارهای تودرتو (لیست/تاپل)."""
    flat_a = _flatten(a_items)
    flat_b = _flatten(b_items)
    scale = max(abs(v) for v in flat_a) or 1.0
    return max(abs(x - y) for x, y in zip(flat_a, flat_b)) / scale


def _compare_results(test, d, s, tol=1e-9):
    test.assertEqual(d.t, s.t)
    test.assertEqual(d.damping_omega[0] > 0.0, s.damping_omega[0] > 0.0)
    for a, b in zip(d.damping_omega, s.damping_omega):
        test.assertLess(abs(a - b) / a, 1e-8)
    for nid in d.displacements:
        test.assertLess(_max_rel([d.displacements[nid]], [s.displacements[nid]]), tol, msg=f"u node {nid}")
        test.assertLess(_max_rel([d.velocities[nid]], [s.velocities[nid]]), tol, msg=f"v node {nid}")
        test.assertLess(_max_rel([d.accelerations[nid]], [s.accelerations[nid]]), tol, msg=f"a node {nid}")
        test.assertLess(_max_rel([d.absolute_accelerations[nid]], [s.absolute_accelerations[nid]]), tol)
    for nid in d.reactions:
        test.assertLess(_max_rel([d.reactions[nid]], [s.reactions[nid]]), tol, msg=f"R node {nid}")
    for mid in d.member_end_forces:
        for end in ("i", "j"):
            test.assertLess(_max_rel([d.member_end_forces[mid][end]], [s.member_end_forces[mid][end]]), tol,
                            msg=f"end {mid}{end}")
    test.assertEqual(set(d.extrema), set(s.extrema))


class SparseTimeHistoryParityTest(unittest.TestCase):

    def test_two_span_hinged_with_release_and_default_rayleigh(self):
        rec = _sine(400, 0.002)
        gm = GroundMotion(0.002, {"Y": rec})
        d = solve_space_frame_time_history(MR._two_span_hinged(6, True), gm, damping=0.05, allow_releases=True)
        s = solve_space_frame_time_history(MR._two_span_hinged(6, True), gm, damping=0.05, allow_releases=True,
                                           solver="sparse")
        _compare_results(self, d, s)

    def test_three_directions_with_initial_state(self):
        model = MR._fixed_pinned(6)
        dt = 0.002
        rec = _sine(300, dt, 2.0)
        u0 = {k: (0.0, 1e-4 * k, 0.0, 0.0, 0.0, 0.0) for k in range(2, 7)}
        v0 = {k: (0.0, 0.0, 0.0, 0.0, 0.0, 0.0) for k in range(2, 7)}
        gm = GroundMotion(dt, {"X": rec, "Y": tuple(0.5 * x for x in rec)})
        d = solve_space_frame_time_history(model, gm, damping=0.03, u0=u0, v0=v0, allow_releases=True)
        s = solve_space_frame_time_history(model, gm, damping=0.03, u0=u0, v0=v0, allow_releases=True,
                                           solver="sparse")
        _compare_results(self, d, s)

    def test_continuous_and_tripod_three_dimensional(self):
        dt = 0.002
        rec = _sine(250, dt, 2.5)
        gm = GroundMotion(dt, {"X": rec, "Y": rec, "Z": rec})
        for model, rel in ((MR._two_span_hinged(4, False), False), (GV._tripod(3, True), True)):
            with self.subTest(model=model.name):
                d = solve_space_frame_time_history(model, gm, damping=0.05, allow_releases=rel)
                s = solve_space_frame_time_history(model, gm, damping=0.05, allow_releases=rel, solver="sparse")
                _compare_results(self, d, s)


class SparseTimeHistoryPhysicsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        dt = 0.001
        steps = 1201
        acc = tuple(math.sin(math.pi * k * dt / 0.5) ** 2 if k * dt <= 0.5 else 0.0 for k in range(steps))
        cls.dt = dt
        cls.res = solve_space_frame_time_history(MR._two_span_hinged(8, True), GroundMotion(dt, {"Y": acc}),
                                                 damping=0.0, allow_releases=True, solver="sparse")
        cls.sample = list(range(0, steps, 40))
        cls.modal = {k: TR._analytic_modal(cls.res.t[k]) for k in cls.sample}

    def test_displacement_velocity_acceleration_match_modal_reference(self):
        for key, bound in (("u", 3e-4), ("v", 3e-4), ("a", 1e-2)):
            worst = scale = 0.0
            for k in self.sample:
                for node in (2, 5, 8, 11, 14, 17):
                    name, x = TR._node_position(node)
                    u, v, a = TR._field(self.modal[k], name, x)
                    fe = {"u": self.res.displacements[node][k][1], "v": self.res.velocities[node][k][1],
                          "a": self.res.accelerations[node][k][1]}[key]
                    ex = {"u": u, "v": v, "a": a}[key]
                    worst = max(worst, abs(fe - ex))
                    scale = max(scale, abs(ex))
            self.assertLess(worst / scale, bound, msg=key)

    def test_base_reaction_matches_analytic_base_shear(self):
        worst = scale = 0.0
        for k in self.sample:
            ex = TR._base_shear_analytic(self.modal[k])
            worst = max(worst, abs(self.res.reactions[1][k][1] - ex))
            scale = max(scale, abs(ex))
        self.assertLess(worst / scale, 5e-2)

    def test_dynamic_equilibrium_on_active_free_dofs_with_sparse_matrices(self):
        model = MR._two_span_hinged(6, True)
        dt = 0.001
        rec = _sine(400, dt, 3.0)
        res = solve_space_frame_time_history(model, GroundMotion(dt, {"Y": rec}), damping=0.05,
                                             allow_releases=True, solver="sparse")
        _nid, K, _F, _cache, _ax = assemble_space_frame_stiffness(model, sparse=True)
        M, node_ids = assemble_mass_matrix(model, condense_releases=True, sparse=True)
        pos = {nid: k for k, nid in enumerate(node_ids)}
        ndof = len(M)
        restrained = set()
        for r in model.restraints:
            for c, name in enumerate(("ux", "uy", "uz", "rx", "ry", "rz")):
                if getattr(r, name, False):
                    restrained.add(6 * pos[r.node] + c)
        active = [d for d in range(ndof) if d not in restrained
                  and (K[d].get(d, 0.0) > 0.0 or M[d].get(d, 0.0) > 0.0)]
        alpha, beta = res.rayleigh_mass, res.rayleigh_stiffness
        worst = scale = 0.0
        for k in range(0, len(res.t), 25):
            u = [0.0] * ndof
            v = [0.0] * ndof
            a = [0.0] * ndof
            for nid in node_ids:
                for c in range(6):
                    g = 6 * pos[nid] + c
                    u[g] = res.displacements[nid][k][c]
                    v[g] = res.velocities[nid][k][c]
                    a[g] = res.absolute_accelerations[nid][k][c]
            Ma = sparse_matvec(M, a)
            Mv = sparse_matvec(M, v)
            Kv = sparse_matvec(K, v)
            Ku = sparse_matvec(K, u)
            for d in active:
                resid = Ma[d] + alpha * Mv[d] + beta * Kv[d] + Ku[d]
                worst = max(worst, abs(resid))
                scale = max(scale, abs(Ma[d]), abs(Ku[d]))
        self.assertLess(worst, 1e-6 * max(scale, 1.0))

    def test_self_convergence_with_three_time_steps(self):
        def run(dt):
            steps = int(round(1.2 / dt)) + 1
            acc = tuple(math.sin(math.pi * k * dt / 0.5) ** 2 if k * dt <= 0.5 else 0.0 for k in range(steps))
            return solve_space_frame_time_history(MR._two_span_hinged(6, True), GroundMotion(dt, {"Y": acc}),
                                                  damping=0.0, allow_releases=True, solver="sparse")

        r2, r1, r05 = run(0.002), run(0.001), run(0.0005)

        def diff(ra, rb, sa, sb):
            worst = scale = 0.0
            for node in (5, 8, 12):
                for ka in range(0, 600, 20):
                    kb = int(round(ka * sa / sb))
                    fa = ra.displacements[node][ka][1]
                    fb = rb.displacements[node][kb][1]
                    worst = max(worst, abs(fa - fb))
                    scale = max(scale, abs(fa))
            return worst / scale

        self.assertLess(diff(r1, r05, 0.001, 0.0005), diff(r2, r1, 0.002, 0.001))

    def test_effective_matrix_is_factored_once_per_run(self):
        """ماتریس مؤثر و جرم فقط یک‌بار تجزیه می‌شوند؛ تعداد ساخت SparseCholesky ثابت و مستقل از گام‌هاست."""
        real = TH.SparseCholesky
        calls = []

        def counting(rows):
            calls.append(len(rows))
            return real(rows)

        dt = 0.001
        for steps in (200, 800):
            calls.clear()
            acc = _sine(steps, dt)
            with mock.patch.object(TH, "SparseCholesky", side_effect=counting):
                solve_space_frame_time_history(MR._two_span_hinged(4, True), GroundMotion(dt, {"Y": acc}),
                                               damping=0.05, allow_releases=True, solver="sparse")
            self.assertLessEqual(len(calls), 3, msg=f"steps={steps}")
        self.assertEqual(len(calls), 3)


class SparseTimeHistoryOptionTest(unittest.TestCase):

    def test_default_is_dense_and_identical_to_explicit_dense(self):
        gm = GroundMotion(0.002, {"Y": _sine(120, 0.002)})
        a = solve_space_frame_time_history(MR._fixed_pinned(4), gm, damping=0.05, allow_releases=True)
        b = solve_space_frame_time_history(MR._fixed_pinned(4), gm, damping=0.05, allow_releases=True,
                                           solver="dense")
        self.assertEqual(a.displacements, b.displacements)
        self.assertEqual(a.reactions, b.reactions)
        self.assertEqual(a.member_end_forces, b.member_end_forces)

    def test_unknown_solver_rejected(self):
        with self.assertRaises(ValueError):
            solve_space_frame_time_history(MR._fixed_pinned(4), GroundMotion(0.002, {"Y": (0.0, 0.0)}),
                                           solver="magic")

    def test_release_rejected_without_flag_in_sparse_path(self):
        with self.assertRaises(ModelError) as ctx:
            solve_space_frame_time_history(MR._two_span_hinged(4, True), GroundMotion(0.002, {"Y": (0.0, 0.0)}),
                                           solver="sparse")
        self.assertIn("End Release", str(ctx.exception))

    def test_static_loads_rejected_in_sparse_path(self):
        m = MR._two_span_hinged(4, False)
        m.add_nodal_load(3, fy=1.0)
        with self.assertRaises(ModelError):
            solve_space_frame_time_history(m, GroundMotion(0.002, {"Y": (0.0, 0.0)}), solver="sparse")

    def test_section_positions_with_release_rejected_in_sparse_path(self):
        with self.assertRaises(ModelError):
            solve_space_frame_time_history(MR._two_span_hinged(4, True), GroundMotion(0.002, {"Y": (0.0, 0.0, 0.0)}),
                                           damping=0.0, allow_releases=True, solver="sparse",
                                           section_positions=(0.5,))


if __name__ == "__main__":
    unittest.main()
