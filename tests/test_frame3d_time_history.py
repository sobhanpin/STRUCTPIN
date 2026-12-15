"""تست‌های تحلیل تاریخچهٔ زمانی دینامیکی Frame3D.

مرجع‌های مستقل از موتور تست:
    - جواب بستهٔ SDOF (نوسان آزاد، میرایی، نیروی پله‌ای) و انتگرال Duhamel عددی برای تحریک پایه.
    - شکل‌مودهای تحلیلی تیر طرهٔ اویلر–برنولی و جمع مودی آن (روابط بسته، بدون حل‌گر مودال مدل).
    - جواب تحلیلی مودهای محوری طره.
    - قانون‌های فیزیکی: تعادل سرعت/شتاب، برابری نیروی تکیه‌گاه با مجموع جرم×شتاب مطلق.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_time_history.py" -v
"""

import math
import unittest

from structpin.fem.frame3d_time_history import (
    G_ACCEL,
    GroundMotion,
    newmark_average_acceleration,
    solve_space_frame_time_history,
)
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError
from structpin.fem.frame3d import SpaceMechanismError

# ----------------------------------------------------------------------------- داده‌های مرجع

E, NU, RHO = 2.0e11, 0.3, 7800.0
A, L = 0.01, 3.0
R = 1e-3 * L            # مقطع لاغر (Euler–Bernoulli)
I = A * R * R
EA = E * A
BETA_L = [1.875104069, 4.694091133, 7.854757438, 10.99554073, 14.13716839, 17.27875953]
N_CANT = 16


def _cantilever(n=N_CANT, planar=True, rho=RHO):
    m = SpaceModel("cant")
    m.add_material("s", E, NU, 0.0, rho)
    m.add_section("S", A, I, I, 2 * I)
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, True, True)
    if planar:
        for k in range(1, n + 1):
            m.add_restraint(k + 1, uz=True, rx=True, ry=True)
    return m


def _analytic_bending_modes(count=6, N=4000):
    """(ω_n، Γ_n، φ_n(x)) برای طرهٔ اویلر–برنولی؛ φ جرم‌نرمال (Simpson روی N بازه)."""
    h = L / N
    xs = [i * h for i in range(N + 1)]

    def simpson(f):
        return h / 3 * (f(xs[0]) + f(xs[-1]) + 4 * sum(f(xs[i]) for i in range(1, N, 2))
                        + 2 * sum(f(xs[i]) for i in range(2, N, 2)))

    modes = []
    for bl in BETA_L[:count]:
        s = (math.cosh(bl) + math.cos(bl)) / (math.sinh(bl) + math.sin(bl))

        def raw(x, bl=bl, s=s):
            b = bl * x / L
            return math.cosh(b) - math.cos(b) - s * (math.sinh(b) - math.sin(b))

        norm = math.sqrt(simpson(lambda x, raw=raw: RHO * A * raw(x) ** 2))

        def phi(x, raw=raw, norm=norm):
            return raw(x) / norm

        gamma = simpson(lambda x, phi=phi: RHO * A * phi(x))
        omega = bl * bl * math.sqrt(E * I / (RHO * A * L ** 4))
        modes.append((omega, gamma, phi))
    return modes


_MODES = None


def _modes():
    global _MODES
    if _MODES is None:
        _MODES = _analytic_bending_modes()
    return _MODES


def _analytic_tip_step_response(t, a0=1.0, count=6):
    """u_y(L,t) برای پایهٔ شتاب پله‌ای a0 در جهت y (بدون میرایی، جمع مودی تحلیلی)."""
    total = 0.0
    for omega, gamma, phi in _modes()[:count]:
        total += -(gamma * a0 / (omega * omega)) * (1.0 - math.cos(omega * t)) * phi(L)
    return total


