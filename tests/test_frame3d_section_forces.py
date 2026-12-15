"""اعتبارسنجی نیروهای مقطع در طول عضو (تحلیل تاریخچهٔ زمانی Frame3D، با اینرسی توزیع‌شده).

مرجع‌های مستقل (جواب بسته، نه بازتولید همان موتور):
    - نوسان آزاد طره در صفحات XY و XZ: مود تحلیلی اویلر–برنولی و مشتقات آن (M، V در هر مقطع).
    - پیچش و محوری طره: مودهای sin بسته.
    - تحریک پایهٔ پالس نرم: جمع مودی با انتگرال Duhamel و مودهای تحلیلی طره.
    - شرایط مرزی و تعادل: نوک آزاد، و برش پایه برابر واکنش تکیه‌گاهی حل‌گر (با محاسبهٔ مستقل از تعادل مقطع).

قراردادهای علامت مطابق frame3d_section_forces و internal_forces_3d است.
"""

import math
import unittest

from structpin.fem.frame3d_section_forces import diagram_svg, section_forces
from structpin.fem.frame3d_time_history import GroundMotion, solve_space_frame_time_history
try:
    import tests.test_frame3d_internal_forces_dynamic as B
except ImportError:  # اجرا با discover -s tests
    import test_frame3d_internal_forces_dynamic as B

L = B.L
E = B.E
G = B.G
RHO = B.RHO
A = B.A
J = B.J
IZ, IY = B.IZ, B.IY
POS = (0.0, 0.25, 0.5, 0.75, 1.0)


# ----------------------------------------------------------------------------- نوسان آزاد خمشی

class FreeVibrationBendingSectionTest(unittest.TestCase):

    def _errors(self, n, plane):
        res, om, c, ei = B._bending_run(n, plane)
        model = B._beam(n, plane)
        m_name, v_name = ("Mz", "Vy") if plane == "xy" else ("My", "Vz")
        sign_m = 1.0 if plane == "xy" else -1.0
        eM = eV = sM = sV = 0.0
        for e in range(1, n + 1):
            sf = section_forces(res, model, e, POS)
            for k, t in enumerate(res.t):
                cs = math.cos(om * t)
                for p, s in enumerate(POS):
                    x = L * (e - 1) / n + s * L / n
                    _f, _f1, f2, f3 = B._f_and_derivs(x)
                    m_ex = sign_m * ei * c * f2 * cs
                    v_ex = ei * c * f3 * cs
                    eM = max(eM, abs(sf.values[m_name][k][p] - m_ex))
                    eV = max(eV, abs(sf.values[v_name][k][p] - v_ex))
                    sM = max(sM, abs(m_ex))
                    sV = max(sV, abs(v_ex))
        return eM / sM, eV / sV

    def test_xy_interior_moment_and_shear_converge(self):
        eM8, eV8 = self._errors(8, "xy")
        eM16, eV16 = self._errors(16, "xy")
        eM32, eV32 = self._errors(32, "xy")
        self.assertLess(eM8, 6e-3)
        self.assertLess(eM32, 4e-4)
        self.assertLess(eM16 / eM8, 0.5)
        self.assertLess(eM32 / eM16, 0.5)
        self.assertLess(eV8, 3e-3)
        self.assertLess(eV32, 3e-4)
        self.assertLess(eV16 / eV8, 0.4)

    def test_xz_interior_moment_and_shear_converge(self):
        eM8, eV8 = self._errors(8, "xz")
        eM32, eV32 = self._errors(32, "xz")
        self.assertLess(eM8, 6e-3)
        self.assertLess(eM32, 4e-4)
        self.assertLess(eV8, 3e-3)
        self.assertLess(eV32, 3e-4)


# ----------------------------------------------------------------------------- شرایط مرزی و تعادل

class BoundaryAndEquilibriumTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.n = 16
        cls.res, _om, _c, _ei = B._bending_run(cls.n, "xy")
        cls.model = B._beam(cls.n, "xy")

    def test_free_tip_has_zero_section_forces(self):
        """نوک آزاد: N، T، Vy، Mz در پیوستار صفر است."""
        sf = section_forces(self.res, self.model, self.n, (1.0,))
        scale_v = max(abs(row[0]) for row in section_forces(self.res, self.model, 1, (0.0,)).values["Vy"])
        scale_m = max(abs(row[0]) for row in section_forces(self.res, self.model, 1, (0.0,)).values["Mz"])
        self.assertLess(max(abs(r[0]) for r in sf.values["Vy"]), 1e-3 * scale_v)
        self.assertLess(max(abs(r[0]) for r in sf.values["Mz"]), 2e-3 * scale_m)
        self.assertEqual(max(abs(r[0]) for r in sf.values["N"]), 0.0)
        self.assertEqual(max(abs(r[0]) for r in sf.values["T"]), 0.0)

    def test_base_shear_equals_solver_reaction(self):
        """برش پایه (بازسازی‌شده از تعادل مقطع) = واکنش تکیه‌گاهی حل‌گر، مستقل از هم."""
        first = section_forces(self.res, self.model, 1, (0.0,))
        reaction = [row[1] for row in self.res.reactions[1]]
        scale = max(abs(v) for v in reaction)
        err = max(abs(first.values["Vy"][k][0] - reaction[k]) for k in range(len(self.res.t)))
        self.assertLess(err, 1e-4 * scale)

    def test_section_forces_continuous_across_interior_nodes(self):
        for e in (4, 8, 12):
            a = section_forces(self.res, self.model, e, (1.0,))
            b = section_forces(self.res, self.model, e + 1, (0.0,))
            for name, idx in (("Vy", 1), ("Mz", 5)):
                jump = max(abs(a.values[name][k][0] - b.values[name][k][0]) for k in range(len(self.res.t)))
                # مقیاس: بیشینهٔ کمیت در کل تیر (نه فقط در گره‌ای با مقدار کوچک)
                scale = max(abs(row[idx]) for mid in self.res.member_end_forces
                            for row in self.res.member_end_forces[mid]["i"])
                self.assertLess(jump, 1e-3 * scale, msg=f"node {e + 1} {name}")

    def test_envelope_matches_series(self):
        sf = section_forces(self.res, self.model, 3, POS)
        env = sf.envelope("Mz")
        for p in range(len(POS)):
            col = [row[p] for row in sf.values["Mz"]]
            self.assertEqual(env["max"][p], max(col))
            self.assertEqual(env["min"][p], min(col))

    def test_endpoints_agree_with_stored_end_values_at_start(self):
        """ξ = 0 با خروجی انتهایی ذخیره‌شده سازگار است (سازگاری با قرارداد فعلی)."""
        sf = section_forces(self.res, self.model, 5, (0.0,))
        for k in range(len(self.res.t)):
            stored = self.res.member_end_forces[5]["i"][k]
            self.assertAlmostEqual(sf.values["Mz"][k][0], stored[5], delta=1e-12 + 1e-12 * abs(stored[5]))
            self.assertAlmostEqual(sf.values["N"][k][0], stored[0], delta=1e-12)


# ----------------------------------------------------------------------------- پیچش و محوری (داخلی)

class TorsionAxialInteriorTest(unittest.TestCase):

    def _torsion_err(self, n):
        omega = (math.pi / (2 * L)) * math.sqrt(G * J / (RHO * (IY + IZ)))
        t1 = 2 * math.pi / omega
        dt = t1 / 400.0
        steps = int(round(t1 / dt)) + 1
        c = B.AMP
        u0 = {k + 1: (0.0, 0.0, 0.0, c * math.sin(math.pi * L * k / n / (2 * L)), 0.0, 0.0) for k in range(n + 1)}
        res = solve_space_frame_time_history(B._beam(n, "free"), GroundMotion(dt, {"Y": (0.0,) * steps}),
                                             damping=0.0, u0=u0)
        model = B._beam(n, "free")
        err = scale = 0.0
        for e in range(1, n + 1):
            sf = section_forces(res, model, e, (0.25, 0.5, 0.75))
            for k, t in enumerate(res.t):
                for p, s in enumerate((0.25, 0.5, 0.75)):
                    x = L * (e - 1) / n + s * L / n
                    ex = G * J * c * (math.pi / (2 * L)) * math.cos(math.pi * x / (2 * L)) * math.cos(omega * t)
                    err = max(err, abs(sf.values["T"][k][p] - ex))
                    scale = max(scale, abs(ex))
        return err / scale

    def test_torsion_interior_converges(self):
        e4, e8, e16 = (self._torsion_err(n) for n in (4, 8, 16))
        self.assertLess(e4, 1e-1)
        self.assertLess(e16, 6e-3)
        self.assertLess(e8 / e4, 0.4)
        self.assertLess(e16 / e8, 0.4)


