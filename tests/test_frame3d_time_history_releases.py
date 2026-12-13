"""تحلیل تاریخچهٔ زمانی Frame3D با End Release (opt-in، allow_releases=True).

مراجع مستقل:
    دو دهانهٔ ساده با مفصل میانی و تکیهٔ قائم در گرهٔ میانی (مدل MR._two_span_hinged) از نظر دینامیکی به
    دو تیر ساده جدا تبدیل می‌شود. هر دهانه پاسخ تحریک پایهٔ خودش را دارد: جمع مودی Duhamel با مودهای
    تحلیلی تیر ساده (φₙ = √(2/ρAL)·sin(nπx/L)، ωₙ = (nπ)²√(EI/ρAL⁴)، Γₙ = ∫ρA φₙ dx). واکنش تکیهٔ
    انتهایی دهانهٔ اول برابر برش پایهٔ تحلیلی V(0) = EI·Σ qₙ φₙ‴(0) است.

محدودیت‌های اعتبارسنجی:
    - مرجع با ۱۲ مود در هر دهانه ساخته شده است؛ مؤلفهٔ برش به مودهای بالاتر حساس‌تر است و خطای
      کوتاه‌سازی آن در آستانه‌ها لحاظ شده است.
    - شتاب نسبی با خطای مدل گسسته و Guyan بزرگ‌تر از جابه‌جایی است (در آستانهٔ شتاب لحاظ شده است).
    - Guyan برای جرم تقریب است؛ اعتبارسنجی فقط برای تحریک کم‌فرکانس (پالس نیم‌ثانیه) انجام شده است.
"""

import math
import unittest

import tests.test_frame3d_modal_releases as MR
from structpin.fem.frame3d import assemble_space_frame_stiffness
from structpin.fem.frame3d_modal import assemble_mass_matrix
from structpin.fem.frame3d_section_forces import section_forces
from structpin.fem.frame3d_time_history import GroundMotion, solve_space_frame_time_history
from structpin.model.structural_model import ModelError

E, RHO, A = MR.E, MR.RHO, MR.A
EI = E * MR.IZ
L = MR.L
L2 = 1.5 * L
T_P = 0.5
N_MODES = 12
DT = 0.001
DURATION = 1.2


def _acc(t):
    return math.sin(math.pi * t / T_P) ** 2 if 0.0 <= t <= T_P else 0.0


def _span_modes(length):
    out = []
    for n in range(1, N_MODES + 1):
        w = (n * math.pi) ** 2 * math.sqrt(EI / (RHO * A * length ** 4))
        norm = math.sqrt(2.0 / (RHO * A * length))
        gamma = RHO * A * norm * length * (1.0 - math.cos(n * math.pi)) / (n * math.pi)
        out.append((w, gamma, norm, n))
    return out


_MODES = {"s1": _span_modes(L), "s2": _span_modes(L2)}
_LENGTH = {"s1": L, "s2": L2}


def _analytic_modal(t, Q=600):
    """q, q̇, q̈ برای هر دهانه در زمان t (انتگرال Duhamel ذوزنقه‌ای)."""
    out = {}
    for name in ("s1", "s2"):
        qs, qd, qdd = [], [], []
        for w, g, _nm, _n in _MODES[name]:
            h = t / Q if t > 0 else 0.0
            I = J = 0.0
            for q in range(Q + 1):
                tau = q * h
                wt = 0.5 if q in (0, Q) else 1.0
                I += wt * _acc(tau) * math.sin(w * (t - tau)) * h
                J += wt * _acc(tau) * math.cos(w * (t - tau)) * h
            q_ = -(g / w) * I
            qs.append(q_)
            qd.append(-g * J)
            qdd.append(-w * w * q_ - g * _acc(t))
        out[name] = (qs, qd, qdd)
    return out


def _field(modal, name, x):
    qs, qd, qdd = modal[name]
    length = _LENGTH[name]
    modes = _MODES[name]
    u = sum(nm * math.sin(n * math.pi * x / length) * q for (w, g, nm, n), q in zip(modes, qs))
    v = sum(nm * math.sin(n * math.pi * x / length) * q for (w, g, nm, n), q in zip(modes, qd))
    a = sum(nm * math.sin(n * math.pi * x / length) * q for (w, g, nm, n), q in zip(modes, qdd))
    return u, v, a


def _base_shear_analytic(modal):
    qs = modal["s1"][0]
    return EI * sum(nm * (-(n * math.pi / L) ** 3) * q for (w, g, nm, n), q in zip(_MODES["s1"], qs))