def _duhamel_sdof(record, dt, omega, zeta, t, sub=400):
    """u(t) = −(1/ω_d) ∫₀ᵗ a(τ) e^{−ζω(t−τ)} sin ω_d(t−τ) dτ با a خطی‌تکه‌ای بین نمونه‌ها (m=1)."""
    omega_d = omega * math.sqrt(1.0 - zeta * zeta)
    k_end = min(int(t / dt), len(record) - 1)
    total = 0.0
    for k in range(k_end):
        a0, a1 = record[k], record[k + 1]
        ta, tb = k * dt, (k + 1) * dt
        if tb > t:
            tb = t
        h = (tb - ta) / sub
        if h <= 0.0:
            continue
        for s in range(sub + 1):
            tau = ta + s * h
            w = (tau - k * dt) / dt
            a = a0 * (1 - w) + a1 * w
            kern = a * math.exp(-zeta * omega * (t - tau)) * math.sin(omega_d * (t - tau))
            c = 0.5 if s in (0, sub) else 1.0
            total += c * kern * h
    return -total / omega_d


# ============================================================================= A: هستهٔ Newmark

class NewmarkCoreTest(unittest.TestCase):

    def test_undamped_free_vibration_matches_cosine(self):
        k = (2 * math.pi * 2.0) ** 2
        T = 0.5
        dt = T / 200.0
        N = int(round(3 * T / dt)) + 1
        U, _V, _A = newmark_average_acceleration([[1.0]], [[0.0]], [[k]], [[0.0]] * N, dt, [1.0], [0.0])
        worst = max(abs(U[i][0] - math.cos(2 * math.pi * 2.0 * i * dt)) for i in range(N))
        self.assertLess(worst, 5e-3)

    def test_damped_free_vibration_matches_closed_form(self):
        m, zeta, w = 1.0, 0.05, 2 * math.pi * 1.5
        k, c = m * w * w, 2 * zeta * m * w
        wd = w * math.sqrt(1 - zeta * zeta)
        dt = 0.5 / (1.5 * 200)
        N = 1001
        U, V, _A = newmark_average_acceleration([[m]], [[c]], [[k]], [[0.0]] * N, dt, [1.0], [0.0])
        worst = 0.0
        for i in range(N):
            t = i * dt
            exact = math.exp(-zeta * w * t) * (math.cos(wd * t) + zeta / math.sqrt(1 - zeta * zeta) * math.sin(wd * t))
            worst = max(worst, abs(U[i][0] - exact))
        self.assertLess(worst, 5e-3)

    def test_undamped_step_force_matches_closed_form(self):
        m, k, F0 = 2.0, 800.0, 50.0
        w = math.sqrt(k / m)
        dt = (2 * math.pi / w) / 400.0
        N = 1601
        U, _V, _A = newmark_average_acceleration([[m]], [[0.0]], [[k]], [[F0]] * N, dt, [0.0], [0.0])
        worst = max(abs(U[i][0] - F0 / k * (1 - math.cos(w * i * dt))) for i in range(N))
        self.assertLess(worst, 1e-3 * F0 / k)

    def test_base_record_matches_duhamel_reference(self):
        """تحریک پایه با رکورد خطی‌تکه‌ای؛ مرجع: انتگرال Duhamel عددی (روش مستقل از Newmark)."""
        omega, zeta = 2 * math.pi * 1.0, 0.05
        m = 1.0
        k, c = m * omega * omega, 2 * zeta * m * omega
        dt_rec = 0.01
        record = [3.0 * math.sin(2 * math.pi * 2.5 * i * dt_rec) * math.exp(-0.5 * i * dt_rec)
                  for i in range(301)]
        dt = dt_rec
        forces = [[-m * a] for a in record]
        U, _V, _A = newmark_average_acceleration([[m]], [[c]], [[k]], forces, dt, [0.0], [0.0])
        refs = {i: _duhamel_sdof(record, dt_rec, omega, zeta, i * dt, sub=60) for i in range(0, 301, 10)}
        peak = max(abs(v) for v in refs.values())
        worst = max(abs(U[i][0] - refs[i]) for i in refs)
        self.assertLess(worst, 0.02 * peak)

    def test_error_decreases_with_time_step_refinement(self):
        """همگرایی: تحریک سینوسی ثابت، نسبت خطا با نصف‌کردن dt بزرگ‌تر از ۳ (مرتبهٔ ۲ انتظار می‌رود)."""
        omega, zeta, m = 2 * math.pi * 1.0, 0.05, 1.0
        k, c = m * omega * omega, 2 * zeta * m * omega
        T_end = 3.0

        def err(dt):
            N = int(round(T_end / dt)) + 1
            forces = [[math.cos(2 * math.pi * 0.7 * i * dt)] for i in range(N)]
            U, _V, _A = newmark_average_acceleration([[m]], [[c]], [[k]], forces, dt, [0.0], [0.0])
            # مرجع: Duhamel عددی با همان رکورد در شبکهٔ ریز
            rec_dt = dt / 4.0
            M_rec = int(round(T_end / rec_dt)) + 1
            record = [-math.cos(2 * math.pi * 0.7 * i * rec_dt) for i in range(M_rec)]  # a = −F (m=1)
            ref = _duhamel_sdof(record, rec_dt, omega, zeta, T_end, sub=20)
            return abs(U[N - 1][0] - ref)

        e1 = err(0.02)
        e2 = err(0.01)
        self.assertGreater(e1, 0.0)
        self.assertLess(e2, e1 / 3.0)

    def test_unconditional_stability_for_large_time_step(self):
        """شتاب متوسط پایدار بی‌قیدوشرط: dt = ۲۰T نباید واگرا شود؛ پاسخ پله‌ای ≤ 2F/k."""
        m, k, F0 = 1.0, 100.0, 1.0
        w = math.sqrt(k / m)
        dt = 20.0 * (2 * math.pi / w)
        U, _V, _A = newmark_average_acceleration([[m]], [[0.0]], [[k]], [[F0]] * 400, dt, [0.0], [0.0])
        peak = max(abs(u[0]) for u in U)
        self.assertTrue(math.isfinite(peak))
        self.assertLessEqual(peak, 2.0 * F0 / k * (1 + 1e-9))

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            newmark_average_acceleration([[1.0]], [[0.0]], [[1.0]], [[0.0]] * 3, 0.0, [0.0], [0.0])
        with self.assertRaises(ValueError):
            newmark_average_acceleration([[1.0]], [[0.0]], [[1.0]], [[0.0, 0.0]] * 3, 0.1, [0.0], [0.0])
        with self.assertRaises(ValueError):
            newmark_average_acceleration([[1.0]], [[0.0]], [[1.0]], [[0.0]] * 3, 0.1, [0.0, 0.0], [0.0])


