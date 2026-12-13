"""حل‌گر خطی پراکندهٔ اختیاری (solver="sparse") در مقابل مسیر متراکم مرجع (solver="dense").

مرجع‌ها:
    - linalg.solve_dense (مسیر متراکم موجود، بدون تغییر) برای دستگاه‌های متقارن معین مثبت.
    - نتایج حل استاتیکی مسیر متراکم برای همان مدل‌ها (مقایسهٔ مستقیم).
    - مدل‌های تحلیلی/مرجع موجود (تیر گیردار–مفصلی، دو دهانه) از ماژول‌های تست قبلی.
"""

import math
import unittest

try:
    import tests.test_frame3d_modal_releases as MR
    import tests.test_frame3d_guyan_validation as GV
except ImportError:  # اجرا با discover -s tests
    import test_frame3d_modal_releases as MR
    import test_frame3d_guyan_validation as GV

from structpin.fem.frame3d import (
    SpaceMechanismError,
    assemble_space_frame_stiffness,
    solve_space_frame,
)
from structpin.fem.linalg import SingularSystemError, solve_dense
from structpin.fem.sparse_linalg import solve_spd_sparse
from structpin.model.space_model import SpaceModel


def _spd_dense(n, seed):
    """A = BᵀB + I با B دترمینیستیک (LCG)؛ همیشه متقارن معین مثبت."""
    state = seed
    B = []
    for _ in range(n):
        row = []
        for _ in range(n):
            state = (1103515245 * state + 12345) % (2 ** 31)
            row.append((state / 2 ** 31) - 0.5)
        B.append(row)
    A = [[sum(B[k][i] * B[k][j] for k in range(n)) + (1.0 if i == j else 0.0) for j in range(n)]
         for i in range(n)]
    return A


def _to_rows(A):
    return [{j: A[i][j] for j in range(len(A)) if A[i][j] != 0.0} for i in range(len(A))]


class SparseSpdSolverTest(unittest.TestCase):

    def test_matches_dense_solver_on_random_spd_systems(self):
        for n, seed in ((3, 7), (8, 11), (20, 3)):
            A = _spd_dense(n, seed)
            b = [math.sin(i + 1.0) for i in range(n)]
            x_dense = solve_dense(A, b)
            x_sparse = solve_spd_sparse(_to_rows(A), b)
            scale = max(abs(v) for v in x_dense)
            self.assertLess(max(abs(a - c) for a, c in zip(x_dense, x_sparse)) / scale, 1e-9, msg=f"n={n}")

    def test_banded_tridiagonal_system(self):
        n = 30
        A = [[0.0] * n for _ in range(n)]
        for i in range(n):
            A[i][i] = 2.0
            if i + 1 < n:
                A[i][i + 1] = A[i + 1][i] = -1.0
        b = [1.0] * n
        x = solve_spd_sparse(_to_rows(A), b)
        # جواب تحلیلی: x_i = i(n+1−i)/2 (بدون حل عددی مرجع)
        for i in range(n):
            ex = (i + 1) * (n - i) / 2.0
            self.assertLess(abs(x[i] - ex), 1e-9 * ex)

    def test_singular_matrix_is_reported(self):
        rows = [{0: 1.0, 1: 1.0}, {0: 1.0, 1: 1.0}]
        with self.assertRaises(SingularSystemError):
            solve_spd_sparse(rows, [1.0, 1.0])

    def test_nonpositive_diagonal_is_reported(self):
        with self.assertRaises(SingularSystemError):
            solve_spd_sparse([{0: -1.0}], [1.0])

    def test_dimension_mismatch_raises_value_error(self):
        with self.assertRaises(ValueError):
            solve_spd_sparse([{0: 1.0}], [1.0, 2.0])


def _static_compare(test, model):
    d = solve_space_frame(model)
    s = solve_space_frame(model, solver="sparse")
    scale = max(max(abs(v) for v in comps) for comps in d.displacements.values()) or 1.0
    worst_u = max(abs(a - b) for nid in d.displacements
                  for a, b in zip(d.displacements[nid], s.displacements[nid]))
    worst_r = max(abs(a - b) for nid in d.reactions for a, b in zip(d.reactions[nid], s.reactions[nid]))
    worst_e = max(abs(a - b) for mid in d.member_end_actions for pa, pb in zip(d.member_end_actions[mid],
                                                                             s.member_end_actions[mid])
                  for a, b in zip(pa, pb))
    test.assertLess(worst_u / scale, 1e-10)
    test.assertLess(worst_r / max(scale, 1.0), 1e-9)
    test.assertLess(worst_e / max(scale, 1.0), 1e-9)


