"""اعتبارسنجی مستقل نیروهای داخلی انتهای اعضا در تحلیل تاریخچهٔ زمانی Frame3D.

قراردادهای علامت (تأیید‌شده با جواب‌های تحلیلی در این فایل):
    N  = +EA·u′               (کشش مثبت)
    T  = +GJ·θₓ′              (پیچش)
    Mz = +EIz·v″ ،  Vy = +EIz·v‴ = dMz/dx        (خمش در صفحهٔ XY؛ v جابه‌جایی در Y، دوران rz = +v′)
    My = −EIy·w″ ،  Vz = +EIy·w‴ = −dMy/dx       (خمش در صفحهٔ XZ؛ w جابه‌جایی در Z، دوران ty = −w′)

نکتهٔ پیش‌فرض: در خمش صفحهٔ XY کمیت‌های مربوط Mz و Vy هستند (نه My و Vz)، و در صفحهٔ XZ کمیت‌های
مربوط My و Vz هستند. مرجع‌ها:
    - جواب بستهٔ تیر طرهٔ اویلر–برنولی (شکل مود تحلیلی و مشتقات آن) برای نوسان آزاد،
    - جواب بستهٔ پیچش و محوری طره (مود sin) برای نوسان آزاد،
    - تعادل دینامیکی گره‌ها: M a_مطلق + C v + K u = 0 در درجات آزاد، با K از المان‌ها (نه از مونتاژ).
استفاده از موتور: حل‌گر تاریخچهٔ زمانی و member_internal_forces_3d فقط برای مقایسه با مرجع‌ها فراخوانی
می‌شوند؛ مرجع هیچ‌جا از خروجی‌های همان موتور ساخته نشده است.

محدودیت‌های اعتبارسنجی (مستند): تنها مقادیر انتهای عضو خروجی داده می‌شوند؛ مقادیر درون عضو در تحلیل
دینامیکی محاسبه نمی‌شوند. برای نیروهای عرضی، مقدار انتهایی المان با خطای مرتبهٔ اول همگراست (زیرا برش
المان ثابت است و برش پیوسته در طول عضو به‌دلیل اینرسی توزیع‌شده خطی تغییر می‌کند)؛ مقدار میانی المان
با خطای مرتبهٔ دوم همگراست.
"""

import math
import unittest

from structpin.fem.frame3d import solve_space_frame
from structpin.fem.frame3d_element import (
    element_stiffness_global,
    element_stiffness_local,
    member_axes,
    transformation_12,
)
from structpin.fem.frame3d_modal import assemble_mass_matrix
from structpin.fem.frame3d_time_history import GroundMotion, solve_space_frame_time_history
from structpin.fem.internal_forces_3d import member_internal_forces_3d
from structpin.model.space_model import SpaceModel

E, NU, RHO = 2.0e11, 0.3, 7800.0
G = E / (2.0 * (1.0 + NU))
A, L = 0.01, 3.0
RZ = 3e-3                 # شعاع ژیراسیون حول z؛ مقطع لاغر تا اینرسی دورانی (r/L)² ~ 1e-6 ناچیز باشد
IZ = A * RZ * RZ
IY = 2.0 * IZ            # مقطع نامتقارن: صفحهٔ XY و XZ تفکیک‌پذیرند
J = IY + IZ
BETA1 = 1.875104069      # β₁L طرهٔ اویلر–برنولی
AMP = 0.01               # دامنهٔ نوک (m) در شرط اولیه

def _beam(n, restrain=("xy",)):
    """طرهٔ n المانی در امتداد X. restrain: 'xy' (فقط جابه‌جایی Y)، 'xz' (فقط Z)، 'axial'، 'torsion'، 'free'."""
    m = SpaceModel("beam")
    m.add_material("s", E, NU, 0.0, RHO)
    m.add_section("S", A, IY, IZ, J)
    for k in range(n + 1):
        m.add_node(k + 1, L * k / n, 0.0, 0.0)
    for k in range(n):
        m.add_member(k + 1, k + 1, k + 2, "s", "S")
    m.add_restraint(1, True, True, True, True, True, True)
    for k in range(1, n + 1):
        if restrain == "xy":
            m.add_restraint(k + 1, uz=True, rx=True, ry=True)
        elif restrain == "xz":
            m.add_restraint(k + 1, uy=True, rx=True, rz=True)
    return m


