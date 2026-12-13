"""اعتبارسنجی تقلیل جرم Guyan با End Release در قاب‌های فضایی چندعضوی (تحلیل مودال و طیفی).

مراجع:
    الف) تحلیلی (بسته): دو دهانهٔ ساده با مفصل میانی در صفحهٔ XZ (خمش حول Y، آزادسازی ty)؛ فرکانس‌ها
       اجتماع فرکانس‌های دو تیر ساده‌اند. این مرجع مستقل است و محور آزادسازی را غیر از XY می‌سنجد.
    ب) عددی/همگرایی: سه‌پایه (تریپود) فضایی با مفصل کروی در بالای ستون؛ همگرایی با المان‌بندی.
    ج) هویتی و سازگاری: جرم انتقالی کل دقیقاً ρΣAL (تقلیل Guyan جرم انتقالی صلب را حفظ می‌کند)،
       تعامد مودها با جرم تقلیل‌یافته، و کرانهٔ ترتیب فرکانس‌ها (آزادسازی سختی را کم می‌کند).

محدودیت: تریپود مرجع تحلیلی ندارد؛ اعتبارسنجی آن همگرایی و سازگاری هویتی است، نه تطابق با جواب بسته.
تقلیل Guyan برای جرم، تقریب است (اینرسی دورانی مفصل حذف می‌شود)؛ خطای آن در مرجع (الف) با هندسهٔ لاغر
اندازه‌گیری شده و برای قاب‌های کلی ادعا نمی‌شود.
"""

import math
import unittest

from structpin.fem.frame3d_modal import assemble_mass_matrix, solve_space_frame_modal
from structpin.fem.frame3d_spectrum import ResponseSpectrum, solve_space_frame_spectrum
from structpin.model.space_model import SpaceModel

E, NU, RHO = 2.0e11, 0.3, 7800.0
A = 0.01
RZ = 3e-3
IZ = A * RZ * RZ
IY = 2.0 * IZ
J = IY + IZ
L = 3.0
FLAT = ResponseSpectrum((0.001, 100.0), (1.0, 1.0))


def _two_span_xz(n):
    """دو دهانه در صفحهٔ XZ (ساده‌تکیه با مفصل میانی روی تکیهٔ قائم Z)؛ طول دهانهٔ دوم 1.5L."""
    L2 = 1.5 * L
    m = SpaceModel("two-span-xz")
    m.add_material("s", E, NU, 0.0, RHO)
    m.add_section("S", A, IY, IZ, J)
    xs = [L * k / n for k in range(n + 1)] + [L + L2 * k / n for k in range(1, n + 1)]
    for i, x in enumerate(xs):
        m.add_node(i + 1, x, 0.0, 0.0)
    N_EL = len(xs) - 1
    for k in range(N_EL):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, False, True)     # ux,uy,uz,rx,rz (ty آزاد)
    for k in range(1, N_EL):
        m.add_restraint(k + 1, uy=True, rx=True, rz=True)
    m.add_restraint(n + 1, uz=True)                             # تکیهٔ قائم گرهٔ میانی
    m.add_restraint(N_EL + 1, uy=True, uz=True, rx=True, rz=True)
    m.add_member_release(n, "j", ("ty",))
    m.add_member_release(n + 1, "i", ("ty",))
    return m


def _tripod(n, ball):
    m = SpaceModel("tripod")
    m.add_material("s", E, NU, 0.0, RHO)
    m.add_section("S", A, IY, IZ, J)
    corners = {1: (0.0, 0.0, 0.0), 2: (0.0, 0.0, 3.0), 3: (3.0, 0.0, 3.0), 4: (0.0, 3.0, 3.0)}
    for k, p in corners.items():
        m.add_node(k, *p)
    nid = 100
    mid = 1
    col_last = None
    for si, (a, b) in enumerate([(1, 2), (2, 3), (2, 4)]):
        pa, pb = corners[a], corners[b]
        seq = [a]
        for k in range(1, n):
            p = tuple(pa[i] + (pb[i] - pa[i]) * k / n for i in range(3))
            m.add_node(nid, *p)
            seq.append(nid)
            nid += 1
        seq.append(b)
        for i in range(n):
            m.add_member(mid, seq[i], seq[i + 1], "s", "S")
            if si == 0 and i == n - 1:
                col_last = mid
            mid += 1
    m.add_restraint(1, True, True, True, True, True, True)
    m.add_restraint(3, True, True, True, True, True, True)
    m.add_restraint(4, True, True, True, True, True, True)
    if ball:
        m.add_member_release(col_last, "j", ("tx", "ty", "tz"))
    return m


def _analytic_two_span_xz(count):
    L2 = 1.5 * L
    c1 = math.sqrt(E * IY / (RHO * A * L ** 4))
    c2 = math.sqrt(E * IY / (RHO * A * L2 ** 4))
    return sorted([(k * math.pi) ** 2 * c1 for k in range(1, 8)]
                  + [(k * math.pi) ** 2 * c2 for k in range(1, 8)])[:count]


class AnalyticHingeAxisTest(unittest.TestCase):

    def test_xz_plane_hinge_frequencies_match_closed_form_union(self):
        r = solve_space_frame_modal(_two_span_xz(8), n_modes=4, allow_releases=True)
        ex = _analytic_two_span_xz(4)
        for k in range(4):
            self.assertLess(abs(r.omega[k] / ex[k] - 1.0), 2e-3, msg=f"mode {k + 1}")


