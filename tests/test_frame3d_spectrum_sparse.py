"""تحلیل طیف پاسخ Frame3D با حل‌گر پراکنده (solver="sparse") در برابر مسیر متراکم (solver="dense").

مراجع:
    - مسیر متراکم موجود (پیش‌فرض) که پیش از این با مراجع تحلیلی اعتبارسنجی شده است.
    - مراجع تحلیلی تیر گیردار–مفصلی (پاسخ تک‌مودی بسته) از test_frame3d_spectrum_releases.
    - مدل‌های بدون فرکانس مضاعف (فاصلهٔ طیفی بررسی‌شده در خود تست) تا پاسخ به پایهٔ مودها وابسته نباشد.

نکته: در فرکانس‌های مضاعف، پاسخ تک‌مودی به انتخاب پایهٔ زیرفضای مضاعف وابسته است؛ مقایسهٔ دو مسیر
فقط روی مدل‌هایی انجام می‌شود که این فاصله را دارند.
"""

import math
import unittest

try:
    import tests.test_frame3d_modal_releases as MR
    import tests.test_frame3d_spectrum_releases as SR
except ImportError:  # اجرا با discover -s tests
    import test_frame3d_modal_releases as MR
    import test_frame3d_spectrum_releases as SR

from structpin.fem.frame3d_spectrum import ResponseSpectrum, solve_space_frame_spectrum
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError

FLAT = ResponseSpectrum((0.001, 100.0), (1.0, 1.0))
SHAPED = ResponseSpectrum((0.01, 0.2, 0.6, 2.0, 10.0), (0.4, 1.0, 1.4, 0.5, 0.2))


def _asymmetric_frame():
    """قاب سه‌بعدی نامتقارن (بدون فرکانس مضاعف مشهود): ستون و دو تیر با طول متفاوت."""
    m = SpaceModel("asym3d")
    m.add_material("s", 2.0e11, 0.3, 0.0, 7800.0)
    m.add_section("S", 0.01, 2.0e-7, 1.0e-7, 3.0e-7)
    m.add_node(1, 0.0, 0.0, 0.0)
    m.add_node(2, 0.0, 0.0, 3.0)
    m.add_node(3, 4.3, 0.0, 3.0)
    m.add_node(4, 0.0, 2.6, 3.0)
    m.add_node(5, 4.3, 2.6, 3.0)
    m.add_member(1, 1, 2, "s", "S")
    m.add_member(2, 2, 3, "s", "S")
    m.add_member(3, 2, 4, "s", "S")
    m.add_member(4, 3, 5, "s", "S")
    m.add_member(5, 4, 5, "s", "S")
    m.add_restraint(1, True, True, True, True, True, True)
    m.add_restraint(3, True, True, True, False, False, False)
    m.add_restraint(4, True, True, True, False, False, False)
    m.add_nodal_load(5, fx=2.0, fy=-1.0)
    return m


def _rel(a, b, scale):
    return abs(a - b) / max(scale, 1e-300)


def _compare(test, rd, rs, tol_u=1e-7, tol_m=1e-7):
    for d in rd.directions:
        xd, xs = rd.directions[d], rs.directions[d]
        for a, b in zip(xd.periods, xs.periods):
            test.assertLess(_rel(a, b, a), tol_m, msg=f"period {d}")
        for a, b in zip(xd.effective_mass, xs.effective_mass):
            test.assertLess(_rel(a, b, xd.total_mass), tol_m, msg=f"effective mass {d}")
        test.assertLess(_rel(xd.total_mass, xs.total_mass, xd.total_mass), 1e-9)
        scale_u = max(abs(v) for comps in xd.displacements.values() for v in comps) or 1.0
        worst_u = max(abs(a - b) for nid in xd.displacements
                      for a, b in zip(xd.displacements[nid], xs.displacements[nid]))
        test.assertLess(worst_u / scale_u, tol_u, msg=f"displacement {d}")
        scale_r = max(abs(v) for comps in xd.reactions.values() for v in comps) or 1.0
        worst_r = max(abs(a - b) for nid in xd.reactions for a, b in zip(xd.reactions[nid], xs.reactions[nid]))
        test.assertLess(worst_r / scale_r, tol_u, msg=f"reaction {d}")
        scale_e = max(abs(v) for pair in xd.member_end_actions.values() for end in pair for v in end) or 1.0
        worst_e = max(abs(a - b) for mid in xd.member_end_actions
                      for ea, eb in zip(xd.member_end_actions[mid], xs.member_end_actions[mid])
                      for a, b in zip(ea, eb))
        test.assertLess(worst_e / scale_e, tol_u, msg=f"end actions {d}")
    for key in ("displacements", "reactions"):
        scale = max(abs(v) for comps in rd.combined_srss[key].values() for v in comps) or 1.0
        worst = max(abs(a - b) for nid in rd.combined_srss[key]
                    for a, b in zip(rd.combined_srss[key][nid], rs.combined_srss[key][nid]))
        test.assertLess(worst / scale, tol_u, msg=f"combined {key}")