def _f_and_derivs(x):
    """f(x) = cosh(bx) − cos(bx) − σ(sinh(bx) − sin(bx)) و مشتقات تا f‴؛ b = β₁/L."""
    bl = BETA1
    b = bl / L
    s = (math.cosh(bl) + math.cos(bl)) / (math.sinh(bl) + math.sin(bl))
    bx = b * x
    f = math.cosh(bx) - math.cos(bx) - s * (math.sinh(bx) - math.sin(bx))
    f1 = b * (math.sinh(bx) + math.sin(bx) - s * (math.cosh(bx) - math.cos(bx)))
    f2 = b * b * (math.cosh(bx) + math.cos(bx) - s * (math.sinh(bx) + math.sin(bx)))
    f3 = b ** 3 * (math.sinh(bx) - math.sin(bx) - s * (math.cosh(bx) + math.cos(bx)))
    return f, f1, f2, f3


def _bending_run(n, plane, cycles=1.0):
    ei = E * IZ if plane == "xy" else E * IY
    omega = BETA1 ** 2 * math.sqrt(ei / (RHO * A * L ** 4))
    t1 = 2.0 * math.pi / omega
    dt = t1 / 400.0
    steps = int(round(cycles * t1 / dt)) + 1
    c = AMP / _f_and_derivs(L)[0]
    u0 = {}
    for k in range(n + 1):
        f, f1, _f2, _f3 = _f_and_derivs(L * k / n)
        if plane == "xy":
            u0[k + 1] = (0.0, c * f, 0.0, 0.0, 0.0, c * f1)          # rz = +v′
        else:
            u0[k + 1] = (0.0, 0.0, c * f, 0.0, -c * f1, 0.0)         # ty = −w′
    res = solve_space_frame_time_history(
        _beam(n, plane), GroundMotion(dt, {"Y" if plane == "xy" else "Z": (0.0,) * steps}),
        damping=0.0, u0=u0,
    )
    return res, omega, c, ei


_BENDING_CACHE = {}


def _bending_errors(n, plane):
    key = (n, plane)
    if key not in _BENDING_CACHE:
        _BENDING_CACHE[key] = _bending_errors_uncached(n, plane)
    return _BENDING_CACHE[key]


def _bending_errors_uncached(n, plane):
    """خطای نسبی بیشینه (به مقیاس بیشینهٔ کمیت دقیق): M_end، V_end و V_mid."""
    res, omega, c, ei = _bending_run(n, plane)
    m_idx, v_idx = (5, 1) if plane == "xy" else (4, 2)
    sign_m = 1.0 if plane == "xy" else -1.0
    err_m = err_v_end = err_v_mid = 0.0
    scale_m = scale_v = 0.0
    for e in range(1, n + 1):
        for end, x in (("i", L * (e - 1) / n), ("j", L * e / n)):
            _f, _f1, f2, f3 = _f_and_derivs(x)
            for k, t in enumerate(res.t):
                cs = math.cos(omega * t)
                m_ex = sign_m * ei * c * f2 * cs
                v_ex = ei * c * f3 * cs
                row = res.member_end_forces[e][end][k]
                err_m = max(err_m, abs(row[m_idx] - m_ex))
                if end == "i":
                    err_v_end = max(err_v_end, abs(row[v_idx] - v_ex))
                scale_m = max(scale_m, abs(m_ex))
                scale_v = max(scale_v, abs(v_ex))
        xm = L * (e - 0.5) / n
        _f, _f1, _f2, f3m = _f_and_derivs(xm)
        for k, t in enumerate(res.t):
            v_ex = ei * c * f3m * math.cos(omega * t)
            err_v_mid = max(err_v_mid, abs(res.member_end_forces[e]["i"][k][v_idx] - v_ex))
    return err_m / scale_m, err_v_end / scale_v, err_v_mid / scale_v


def _torsion_mid_error(n):
    omega = (math.pi / (2.0 * L)) * math.sqrt(G * J / (RHO * (IY + IZ)))
    t1 = 2.0 * math.pi / omega
    dt = t1 / 400.0
    steps = int(round(1.0 * t1 / dt)) + 1
    c = AMP
    u0 = {k + 1: (0.0, 0.0, 0.0, c * math.sin(math.pi * L * k / n / (2.0 * L)), 0.0, 0.0)
          for k in range(n + 1)}
    res = solve_space_frame_time_history(
        _beam(n, "free"), GroundMotion(dt, {"Y": (0.0,) * steps}), damping=0.0, u0=u0)
    err = scale = 0.0
    for e in range(1, n + 1):
        x = L * (e - 0.5) / n
        for k, t in enumerate(res.t):
            ex = G * J * c * (math.pi / (2.0 * L)) * math.cos(math.pi * x / (2.0 * L)) * math.cos(omega * t)
            err = max(err, abs(res.member_end_forces[e]["i"][k][3] - ex))
            scale = max(scale, abs(ex))
    return err / scale


