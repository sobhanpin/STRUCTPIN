"""مسیر مودال پراکنده (solver="sparse") در مقابل مسیر متراکم مرجع (solver="dense").

مرجع‌ها:
    - مسیر متراکم موجود (solver="dense"، بدون تغییر) برای فرکانس‌ها، شکل‌مودها و جرم مؤثر.
    - جواب‌های تحلیلی تیر گیردار–مفصلی و دو دهانهٔ مفصل‌دار (روابط بسته).
    - باقی‌مانده K φ − ω² M φ و تعامد جرمی با ماتریس‌های متراکم مونتاژشده (مستقل از حل‌گر پراکنده).
"""

import math
import unittest

try:
    import tests.test_frame3d_modal_releases as MR
    import tests.test_frame3d_guyan_validation as GV
except ImportError:  # اجرا با discover -s tests
    import test_frame3d_modal_releases as MR
    import test_frame3d_guyan_validation as GV

from structpin.fem.frame3d import SpaceMechanismError, assemble_space_frame_stiffness
from structpin.fem.frame3d_modal import assemble_mass_matrix, solve_space_frame_modal
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError


def _vec(shape, node_ids):
    v = []
    for nid in node_ids:
        v.extend(shape[nid])
    return v


def _building(nx, ny, nz, bay=4.0, h=3.2):
    m = SpaceModel("bldg")
    m.add_material("c", 3e10, 0.2, 1e-5, 2400.0)
    m.add_section("S", 0.09, 6.75e-4, 6.75e-4, 1.1e-3)
    nid = lambda i, j, k: 1 + i + (nx + 1) * (j + (ny + 1) * k)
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
    return m


def _groups(omega, rel=1e-6):
    """اندیس‌های مودهای هم‌فرکانس (ω‌های نزدیک به هم در بازهٔ نسبی rel)."""
    groups = [[0]]
    for k in range(1, len(omega)):
        if abs(omega[k] / omega[groups[-1][-1]] - 1.0) <= rel:
            groups[-1].append(k)
        else:
            groups.append([k])
    return groups


def _mdot(M, a, b):
    return sum(a[i] * sum(M[i][j] * b[j] for j in range(len(b))) for i in range(len(a)))


def _align(a, b):
    """علامت b را با a هم‌راستا می‌کند (شکل مود علامت‌مستقل است)."""
    big = max(range(len(a)), key=lambda r: abs(a[r]))
    return b if (a[big] * b[big]) >= 0.0 else [-x for x in b]


class SparseModalParityTest(unittest.TestCase):

    def _compare(self, model, n_modes, allow_releases=False):
        d = solve_space_frame_modal(model, n_modes=n_modes, allow_releases=allow_releases)
        s = solve_space_frame_modal(model, n_modes=n_modes, allow_releases=allow_releases, solver="sparse")
        self.assertEqual(len(d.omega), len(s.omega))
        for k in range(len(d.omega)):
            self.assertLess(abs(s.omega[k] / d.omega[k] - 1.0), 1e-8, msg=f"mode {k + 1}")
        node_ids = sorted(model.nodes)
        M, _ = assemble_mass_matrix(model, condense_releases=allow_releases and bool(
            any(v for v in model.member_release_totals().values())))
        for group in _groups(d.omega):
            dvecs = [_vec(d.shapes[k], node_ids) for k in group]
            for k in group:
                v = _vec(s.shapes[k], node_ids)
                # بردار پراکنده باید در زیرفضای مودهای همان گروه باشد (هم‌فرکانس‌ها دوران دلخواه دارند)
                proj = sum(_mdot(M, dv, v) ** 2 for dv in dvecs)
                self.assertLess(abs(proj - 1.0), 1e-7, msg=f"subspace of mode {k + 1}")
        return d, s

    def test_fixed_pinned_model(self):
        self._compare(MR._fixed_pinned(8), 4, allow_releases=True)

    def test_two_span_hinged_model(self):
        self._compare(MR._two_span_hinged(6, True), 4, allow_releases=True)

    def test_two_span_continuous_model(self):
        self._compare(MR._two_span_hinged(6, False), 3, allow_releases=True)

    def test_tripod_with_ball_joint(self):
        self._compare(GV._tripod(4, True), 4, allow_releases=True)

    def test_tripod_continuous(self):
        self._compare(GV._tripod(4, False), 4)

    def test_small_building_frame(self):
        self._compare(_building(2, 2, 3), 6)