# ============================================================================= B: ورودی زلزله

class GroundMotionInputTest(unittest.TestCase):

    def test_g_unit_is_converted_with_standard_gravity(self):
        gm = GroundMotion(0.01, {"X": (1.0, -0.5)}, unit="g")
        self.assertAlmostEqual(gm.accelerations["X"][0], G_ACCEL)
        self.assertAlmostEqual(gm.accelerations["X"][1], -0.5 * G_ACCEL)

    def test_simultaneous_components_must_have_equal_length(self):
        with self.assertRaises(ValueError):
            GroundMotion(0.01, {"X": (1.0, 2.0, 3.0), "Y": (1.0, 2.0)})

    def test_invalid_time_step_direction_unit_and_values_are_rejected(self):
        bad = [
            dict(dt=0.0, records={"X": (1.0, 2.0)}),
            dict(dt=float("nan"), records={"X": (1.0, 2.0)}),
            dict(dt=0.01, records={"W": (1.0, 2.0)}),
            dict(dt=0.01, records={}),
            dict(dt=0.01, records={"X": (1.0,)}),
            dict(dt=0.01, records={"X": (1.0, float("inf"))}),
            dict(dt=0.01, records={"X": (1.0, 2.0)}, unit="cm/s2"),
        ]
        for kwargs in bad:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    GroundMotion(**kwargs)


# ============================================================================= C: مدل قاب سه‌بعدی