def _axial_mid_error(n):
    omega = (math.pi / (2.0 * L)) * math.sqrt(E / RHO)
    t1 = 2.0 * math.pi / omega
    dt = t1 / 400.0
    steps = int(round(1.0 * t1 / dt)) + 1
    a = 0.001
    u0 = {k + 1: (a * math.sin(math.pi * L * k / n / (2.0 * L)), 0.0, 0.0, 0.0, 0.0, 0.0)
          for k in range(n + 1)}
    res = solve_space_frame_time_history(
        _beam(n, "axial"), GroundMotion(dt, {"X": (0.0,) * steps}), damping=0.0, u0=u0)
    err = scale = 0.0
    for e in range(1, n + 1):
        x = L * (e - 0.5) / n
        for k, t in enumerate(res.t):
            ex = E * A * a * (math.pi / (2.0 * L)) * math.cos(math.pi * x / (2.0 * L)) * math.cos(omega * t)
            err = max(err, abs(res.member_end_forces[e]["i"][k][0] - ex))
            scale = max(scale, abs(ex))
    return err / scale


def _element_data(model):
    """برای هر عضو: (node_i, node_j, k_local، T، k_global) — همان هندسه/محور حل‌گر."""
    data = {}
    for mid, mem in model.members.items():
        ni, nj = model.nodes[mem.node_i], model.nodes[mem.node_j]
        x, y, z, _L = member_axes((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z), mem.ref_vector)
        T = transformation_12((x, y, z))
        k_loc = element_stiffness_local(E, G, A, IY, IZ, J, _L)
        data[mid] = (mem.node_i, mem.node_j, k_loc, T, element_stiffness_global(k_loc, T))
    return data


def _mat_vec(M, v):
    return [sum(row[j] * v[j] for j in range(len(v))) for row in M]


class StaticEndForceConventionTest(unittest.TestCase):

    def test_tip_load_end_actions_match_beam_theory(self):
        """بار نوک ۱۰۰۰ N: Mz(0)=PL و Vy=−P در صفحهٔ XY؛ My(0)=−PL و Vz=−P در صفحهٔ XZ؛ لنگر نوک صفر."""
        P = 1000.0
        for load, idx_m, idx_v, exp_m0 in (("fy", "Mz", "Vy", P * L), ("fz", "My", "Vz", -P * L)):
            with self.subTest(load=load):
                m = _beam(8, "xy" if load == "fy" else "xz")
                m.add_nodal_load(9, **{load: P})
                r = solve_space_frame(m)
                f = member_internal_forces_3d(m, r, n_points=1)
                self.assertAlmostEqual(f[1][idx_m][0], exp_m0, delta=1e-6 * P * L)
                self.assertAlmostEqual(f[1][idx_v][0], -P, delta=1e-6 * P)
                self.assertAlmostEqual(f[8][idx_m][1], 0.0, delta=1e-6 * P * L)     # نوک آزاد
                self.assertAlmostEqual(f[8][idx_v][1], -P, delta=1e-6 * P)           # dM/dx = V

    def test_axial_tension_positive(self):
        m = _beam(4, "axial")
        m.add_nodal_load(5, fx=500.0)
        r = solve_space_frame(m)
        f = member_internal_forces_3d(m, r, n_points=1)
        self.assertAlmostEqual(f[1]["N"][0], 500.0, delta=1e-6)


class DynamicBendingConventionAndConvergenceTest(unittest.TestCase):

    def test_xy_plane_end_moment_mz_and_shear_vy(self):
        errs = {n: _bending_errors(n, "xy") for n in (8, 16, 32)}
        em8, ev8, _ = errs[8]
        em16, ev16, _ = errs[16]
        em32, ev32, _ = errs[32]
        # لنگر انتهایی Mz: خطای مرتبهٔ دوم (کاهش ~۴ برابر با دوبرابرشدن المان‌ها)
        self.assertLess(em8, 6e-3)
        self.assertLess(em32, 4e-4)
        self.assertLess(em16 / em8, 0.5)
        self.assertLess(em32 / em16, 0.5)
        # برش انتهایی Vy: خطای مرتبهٔ اول
        self.assertLess(ev8, 0.2)
        self.assertLess(ev32, 0.05)
        self.assertLess(ev16 / ev8, 0.6)
        self.assertLess(ev32 / ev16, 0.6)

    def test_xz_plane_end_moment_my_and_shear_vz(self):
        errs = {n: _bending_errors(n, "xz") for n in (8, 16, 32)}
        em8, ev8, _ = errs[8]
        em16, ev16, _ = errs[16]
        em32, ev32, _ = errs[32]
        self.assertLess(em8, 6e-3)
        self.assertLess(em32, 4e-4)
        self.assertLess(em16 / em8, 0.5)
        self.assertLess(em32 / em16, 0.5)
        self.assertLess(ev8, 0.2)
        self.assertLess(ev32, 0.05)
        self.assertLess(ev16 / ev8, 0.6)
        self.assertLess(ev32 / ev16, 0.6)

    def test_mid_element_shear_converges_faster_than_end_value(self):
        """برش میانی المان (مقدار ثابت المان در برابر برش پیوستهٔ وسط) باید مرتبهٔ دوم همگرا شود."""
        _, _, vm8 = _bending_errors(8, "xy")
        _, _, vm16 = _bending_errors(16, "xy")
        self.assertLess(vm16 / vm8, 0.35)