# ----------------------------------------------------------------------------- تحریک پایه (پالس)

def _beta_roots(count):
    """ریشه‌های cos(βL)·cosh(βL) = −1 (طرهٔ اویلر–برنولی) با نیوتن از تقریب (n+½)π."""
    roots = [1.875104069, 4.694091133][:count]     # ریشه‌های نخست (مقادیر مرجع کتب)
    for k in range(3, count + 1):
        x = (k - 0.5) * math.pi                    # تقریب مجانبی برای k ≥ 3
        for _ in range(60):
            g = math.cos(x) * math.cosh(x) + 1.0
            dg = -math.sin(x) * math.cosh(x) + math.cos(x) * math.sinh(x)
            x -= g / dg
        roots.append(x)
    return roots


def _mode_data(nmodes):
    """مودهای جرم‌نرمال اویلر–برنولی: (ω، Γ، تابع φ″، تابع φ‴).

    مودهای زیاد لازم‌اند: شتاب پایه با پالس، مؤثر جرم مودهای ۱–۴ فقط حدود ۹۰٪ جرم را پوشش می‌دهد و
    باقیماندهٔ شبه‌استاتیکی برش پایه را جابه‌جا می‌کند (در آزمون اولیه با ۴ مود، ~۱۵٪ خطای برش پایه).
    """
    ei = E * IZ
    out = []
    N = 4000
    h = L / N
    xs = [i * h for i in range(N + 1)]

    def simpson(fn):
        return h / 3 * (fn(xs[0]) + fn(xs[-1]) + 4 * sum(fn(xs[i]) for i in range(1, N, 2))
                        + 2 * sum(fn(xs[i]) for i in range(2, N, 2)))

    for bl in _beta_roots(nmodes):
        s = (math.cosh(bl) + math.cos(bl)) / (math.sinh(bl) + math.sin(bl))
        b = bl / L

        def raw(x, b=b, s=s):
            bx = b * x
            return math.cosh(bx) - math.cos(bx) - s * (math.sinh(bx) - math.sin(bx))

        def d2(x, b=b, s=s):
            bx = b * x
            return b * b * (math.cosh(bx) + math.cos(bx) - s * (math.sinh(bx) + math.sin(bx)))

        def d3(x, b=b, s=s):
            bx = b * x
            return b ** 3 * (math.sinh(bx) - math.sin(bx) - s * (math.cosh(bx) + math.cos(bx)))

        norm = math.sqrt(simpson(lambda x: RHO * A * raw(x) ** 2))
        gamma = simpson(lambda x: RHO * A * raw(x) / norm)
        omega = bl * bl * math.sqrt(ei / (RHO * A * L ** 4))
        out.append((omega, gamma, (lambda x, d2=d2, norm=norm: d2(x) / norm),
                    (lambda x, d3=d3, norm=norm: d3(x) / norm)))
    return out


def _modal_q(modes, acc, t, Q=600):
    """q_n(t) = −(Γ_n/ω_n)∫₀ᵗ a(τ) sin ω_n(t−τ) dτ برای هر مود (انتگرال ذوزنقه‌ای)."""
    qs = []
    for omega, gamma, _d2, _d3 in modes:
        h = t / Q if t > 0 else 0.0
        integ = 0.0
        for q in range(Q + 1):
            tau = q * h
            w = 0.5 if q in (0, Q) else 1.0
            integ += w * acc(tau) * math.sin(omega * (t - tau)) * h
        qs.append(-(gamma / omega) * integ)
    return qs