def _record(dt, duration=DURATION):
    steps = int(round(duration / dt)) + 1
    return tuple(_acc(k * dt) for k in range(steps))


def _run(dt=DT, allow=True):
    return solve_space_frame_time_history(
        MR._two_span_hinged(8, True), GroundMotion(dt, {"Y": _record(dt)}),
        damping=0.0, allow_releases=allow)


def _node_position(node):
    """(دهانه، x) برای گرهٔ مدل دو دهانه (گره‌های ۱..۹ دهانهٔ اول، ۱۰..۱۷ دهانهٔ دوم)."""
    if node <= 9:
        return "s1", L * (node - 1) / 8
    return "s2", (node - 9) * L2 / 8


class DefaultBehaviourTest(unittest.TestCase):

    def test_release_model_is_still_rejected_by_default(self):
        with self.assertRaises(ModelError) as ctx:
            solve_space_frame_time_history(MR._two_span_hinged(8, True),
                                           GroundMotion(0.002, {"Y": (0.0, 0.0, 0.0)}))
        self.assertIn("End Release", str(ctx.exception))

    def test_static_loads_still_rejected_with_release_flag(self):
        m = MR._two_span_hinged(4, True)
        m.add_nodal_load(3, fy=1.0)
        with self.assertRaises(ModelError):
            solve_space_frame_time_history(m, GroundMotion(0.002, {"Y": (0.0, 0.0)}), allow_releases=True)

    def test_model_without_release_gives_identical_results_with_and_without_flag(self):
        rec = _record(0.002, 0.4)
        a = solve_space_frame_time_history(MR._two_span_hinged(4, False), GroundMotion(0.002, {"Y": rec}),
                                           damping=0.05)
        b = solve_space_frame_time_history(MR._two_span_hinged(4, False), GroundMotion(0.002, {"Y": rec}),
                                           damping=0.05, allow_releases=True)
        self.assertEqual(a.displacements, b.displacements)
        self.assertEqual(a.velocities, b.velocities)
        self.assertEqual(a.accelerations, b.accelerations)
        self.assertEqual(a.reactions, b.reactions)
        self.assertEqual(a.member_end_forces, b.member_end_forces)
        self.assertEqual(a.damping_omega, b.damping_omega)


class TwoSpanTransientOracleTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.res = _run()
        cls.steps = len(cls.res.t)
        cls.sample = list(range(0, cls.steps, 40))
        cls.modal = {k: _analytic_modal(cls.res.t[k]) for k in cls.sample}

    def _errors(self, key):
        worst = scale = 0.0
        for k in self.sample:
            modal = self.modal[k]
            for node in (2, 5, 8, 11, 14, 17):
                name, x = _node_position(node)
                u, v, a = _field(modal, name, x)
                fe = {"u": self.res.displacements[node][k][1],
                      "v": self.res.velocities[node][k][1],
                      "a": self.res.accelerations[node][k][1]}[key]
                ex = {"u": u, "v": v, "a": a}[key]
                worst = max(worst, abs(fe - ex))
                scale = max(scale, abs(ex))
        return worst / scale

    def test_displacement_matches_modal_reference(self):
        self.assertLess(self._errors("u"), 3e-4)

    def test_velocity_matches_modal_reference(self):
        self.assertLess(self._errors("v"), 3e-4)

    def test_acceleration_matches_modal_reference(self):
        self.assertLess(self._errors("a"), 1e-2)

    def test_base_reaction_matches_analytic_base_shear(self):
        worst = scale = 0.0
        for k in self.sample:
            ex = _base_shear_analytic(self.modal[k])
            fe = self.res.reactions[1][k][1]
            worst = max(worst, abs(fe - ex))
            scale = max(scale, abs(ex))
        self.assertLess(worst / scale, 5e-2)

    def test_hinge_end_moments_are_zero(self):
        # آزادسازی لنگر حول tz (Mz، ایندکس ۵) و ty (My، ایندکس ۴) در انتهای مفصل‌دار صفر است
        for mid, end in ((8, "j"), (9, "i")):
            rows = self.res.member_end_forces[mid][end]
            peak_mz = max(abs(row[5]) for row in rows)
            peak_my = max(abs(row[4]) for row in rows)
            scale = max(abs(row[1]) for row in self.res.member_end_forces[9]["i"]) * 1.0
            self.assertLess(peak_mz, 1e-9 * max(scale, 1.0))
            self.assertLess(peak_my, 1e-9 * max(scale, 1.0))

    def test_hinge_node_rotation_is_reported_as_zero_not_as_physical_response(self):
        """DOF دوران گرهٔ میانی (rz) بدون سختی و جرم است؛ گزارش آن صفر و بدون واکنش است."""
        self.assertTrue(all(row[5] == 0.0 for row in self.res.displacements[9]))
        self.assertTrue(all(row[5] == 0.0 for row in self.res.velocities[9]))
        self.assertTrue(all(row[5] == 0.0 for row in self.res.accelerations[9]))