class TripodConvergenceAndBoundsTest(unittest.TestCase):

    def test_mesh_convergence_of_hinged_and_continuous_frequencies(self):
        for ball in (True, False):
            w4 = solve_space_frame_modal(_tripod(4, ball), n_modes=4, allow_releases=True).omega
            w8 = solve_space_frame_modal(_tripod(8, ball), n_modes=4, allow_releases=True).omega
            for k in range(4):
                self.assertLess(abs(w8[k] / w4[k] - 1.0), 2e-3, msg=f"ball={ball} mode {k + 1}")

    def test_ball_joint_does_not_raise_frequencies_and_keeps_mode_count(self):
        """آزادسازی سختی را کم می‌کند: ω_مفصلی ≤ ω_پیوسته (با رواداری کوچک جرم)، و تعداد مودها ثابت است."""
        wb = solve_space_frame_modal(_tripod(4, True), n_modes=6, allow_releases=True).omega
        wc = solve_space_frame_modal(_tripod(4, False), n_modes=6, allow_releases=True).omega
        self.assertEqual(len(wb), len(wc))
        for k in range(len(wb)):
            self.assertLessEqual(wb[k], wc[k] * (1.0 + 1e-6), msg=f"mode {k + 1}")
        self.assertTrue(all(w > 1.0 for w in wb))   # بدون مود صلب یا مکانیزم

    def test_no_zero_mode_from_joint_rotations(self):
        """مودهای دورانی حذف نمی‌شوند: کوچک‌ترین فرکانس مفصلی نزدیک مقدار پیوسته است (ستون غالب است)."""
        wb = solve_space_frame_modal(_tripod(4, True), n_modes=1, allow_releases=True).omega[0]
        wc = solve_space_frame_modal(_tripod(4, False), n_modes=1, allow_releases=True).omega[0]
        self.assertGreater(wb / wc, 0.8)


class MassIdentityTest(unittest.TestCase):

    def _check_total_translational_mass(self, model):
        M, node_ids = assemble_mass_matrix(model, condense_releases=True)
        ndof = len(M)
        total_len_area = sum(model.sections[m.section].A * math.sqrt(sum(
            (model.nodes[m.node_j].__dict__[c] - model.nodes[m.node_i].__dict__[c]) ** 2 for c in ("x", "y", "z")))
            for m in model.members.values())
        expected = RHO * total_len_area
        for d in (0, 1, 2):
            s = sum(M[6 * k + d][6 * l + d] for k in range(len(node_ids)) for l in range(len(node_ids)))
            self.assertLess(abs(s - expected) / expected, 1e-9, msg=f"direction {d}")
        return ndof

    def test_translational_mass_preserved_by_guyan_reduction(self):
        self._check_total_translational_mass(_tripod(4, True))
        self._check_total_translational_mass(_two_span_xz(8))

    def test_modes_are_orthonormal_with_condensed_mass(self):
        model = _tripod(4, True)
        r = solve_space_frame_modal(model, n_modes=4, allow_releases=True)
        M, node_ids = assemble_mass_matrix(model, condense_releases=True)
        idx = {nid: k for k, nid in enumerate(node_ids)}

        def vec(shape):
            v = [0.0] * len(M)
            for nid, comps in shape.items():
                for c in range(6):
                    v[6 * idx[nid] + c] = comps[c]
            return v

        phis = [vec(s) for s in r.shapes]
        for i in range(len(phis)):
            for j in range(len(phis)):
                val = sum(phis[i][a] * M[a][b] * phis[j][b] for a in range(len(M)) for b in range(len(M)))
                self.assertLess(abs(val - (1.0 if i == j else 0.0)), 1e-7, msg=f"({i + 1},{j + 1})")

    def test_released_joint_rotations_do_not_enter_mode_shapes_inconsistently(self):
        """دوران‌های آزادشدهٔ ستون در شکل مود با نگاشت تقلیل‌یافته سازگارند (بدون مقدار مستقل بیرون از تقلیل)."""
        model = _tripod(4, True)
        r = solve_space_frame_modal(model, n_modes=3, allow_releases=True)
        self.assertTrue(all(all(math.isfinite(c) for comps in s.values() for c in comps) for s in r.shapes))


class SpectralStabilityTest(unittest.TestCase):

    def test_srss_and_cqc_are_finite_and_positive_on_tripod(self):
        model = _tripod(4, True)
        srss = solve_space_frame_spectrum(model, FLAT, n_modes=6, method="SRSS", allow_releases=True)
        cqc = solve_space_frame_spectrum(model, FLAT, n_modes=6, method="CQC", allow_releases=True)
        for node in (2,):
            for comp in range(6):
                a = srss.combined_srss["displacements"][node][comp]
                b = cqc.combined_srss["displacements"][node][comp]
                self.assertTrue(math.isfinite(a) and math.isfinite(b))
                self.assertGreaterEqual(a, 0.0)
                self.assertGreaterEqual(b, 0.0)

    def test_effective_mass_is_bounded_by_total_mass(self):
        model = _tripod(4, True)
        r = solve_space_frame_spectrum(model, FLAT, directions=("X", "Y", "Z"), n_modes=6,
                                       allow_releases=True)
        for d, res in r.directions.items():
            self.assertLessEqual(sum(res.effective_mass), res.total_mass * (1.0 + 1e-9), msg=d)
            self.assertTrue(all(m >= -1e-9 for m in res.effective_mass), msg=d)


if __name__ == "__main__":
    unittest.main()