class BaseExcitationPulseTest(unittest.TestCase):

    def test_pulse_base_excitation_section_forces_match_modal_duhamel(self):
        n = 16
        dt = 0.002
        steps = 601
        T_p = 0.5
        modes = _mode_data(12)
        ei = E * IZ

        def acc(tau):
            return math.sin(math.pi * tau / T_p) ** 2 if 0.0 <= tau <= T_p else 0.0

        record = tuple(acc(k * dt) for k in range(steps))
        res = solve_space_frame_time_history(B._beam(n, "xy"), GroundMotion(dt, {"Y": record}), damping=0.0)
        model = B._beam(n, "xy")

        pos = (0.25, 0.5, 0.75, 1.0)
        errs_m = errs_v = scale_m = scale_v = 0.0
        sample = list(range(0, steps, 20))
        qs = {k: _modal_q(modes, acc, res.t[k]) for k in sample}
        for e in range(1, n + 1):
            sf = section_forces(res, model, e, pos)
            for k in sample:
                for p, s in enumerate(pos):
                    x = L * (e - 1) / n + s * L / n
                    m_ex = sum(ei * d2(x) * qn for (om, g, d2, d3), qn in zip(modes, qs[k]))
                    v_ex = sum(ei * d3(x) * qn for (om, g, d2, d3), qn in zip(modes, qs[k]))
                    errs_m = max(errs_m, abs(sf.values["Mz"][k][p] - m_ex))
                    errs_v = max(errs_v, abs(sf.values["Vy"][k][p] - v_ex))
                    scale_m = max(scale_m, abs(m_ex))
                    scale_v = max(scale_v, abs(v_ex))
        # مرجع: جمع مودی ۱۲ مود. خطای کوتاه‌سازی مودی برای لنگر ≈ ۰٫۱٪ و برای برش ≈ ۵٪ (برش به مودهای
        # بالا حساس‌تر است)؛ بنابراین آستانهٔ برش صریحاً شامل همین خطای مرجع است.
        self.assertLess(errs_m / scale_m, 3e-3)
        self.assertLess(errs_v / scale_v, 8e-2)


# ----------------------------------------------------------------------------- نمودار

class DiagramTest(unittest.TestCase):

    def test_svg_contains_polyline_with_all_points(self):
        res, _om, _c, _ei = B._bending_run(8, "xy")
        model = B._beam(8, "xy")
        sf = section_forces(res, model, 2, POS)
        svg = diagram_svg(sf, "Mz", 0)
        self.assertIn("<polyline", svg)
        points = svg.split('points="')[1].split('"')[0].split()
        self.assertEqual(len(points), len(POS))


class TimeStepConvergenceTest(unittest.TestCase):

    def _moment_error(self, dt_fraction):
        n = 8
        omega = B.BETA1 ** 2 * math.sqrt(E * IZ / (RHO * A * L ** 4))
        t1 = 2.0 * math.pi / omega
        dt = t1 * dt_fraction
        steps = int(round(t1 / dt)) + 1
        c = B.AMP / B._f_and_derivs(L)[0]
        u0 = {}
        for k in range(n + 1):
            f, f1, _f2, _f3 = B._f_and_derivs(L * k / n)
            u0[k + 1] = (0.0, c * f, 0.0, 0.0, 0.0, c * f1)
        res = solve_space_frame_time_history(B._beam(n, "xy"), GroundMotion(dt, {"Y": (0.0,) * steps}),
                                             damping=0.0, u0=u0)
        model = B._beam(n, "xy")
        err = scale = 0.0
        for e in range(1, n + 1):
            sf = section_forces(res, model, e, POS)
            for k, t in enumerate(res.t):
                for p, s in enumerate(POS):
                    x = L * (e - 1) / n + s * L / n
                    _f, _f1, f2, _f3 = B._f_and_derivs(x)
                    m_ex = ei_c(f2, c) * math.cos(omega * t)
                    err = max(err, abs(sf.values["Mz"][k][p] - m_ex))
                    scale = max(scale, abs(m_ex))
        return err / scale

    def test_moment_error_does_not_grow_when_time_step_is_halved(self):
        e_coarse = self._moment_error(1.0 / 100.0)
        e_fine = self._moment_error(1.0 / 200.0)
        self.assertLess(e_coarse, 3e-2)
        self.assertLessEqual(e_fine, e_coarse * 1.05)


def ei_c(f2, c):
    return E * IZ * c * f2


if __name__ == "__main__":
    unittest.main()