class SparseSpectrumParityTest(unittest.TestCase):

    def test_fixed_pinned_flat_spectrum_cqc(self):
        m = MR._fixed_pinned(8)
        m.add_nodal_load(5, fy=1.0)
        rd = solve_space_frame_spectrum(m, FLAT, directions=("Y",), n_modes=3, allow_releases=True)
        rs = solve_space_frame_spectrum(m, FLAT, directions=("Y",), n_modes=3, solver="sparse",
                                        allow_releases=True)
        _compare(self, rd, rs)

    def test_two_span_hinged_release_model_shaped_spectrum_srss(self):
        m = MR._two_span_hinged(4, True)
        rd = solve_space_frame_spectrum(m, SHAPED, directions=("Y",), n_modes=3, method="SRSS",
                                        allow_releases=True)
        rs = solve_space_frame_spectrum(m, SHAPED, directions=("Y",), n_modes=3, method="SRSS",
                                        allow_releases=True, solver="sparse")
        _compare(self, rd, rs)

    def test_asymmetric_3d_frame_three_directions(self):
        m = _asymmetric_frame()
        rd = solve_space_frame_spectrum(m, SHAPED, directions=("X", "Y", "Z"), n_modes=5)
        rs = solve_space_frame_spectrum(m, SHAPED, directions=("X", "Y", "Z"), n_modes=5, solver="sparse")
        _compare(self, rd, rs, tol_u=1e-7)

    def test_sparse_mode_frequencies_are_not_near_degenerate_in_test_models(self):
        """فاصلهٔ نسبی مودهای انتخاب‌شده را بررسی می‌کند؛ اگر مضاعف باشند، مقایسه معتبر نیست."""
        rd = solve_space_frame_spectrum(_asymmetric_frame(), SHAPED, directions=("X",), n_modes=5)
        w = rd.directions["X"].omega
        gaps = [abs(w[k + 1] / w[k] - 1.0) for k in range(len(w) - 1)]
        self.assertGreater(min(gaps), 1e-3)


class SparseSpectrumAnalyticTest(unittest.TestCase):

    def test_fixed_pinned_single_mode_response_matches_closed_form_sparse(self):
        omega, gamma, phi = SR._fp_mode()
        m = MR._fixed_pinned(16)
        r = solve_space_frame_spectrum(m, FLAT, directions=("Y",), n_modes=1, solver="sparse",
                                       allow_releases=True)
        for k in (4, 8, 12):
            x = SR.L * k / 16
            ex = abs(gamma * phi(x) / omega ** 2)
            fe = abs(r.directions["Y"].displacements[k + 1][1])
            self.assertLess(abs(fe - ex), 1e-2 * ex, msg=f"node {k + 1}")


class SparseSpectrumOptionTest(unittest.TestCase):

    def test_default_is_dense_and_identical_to_explicit_dense(self):
        m = MR._fixed_pinned(6)
        m.add_nodal_load(4, fy=1.0)
        a = solve_space_frame_spectrum(m, FLAT, directions=("Y",), n_modes=2, allow_releases=True)
        b = solve_space_frame_spectrum(m, FLAT, directions=("Y",), n_modes=2, solver="dense",
                                       allow_releases=True)
        self.assertEqual(a.directions["Y"].displacements, b.directions["Y"].displacements)
        self.assertEqual(a.combined_srss, b.combined_srss)

    def test_unknown_solver_rejected(self):
        with self.assertRaises(ValueError):
            solve_space_frame_spectrum(MR._fixed_pinned(4), FLAT, directions=("Y",), n_modes=2, solver="x")

    def test_sparse_requires_finite_n_modes(self):
        with self.assertRaises(ValueError):
            solve_space_frame_spectrum(MR._fixed_pinned(4), FLAT, directions=("Y",), n_modes=None,
                                       solver="sparse")

    def test_release_still_rejected_without_flag_in_sparse_path(self):
        with self.assertRaises(ModelError) as ctx:
            solve_space_frame_spectrum(MR._two_span_hinged(4, True), FLAT, directions=("Y",), n_modes=2,
                                       solver="sparse")
        self.assertIn("End Release", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