class DynamicTorsionAndAxialTest(unittest.TestCase):

    def test_torsion_mid_element_converges(self):
        e4, e8, e16 = (_torsion_mid_error(n) for n in (4, 8, 16))
        self.assertLess(e4, 1e-1)
        self.assertLess(e16, 6e-3)
        self.assertLess(e8 / e4, 0.4)
        self.assertLess(e16 / e8, 0.4)

    def test_axial_mid_element_converges(self):
        e4, e8, e16 = (_axial_mid_error(n) for n in (4, 8, 16))
        self.assertLess(e4, 1e-1)
        self.assertLess(e16, 6e-3)
        self.assertLess(e8 / e4, 0.4)
        self.assertLess(e16 / e8, 0.4)


class DynamicEquilibriumAndEndActionMappingTest(unittest.TestCase):

    def _run(self, damping=0.05):
        n = 8
        model = _beam(n, "xy")
        dt = 2.0e-4
        steps = 401
        record = tuple(math.sin(2.0 * math.pi * 6.0 * k * dt) for k in range(steps))
        res = solve_space_frame_time_history(model, GroundMotion(dt, {"Y": record}), damping=damping)
        return model, res

    def test_output_i_end_actions_match_element_stiffness(self):
        """نیروهای انتهای i خروجی = نگاشت قرارداد روی q = k_local·T·u (بدون بار عضو)."""
        model, res = self._run()
        data = _element_data(model)
        worst = scale = 0.0
        for mid, (ni, nj, k_loc, T, _kg) in data.items():
            for k in range(len(res.t)):
                u_glob = list(res.displacements[ni][k]) + list(res.displacements[nj][k])
                u_loc = [sum(T[r][c] * u_glob[c] for c in range(12)) for r in range(12)]
                q = [sum(k_loc[r][c] * u_loc[c] for c in range(12)) for r in range(6)]
                row = res.member_end_forces[mid]["i"][k]
                expected = (-q[0], q[1], q[2], -q[3], -q[4], -q[5])
                for a, b in zip(row, expected):
                    worst = max(worst, abs(a - b))
                scale = max(scale, max(abs(v) for v in expected))
        self.assertLess(worst, 1e-9 * max(scale, 1.0))

    def test_free_node_dynamic_equilibrium(self):
        """M a_مطلق + C v + K u = 0 در هر درجهٔ آزاد و هر گام؛ K از مجموع المان‌ها، M از ماتریس جرم."""
        model, res = self._run()
        M, node_ids = assemble_mass_matrix(model)
        data = _element_data(model)
        ndof = len(M)
        pos = {nid: k for k, nid in enumerate(node_ids)}

        def gdofs(nid):
            return [6 * pos[nid] + c for c in range(6)]

        K = [[0.0] * ndof for _ in range(ndof)]
        for ni, nj, _kl, _T, kg in data.values():
            dofs = gdofs(ni) + gdofs(nj)
            for a in range(12):
                for b in range(12):
                    K[dofs[a]][dofs[b]] += kg[a][b]

        alpha, beta = res.rayleigh_mass, res.rayleigh_stiffness
        # قیود مدل xy: گرهٔ ۱ کامل؛ سایر گره‌ها uz، rx، ry مقیّد (اندیس‌های ۲، ۳، ۴)
        restrained = set(range(6))
        for nid in node_ids[1:]:
            restrained.update(6 * pos[nid] + c for c in (2, 3, 4))
        free_dofs = [d for d in range(ndof) if d not in restrained]
        worst = scale = 0.0
        for k in range(len(res.t)):
            u = [0.0] * ndof
            v = [0.0] * ndof
            a = [0.0] * ndof
            for nid in node_ids:
                g = gdofs(nid)
                for c in range(6):
                    u[g[c]] = res.displacements[nid][k][c]
                    v[g[c]] = res.velocities[nid][k][c]
                    a[g[c]] = res.absolute_accelerations[nid][k][c]
            Ma = _mat_vec(M, a)
            Mv = _mat_vec(M, v)
            Kv = _mat_vec(K, v)
            Ku = _mat_vec(K, u)
            for d in free_dofs:
                resid = Ma[d] + alpha * Mv[d] + beta * Kv[d] + Ku[d]
                worst = max(worst, abs(resid))
                scale = max(scale, abs(Ma[d]), abs(Ku[d]))
        self.assertLess(worst, 1e-6 * max(scale, 1.0))


if __name__ == "__main__":
    unittest.main()