class CantileverTimeHistoryTest(unittest.TestCase):

    def test_free_vibration_period_matches_analytic_beam(self):
        """دورهٔ نوسان آزاد: (الف) فرکانس مودال مدل با فرکانس تحلیلی طره مقایسه می‌شود؛
        (ب) شرط اولیه = شکل مود اول مدل (با دوران‌های گره‌ای؛ شرط اولیه فقط جابه‌جایی، مودهای بالا را
        تحریک و پاسخ را ناخالص می‌کند)، و دورهٔ زمانی از قله‌ها با درون‌یابی سهموی برآورد می‌شود."""
        from structpin.fem.frame3d_modal import solve_space_frame_modal
        omega1_exact, _g, _phi = _modes()[0]
        modal = solve_space_frame_modal(_cantilever(), n_modes=1)
        self.assertLess(abs(modal.omega[0] / omega1_exact - 1.0), 1e-3)

        T_exact = 2 * math.pi / modal.omega[0]
        dt = 0.002
        N = int(round(2.5 * T_exact / dt)) + 1
        u0 = {nid: tuple(comp) for nid, comp in modal.shapes[0].items()}
        scale = 0.13074409008964247 / u0[N_CANT + 1][1]   # تیپ = φ(L) تحلیلی
        u0 = {nid: tuple(c * scale for c in comp) for nid, comp in u0.items()}
        res = solve_space_frame_time_history(
            _cantilever(), GroundMotion(dt, {"Y": (0.0,) * N}), damping=0.0, u0=u0,
        )
        tip = [row[1] for row in res.displacements[N_CANT + 1]]

        def peak_time(center):
            lo = max(1, int((center - 0.2 * T_exact) / dt))
            hi = min(N - 2, int((center + 0.2 * T_exact) / dt))
            k = max(range(lo, hi + 1), key=lambda i: tip[i])
            y0, y1, y2 = tip[k - 1], tip[k], tip[k + 1]
            denom = y0 - 2 * y1 + y2
            shift = 0.5 * (y0 - y2) / denom if denom != 0.0 else 0.0
            return (k + shift) * dt

        t1 = peak_time(T_exact)
        t2 = peak_time(2 * T_exact)
        self.assertLess(abs((t2 - t1) / T_exact - 1.0), 2e-3)
    def test_rayleigh_damping_gives_target_log_decrement(self):
        """میرایی پیش‌فرض ۵٪ با دو مود اول: کاهش لگاریتمی یک‌دوره نزدیک 2πξ/√(1−ξ²)."""
        omega1, _g, phi = _modes()[0]
        model = _cantilever()
        dt = 0.002
        period = 2 * math.pi / omega1
        N = int(round(3.5 * period / dt)) + 1
        u0 = {k + 1: (0.0, phi(L * k / N_CANT), 0.0, 0.0, 0.0, 0.0) for k in range(N_CANT + 1)}
        res = solve_space_frame_time_history(model, GroundMotion(dt, {"Y": (0.0,) * N}), damping=0.05, u0=u0)
        tip = [row[1] for row in res.displacements[N_CANT + 1]]
        big = 0.5 * max(abs(v) for v in tip)
        # قله‌های |u| بزرگ؛ متوالی = نیم‌دوره، پس p₀/p₂ یک دوره است
        peaks = [abs(tip[k]) for k in range(1, N - 1)
                 if abs(tip[k]) > big and abs(tip[k]) > abs(tip[k - 1]) and abs(tip[k]) >= abs(tip[k + 1])]
        self.assertGreaterEqual(len(peaks), 3)
        decrement = math.log(peaks[0] / peaks[2])
        zeta = 0.05
        expected = 2 * math.pi * zeta / math.sqrt(1 - zeta * zeta)
        self.assertLess(abs(decrement / expected - 1.0), 0.05)

    def test_step_base_acceleration_matches_analytic_modal_superposition(self):
        dt = 0.002
        N = 1001
        model = _cantilever()
        res = solve_space_frame_time_history(model, GroundMotion(dt, {"Y": (1.0,) * N}), damping=0.0)
        tip = [row[1] for row in res.displacements[N_CANT + 1]]
        exact = [_analytic_tip_step_response(res.t[k]) for k in range(N)]
        peak = max(abs(v) for v in exact)
        worst = max(abs(tip[k] - exact[k]) for k in range(N))
        self.assertLess(worst / peak, 3e-3)

    def test_base_shear_equals_inertia_weighted_sum_of_absolute_accelerations(self):
        """نیروی تکیه‌گاهی کل در جهت Y = Σ_j w_j a_مطلق,j با w = M·1_Y (بدون میرایی).

        1ᵀK = 0 (حرکت صلب انتقالی) و تعادل همهٔ سطرها نتیجه می‌دهد که مجموع واکنش‌ها برابر مجموع
        نیروی اینرسی است. بردار وزن w شامل اثر جرم‌های دورانی (ردیف‌های انتقال–دوران ماتریس جرم
        سازگار) است؛ بنابراین فقط جرم گره‌ها کافی نیست.
        """
        from structpin.fem.frame3d_modal import assemble_mass_matrix
        dt = 0.002
        N = 601
        model = _cantilever()
        res = solve_space_frame_time_history(model, GroundMotion(dt, {"Y": (1.0,) * N}), damping=0.0)
        M, node_ids = assemble_mass_matrix(model)
        ndof = len(M)
        y_rows = [6 * k + 1 for k in range(len(node_ids))]        # درجات انتقالی Y همهٔ گره‌ها
        w = [sum(M[i][j] for i in y_rows) for j in range(ndof)]   # w = Mᵀ 1_Y
        base_shear = [row[1] for row in res.reactions[1]]
        peak = max(abs(v) for v in base_shear)
        worst = 0.0
        for k in range(N):
            total = 0.0
            for idx, nid in enumerate(node_ids):
                for c in range(6):
                    total += w[6 * idx + c] * res.absolute_accelerations[nid][k][c]
            worst = max(worst, abs(base_shear[k] - total))
        self.assertLess(worst / peak, 1e-9)

    def test_axial_excitation_matches_analytic_axial_modes(self):
        """تحریک محوری X با پالس نرم sin²: مرجع، انتگرال Duhamel مودال با مودهای محوری تحلیلی طره.

        مودهای محوری بسامد بالا دارند (ω₁ ≈ 2651 rad/s)؛ گام زمانی باید آن‌ها را وضوح دهد. پالس نرم
        انرژی مودهای بالا را کم می‌کند تا جمع چند مود مرجع معتبری باشد (پالس پله‌ای چنین نیست).
        """
        n_el = 8
        dt = 5e-5
        N = 601
        pulse_T = 0.01
        model = SpaceModel("axial")
        model.add_material("s", E, NU, 0.0, RHO)
        model.add_section("S", A, I, I, 2 * I)
        for k in range(n_el + 1):
            model.add_node(k + 1, L * k / n_el, 0.0, 0.0)
        for k in range(n_el):
            model.add_member(k + 1, k + 1, k + 2, "s", "S")
        model.add_restraint(1, True, True, True, True, True, True)

        def accel(tau):
            return math.sin(math.pi * tau / pulse_T) ** 2 if 0.0 <= tau <= pulse_T else 0.0

        record = tuple(accel(k * dt) for k in range(N))
        res = solve_space_frame_time_history(model, GroundMotion(dt, {"X": record}), damping=0.0)
        tip_x = [row[0] for row in res.displacements[n_el + 1]]

        c = math.sqrt(E / RHO)
        total_mass = RHO * A * L
        norm = math.sqrt(2.0 / total_mass)            # φ_n(x) = norm·sin((2n−1)πx/(2L)) جرم‌نرمال
        Q = 2000

        def exact_tip(t):
            s_total = 0.0
            for n in range(1, 7):
                w = (2 * n - 1) * math.pi / (2 * L) * c
                gamma = RHO * A * norm * (2 * L / ((2 * n - 1) * math.pi))  # ∫ρAφ dx با (1−cos((2n−1)π/2))=1
                h = t / Q
                integral = 0.0
                for k in range(Q + 1):
                    tau = k * h
                    weight = 0.5 if k in (0, Q) else 1.0
                    integral += weight * accel(tau) * math.sin(w * (t - tau)) * h
                q_n = -(gamma / w) * integral              # q̈ + ω²q = −Γ a_g(t)
                s_total += q_n * norm * math.sin((2 * n - 1) * math.pi / 2)   # φ_n(L)
            return s_total

        sample = list(range(0, N, 10))
        exact = [exact_tip(res.t[k]) for k in sample]
        peak = max(abs(v) for v in exact)
        worst = max(abs(tip_x[k] - exact[i]) for i, k in enumerate(sample))
        self.assertLess(worst / peak, 2e-3)
    def test_direction_isolation_and_symmetry(self):
        """X فقط روی Y/Z اثری ندارد؛ Y و Z برای مقطع متقارن (Iy=Iz) پاسخ یکسان دارند؛
        مدل مسطح (Y) در برابر تحریک Z قید شده است؛ خطی بودن در جهت‌های هم‌زمان."""
        dt = 0.002
        N = 401
        rec_y = tuple(math.sin(2 * math.pi * 3.0 * i * dt) for i in range(N))
        spatial = _cantilever(planar=False)
        tip = N_CANT + 1
        r_y = solve_space_frame_time_history(spatial, GroundMotion(dt, {"Y": rec_y}), damping=0.0)
        r_z = solve_space_frame_time_history(spatial, GroundMotion(dt, {"Z": rec_y}), damping=0.0)
        r_x = solve_space_frame_time_history(spatial, GroundMotion(dt, {"X": rec_y}), damping=0.0)
        peak_y = max(abs(row[1]) for row in r_y.displacements[tip])
        self.assertGreater(peak_y, 0.0)
        for row in r_x.displacements[tip]:
            self.assertLess(abs(row[1]), 1e-12 * peak_y)
            self.assertLess(abs(row[2]), 1e-12 * peak_y)
        for ry, rz in zip(r_y.displacements[tip], r_z.displacements[tip]):
            self.assertAlmostEqual(ry[1], rz[2], delta=1e-9 * peak_y)
        r_xy = solve_space_frame_time_history(
            spatial, GroundMotion(dt, {"X": rec_y, "Y": rec_y}), damping=0.0)
        for k in range(N):
            self.assertAlmostEqual(r_xy.displacements[tip][k][1], r_y.displacements[tip][k][1],
                                   delta=1e-9 * peak_y)
            self.assertAlmostEqual(r_xy.displacements[tip][k][0], r_x.displacements[tip][k][0],
                                   delta=1e-9 * peak_y)

    def test_planar_model_blocks_out_of_plane_response(self):
        r = solve_space_frame_time_history(
            _cantilever(), GroundMotion(0.002, {"Z": (1.0, 1.0, 1.0)}), damping=0.05)
        self.assertTrue(all(abs(row[2]) == 0.0 for row in r.displacements[N_CANT + 1]))

    def test_member_axial_force_equals_EA_over_L_times_elongation(self):
        """نیروی محوری عضو (کشش مثبت) = EA/L·(u_j − u_i) برای تحریک محوری — بررسی علامت قرارداد."""
        dt = 0.002
        N = 301
        model = SpaceModel("axial2")
        model.add_material("s", E, NU, 0.0, RHO)
        model.add_section("S", A, I, I, 2 * I)
        for k in range(N_CANT + 1):
            model.add_node(k + 1, L * k / N_CANT, 0.0, 0.0)
        for k in range(N_CANT):
            model.add_member(k + 1, k + 1, k + 2, "s", "S")
        model.add_restraint(1, True, True, True, True, True, True)
        res = solve_space_frame_time_history(
            model, GroundMotion(dt, {"X": tuple(math.sin(2 * math.pi * 4.0 * i * dt) for i in range(N))}),
            damping=0.0,
        )
        h = L / N_CANT
        worst = 0.0
        scale = 0.0
        for k in range(N):
            for mid in (1, 5, 10):
                ui = res.displacements[mid][k][0]
                uj = res.displacements[mid + 1][k][0]
                expected = EA / h * (uj - ui)
                actual = res.member_end_forces[mid]["i"][k][0]
                worst = max(worst, abs(actual - expected))
                scale = max(scale, abs(expected))
        self.assertLess(worst, 1e-9 * max(scale, 1.0))

    def test_extrema_are_consistent_with_series(self):
        dt = 0.002
        N = 301
        res = solve_space_frame_time_history(
            _cantilever(), GroundMotion(dt, {"Y": tuple(math.sin(2 * math.pi * 1.0 * i * dt) for i in range(N))}),
            damping=0.05,
        )
        tip = N_CANT + 1
        series = [row[1] for row in res.displacements[tip]]
        ext = res.extrema["displacements"][tip]["UY"]
        self.assertEqual(ext["max"], max(series))
        self.assertEqual(ext["min"], min(series))
        self.assertEqual(ext["t_max"], res.t[series.index(max(series))])
        self.assertEqual(ext["t_min"], res.t[series.index(min(series))])

    def test_default_initial_state_is_zero(self):
        res = solve_space_frame_time_history(
            _cantilever(), GroundMotion(0.002, {"Y": (0.0, 0.0, 0.0)}), damping=0.05)
        self.assertTrue(all(all(v == 0.0 for v in row) for row in res.displacements[N_CANT + 1]))

    def test_nonzero_initial_value_at_restrained_dof_is_rejected(self):
        with self.assertRaises(ModelError):
            solve_space_frame_time_history(
                _cantilever(), GroundMotion(0.002, {"Y": (0.0, 0.0)}),
                u0={1: (0.0, 0.1, 0.0, 0.0, 0.0, 0.0)})

    def test_rejects_static_loads_releases_and_missing_restraints(self):
        model = _cantilever()
        model.add_nodal_load(N_CANT + 1, fy=1.0)
        with self.assertRaises(ModelError):
            solve_space_frame_time_history(model, GroundMotion(0.002, {"Y": (0.0, 0.0)}))

        model = _cantilever()
        model.add_member_release(1, "i", ("ty",))
        with self.assertRaises(ModelError):
            solve_space_frame_time_history(model, GroundMotion(0.002, {"Y": (0.0, 0.0)}))

        model = _cantilever()
        model.restraints = []
        with self.assertRaises(SpaceMechanismError):
            solve_space_frame_time_history(model, GroundMotion(0.002, {"Y": (0.0, 0.0)}))

    def test_zero_density_is_rejected_as_invalid_mass(self):
        model = _cantilever(rho=0.0)
        with self.assertRaises(ModelError):
            solve_space_frame_time_history(
                model, GroundMotion(0.002, {"Y": (0.0, 0.0)}), damping_frequencies_hz=(1.0, 5.0))

    def test_unconnected_free_node_is_reported_as_unstable(self):
        model = _cantilever()
        model.add_node(99, 0.0, 5.0, 0.0)
        with self.assertRaises((ModelError, SpaceMechanismError)):
            solve_space_frame_time_history(model, GroundMotion(0.002, {"Y": (0.0, 0.0)}))

    def test_invalid_damping_is_rejected(self):
        with self.assertRaises(ValueError):
            solve_space_frame_time_history(_cantilever(), GroundMotion(0.002, {"Y": (0.0, 0.0)}), damping=1.0)
        with self.assertRaises(ValueError):
            solve_space_frame_time_history(
                _cantilever(), GroundMotion(0.002, {"Y": (0.0, 0.0)}), damping_frequencies_hz=(2.0, 2.0))