class TemporalConvergenceTest(unittest.TestCase):

    def test_self_convergence_with_three_time_steps(self):
        """سه dt (۰٫۰۰۲، ۰٫۰۰۱، ۰٫۰۰۰۵): اختلاف جواب‌های متوالی باید با ریزترشدن dt کاهش یابد."""
        r2 = _run(0.002)
        r1 = _run(0.001)
        r05 = _run(0.0005)

        def diff(ra, rb, step_a, step_b):
            worst = 0.0
            scale = 0.0
            for node in (5, 8, 14):
                for ka in range(0, 600, 20):
                    kb = int(round(ka * step_a / step_b))
                    fa = ra.displacements[node][ka][1]
                    fb = rb.displacements[node][kb][1]
                    worst = max(worst, abs(fa - fb))
                    scale = max(scale, abs(fa))
            return worst / scale

        d_coarse = diff(r2, r1, 0.002, 0.001)
        d_fine = diff(r1, r05, 0.001, 0.0005)
        self.assertLess(d_fine, d_coarse)


class DynamicEquilibriumTest(unittest.TestCase):

    def test_equilibrium_on_active_free_dofs(self):
        """M a_abs + C v + K u = 0 در DOFهای آزاد فعال (K و M کاهش‌یافته، C از ضرایب Rayleigh)."""
        model = MR._two_span_hinged(8, True)
        res = solve_space_frame_time_history(model, GroundMotion(DT, {"Y": _record(DT, 0.4)}),
                                             damping=0.05, allow_releases=True)
        _nid, K, _F, _cache, _ax = assemble_space_frame_stiffness(model)
        M, node_ids = assemble_mass_matrix(model, condense_releases=True)
        ndof = len(M)
        pos = {nid: k for k, nid in enumerate(node_ids)}
        restrained = set()
        for nid in node_ids:
            for c, flag in enumerate(_restraint_flags(model, nid)):
                if flag:
                    restrained.add(6 * pos[nid] + c)
        active = [d for d in range(ndof) if d not in restrained and (K[d][d] > 0.0 or M[d][d] > 0.0)]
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
            for d in active:
                Ma = sum(M[d][j] * a[j] for j in range(ndof))
                Kv = sum(K[d][j] * v[j] for j in range(ndof))
                Mv = sum(M[d][j] * v[j] for j in range(ndof))
                Ku = sum(K[d][j] * u[j] for j in range(ndof))
                resid = Ma + alpha * Mv + beta * Kv + Ku
                worst = max(worst, abs(resid))
                scale = max(scale, abs(Ma), abs(Ku))
        self.assertLess(worst, 1e-6 * max(scale, 1.0))


def _restraint_flags(model, nid):
    flags = [False] * 6
    for r in model.restraints:
        if r.node == nid:
            for c, name in enumerate(("ux", "uy", "uz", "rx", "ry", "rz")):
                if getattr(r, name, False):
                    flags[c] = True
    return flags


class SectionForceGuardTest(unittest.TestCase):

    def test_section_forces_rejected_for_released_member(self):
        model = MR._two_span_hinged(4, True)
        res = solve_space_frame_time_history(model, GroundMotion(0.002, {"Y": _record(0.002, 0.2)}),
                                             damping=0.0, allow_releases=True)
        with self.assertRaises(ModelError):
            section_forces(res, model, 4, (0.5,))           # عضو با آزادسازی
        with self.assertRaises(ModelError):
            section_forces(res, model, 5, (0.5,))           # عضو دوم با آزادسازی

    def test_section_positions_with_release_rejected_explicitly(self):
        model = MR._two_span_hinged(4, True)
        with self.assertRaises(ModelError):
            solve_space_frame_time_history(model, GroundMotion(0.002, {"Y": _record(0.002, 0.2)}),
                                           damping=0.0, allow_releases=True, section_positions=(0.5,))


class InvalidInputTest(unittest.TestCase):

    def test_invalid_damping_still_rejected_with_release_flag(self):
        with self.assertRaises(ValueError):
            solve_space_frame_time_history(MR._two_span_hinged(4, True),
                                           GroundMotion(0.002, {"Y": (0.0, 0.0)}), allow_releases=True,
                                           damping=1.5)


if __name__ == "__main__":
    unittest.main()