class SparseStaticParityTest(unittest.TestCase):

    def test_two_span_hinged_model(self):
        m = MR._two_span_hinged(6, True)
        m.add_nodal_load(5, fy=1.0, mz=0.5)
        _static_compare(self, m)

    def test_fixed_pinned_model(self):
        m = MR._fixed_pinned(8)
        m.add_nodal_load(5, fy=1.0)
        _static_compare(self, m)

    def test_continuous_two_span_model(self):
        m = MR._two_span_hinged(6, False)
        m.add_nodal_load(5, fz=2.0)
        _static_compare(self, m)

    def test_tripod_with_ball_joint(self):
        m = GV._tripod(4, True)
        m.add_nodal_load(2, fx=1.0, fz=-3.0)
        _static_compare(self, m)

    def test_member_uniform_load_path(self):
        m = SpaceModel("udl")
        m.add_material("s", 2e11, 0.3, 0.0, 7800.0)
        m.add_section("S", 0.01, 2e-7, 1e-7, 3e-7)
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, 3.0, 0.0, 0.0)
        m.add_node(3, 6.0, 0.0, 0.0)
        m.add_member(1, 1, 2, "s", "S")
        m.add_member(2, 2, 3, "s", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_restraint(3, True, True, True, False, False, False)
        m.add_member_udl(1, 0.0, -1000.0, 0.0)
        _static_compare(self, m)

    def test_default_path_is_identical_to_explicit_dense(self):
        m = MR._fixed_pinned(8)
        m.add_nodal_load(5, fy=1.0)
        a = solve_space_frame(m)
        b = solve_space_frame(m, solver="dense")
        self.assertEqual(a.displacements, b.displacements)
        self.assertEqual(a.reactions, b.reactions)
        self.assertEqual(a.member_end_actions, b.member_end_actions)

    def test_keep_tangent_is_the_same_matrix(self):
        m = MR._fixed_pinned(6)
        m.add_nodal_load(4, fy=1.0)
        a = solve_space_frame(m, keep_tangent=True)
        b = solve_space_frame(m, keep_tangent=True, solver="sparse")
        # مماس پراکنده به‌صورت سطرهای دیکشنری برگردانده می‌شود؛ برای مقایسه به متراکم تبدیل می‌شود
        n = len(a.tangent_free)
        dense_b = [[b.tangent_free[i].get(j, 0.0) for j in range(n)] for i in range(n)]
        self.assertEqual(len(a.tangent_free), len(b.tangent_free))
        worst = max(abs(a.tangent_free[i][j] - dense_b[i][j]) for i in range(n) for j in range(n))
        self.assertLess(worst, 1e-6 * max(abs(v) for row in a.tangent_free for v in row))


class SparseAssemblyTest(unittest.TestCase):

    def test_sparse_assembly_entries_equal_dense(self):
        m = MR._two_span_hinged(4, True)
        node_ids, Kd, Fd, cache_d, _ = assemble_space_frame_stiffness(m)
        node_ids_s, Ks, Fs, cache_s, _ = assemble_space_frame_stiffness(m, sparse=True)
        self.assertEqual(node_ids, node_ids_s)
        self.assertEqual(Fd, Fs)
        for i in range(len(Kd)):
            for j in range(len(Kd)):
                self.assertEqual(Kd[i][j], Ks[i].get(j, 0.0), msg=f"({i},{j})")


class SparseMechanismTest(unittest.TestCase):

    def test_unstable_model_reports_same_error_class(self):
        m = MR._fixed_pinned(4)
        m.add_nodal_load(3, fy=1.0)
        m.restraints = [r for r in m.restraints if r.node != 1]       # بدون تکیه‌گاه گیردار
        with self.assertRaises(SpaceMechanismError):
            solve_space_frame(m)
        with self.assertRaises(SpaceMechanismError):
            solve_space_frame(m, solver="sparse")

    def test_unknown_solver_name_is_rejected(self):
        m = MR._fixed_pinned(4)
        with self.assertRaises(ValueError):
            solve_space_frame(m, solver="cholesky-magic")


if __name__ == "__main__":
    unittest.main()