class ModelConvergenceAndDampingTest(unittest.TestCase):

    def test_model_step_response_converges_with_time_step(self):
        """همگرایی در سطح مدل: خطای پاسخ پله‌ای نسبت به جواب تحلیلی با نصف‌شدن dt کاهش می‌یابد."""
        model = _cantilever()
        errors = []
        for dt in (0.002, 0.001):
            N = int(round(2.0 / dt)) + 1
            res = solve_space_frame_time_history(model, GroundMotion(dt, {"Y": (1.0,) * N}), damping=0.0)
            tip = [row[1] for row in res.displacements[N_CANT + 1]]
            exact = [_analytic_tip_step_response(res.t[k]) for k in range(N)]
            peak = max(abs(v) for v in exact)
            errors.append(max(abs(tip[k] - exact[k]) for k in range(N)) / peak)
        self.assertLess(errors[1], 0.5 * errors[0])
        self.assertLess(errors[1], 1e-3)

    def test_default_rayleigh_uses_two_distinct_modes_matching_analytic_beam(self):
        """مودهای خمش Y و Z در مقطع متقارن هم‌فرکانس‌اند؛ پیش‌فرض باید ω₁ و ω₂ متمایز را بگیرد."""
        model = _cantilever(planar=False)
        res = solve_space_frame_time_history(model, GroundMotion(0.002, {"Y": (0.0, 0.0)}), damping=0.05)
        w1, w2 = res.damping_omega
        self.assertLess(abs(w1 / _modes()[0][0] - 1.0), 1e-3)
        self.assertLess(abs(w2 / _modes()[1][0] - 1.0), 1e-3)
        self.assertLess(abs(res.rayleigh_mass - 2 * 0.05 * w1 * w2 / (w1 + w2)), 1e-12)
        self.assertLess(abs(res.rayleigh_stiffness - 2 * 0.05 / (w1 + w2)), 1e-12)


if __name__ == "__main__":
    unittest.main()