class SparseModalIntegrityTest(unittest.TestCase):

    def test_mass_orthonormality_and_residual_of_sparse_modes(self):
        model = GV._tripod(4, True)
        s = solve_space_frame_modal(model, n_modes=4, allow_releases=True, solver="sparse")
        node_ids = sorted(model.nodes)
        M, _ = assemble_mass_matrix(model, condense_releases=True)
        _nid, K, _F, _c, _ax = assemble_space_frame_stiffness(model)
        vecs = [_vec(sh, node_ids) for sh in s.shapes]
        n = len(M)
        # DOFهای مقیّد: واکنش دارند و خارج از معادلهٔ ویژه‌اند؛ باقی‌مانده فقط روی DOFهای آزاد
        ids = list(node_ids)
        restrained = set()
        for r_ in model.restraints:
            b = 6 * ids.index(r_.node)
            for c, flag in enumerate((r_.ux, r_.uy, r_.uz, r_.rx, r_.ry, r_.rz)):
                if flag:
                    restrained.add(b + c)
        free = [d for d in range(n) if d not in restrained and (K[d][d] > 0.0 or M[d][d] > 0.0)]

        def mv(A, x, rows):
            return [sum(A[i][j] * x[j] for j in range(n) if x[j] != 0.0) for i in rows]

        for i, vi in enumerate(vecs):
            Mvi = mv(M, vi, range(n))
            for j, vj in enumerate(vecs):
                val = sum(a * b for a, b in zip(vj, Mvi))
                self.assertLess(abs(val - (1.0 if i == j else 0.0)), 1e-8, msg=f"M({i + 1},{j + 1})")
            Kvi = mv(K, vi, free)
            Mvf = mv(M, vi, free)
            lam = s.omega[i] ** 2
            resid = max(abs(Kvi[k] - lam * Mvf[k]) for k in range(len(free)))
            scale = max(max(abs(a) for a in Kvi), lam * max(abs(a) for a in Mvf))
            self.assertLess(resid / scale, 1e-6, msg=f"mode {i + 1}")

    def test_effective_mass_matches_dense_and_is_bounded(self):
        model = _building(2, 2, 3)
        d = solve_space_frame_modal(model, n_modes=6)
        s = solve_space_frame_modal(model, n_modes=6, solver="sparse")
        node_ids = sorted(model.nodes)
        M, _ = assemble_mass_matrix(model)
        r = []
        for nid in node_ids:
            r.extend([1.0, 0.0, 0.0, 0.0, 0.0, 0.0])
        total = sum(r[i] * M[i][j] * r[j] for i in range(len(r)) for j in range(len(r)))
        Mr = [sum(M[i][j] * r[j] for j in range(len(r))) for i in range(len(r))]  # M·r
        meff_d = []
        meff_s = []
        for k in range(6):
            gd = sum(a * b for a, b in zip(_vec(d.shapes[k], node_ids), Mr))   # Γ = φᵀ M r
            gs = sum(a * b for a, b in zip(_vec(s.shapes[k], node_ids), Mr))
            meff_d.append(gd * gd)
            meff_s.append(gs * gs)
        for group in _groups(d.omega[:6]):
            gd = sum(meff_d[k] for k in group)
            gs = sum(meff_s[k] for k in group)
            self.assertLess(abs(gs - gd), 1e-8 * max(total, 1.0), msg=f"group {[k + 1 for k in group]}")
        self.assertLessEqual(sum(meff_s), total * (1.0 + 1e-9))


class SparseModalContractTest(unittest.TestCase):

    def test_default_dense_path_identical_to_explicit_dense(self):
        m = MR._fixed_pinned(6)
        a = solve_space_frame_modal(m, n_modes=3, allow_releases=True)
        b = solve_space_frame_modal(m, n_modes=3, allow_releases=True, solver="dense")
        self.assertEqual(a.omega, b.omega)
        self.assertEqual(a.shapes, b.shapes)

    def test_sparse_requires_finite_n_modes(self):
        with self.assertRaises(ValueError):
            solve_space_frame_modal(MR._fixed_pinned(4), solver="sparse")

    def test_unknown_solver_rejected(self):
        with self.assertRaises(ValueError):
            solve_space_frame_modal(MR._fixed_pinned(4), n_modes=2, solver="magic")

    def test_releases_still_rejected_without_flag_in_sparse_path(self):
        with self.assertRaises(ModelError):
            solve_space_frame_modal(MR._fixed_pinned(4), n_modes=2, solver="sparse")

    def test_unstable_model_reports_mechanism(self):
        m = MR._fixed_pinned(4)
        m.restraints = [r for r in m.restraints if r.node != 1]
        with self.assertRaises(SpaceMechanismError):
            solve_space_frame_modal(m, n_modes=2, allow_releases=True, solver="sparse")


class SparseModalAnalyticTest(unittest.TestCase):

    def test_fixed_pinned_first_frequency_matches_closed_form(self):
        s = solve_space_frame_modal(MR._fixed_pinned(16), n_modes=2, allow_releases=True, solver="sparse")
        self.assertLess(abs(s.omega[0] / MR.W_FP - 1.0), 1e-3)

    def test_hinged_two_span_frequencies_match_closed_form_union(self):
        s = solve_space_frame_modal(MR._two_span_hinged(8, True), n_modes=4, allow_releases=True,
                                    solver="sparse")
        ex = TwoSpanSpectrumFrequencies.union(4)
        for k in range(4):
            self.assertLess(abs(s.omega[k] / ex[k] - 1.0), 2e-3, msg=f"mode {k + 1}")


class TwoSpanSpectrumFrequencies:
    """فرکانس‌های تحلیلی دو دهانهٔ ساده با طول‌های L و 1.5L (مرجع مستقل)."""

    @staticmethod
    def union(count):
        L = MR.L
        L2 = 1.5 * L
        ei = MR.E * MR.IZ
        c1 = math.sqrt(ei / (MR.RHO * MR.A * L ** 4))
        c2 = math.sqrt(ei / (MR.RHO * MR.A * L2 ** 4))
        return sorted([(k * math.pi) ** 2 * c1 for k in range(1, 8)]
                      + [(k * math.pi) ** 2 * c2 for k in range(1, 8)])[:count]


if __name__ == "__main__":
    unittest.main()
