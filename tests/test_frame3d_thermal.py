"""تست‌های مستقل بارهای حرارتی عضو در Frame3D.

قرارداد علامت‌ها و واحدها (ثابت):
    واحدها: دما بر حسب K؛ α بر حسب 1/K؛ گرادیان بر حسب K/m؛ بقیهٔ واحدها سازگار (مثلاً N، m، Pa).
    dT_mean > 0 یعنی گرم‌شدن. تنش حرارتی σ_T = −E·α·T(y,z).
    gy = dT/dy و gz = dT/dz در جهت محلی عضو. برای مقطعی با وجه‌های z = ±h/2:
        gz = (T_بالا − T_پایین)/h.
    نیروی محوری N کشش مثبت؛ M_z، M_y طبق قرارداد نیروهای داخلی سه‌بعدی؛ q انتهایی کنش گره بر عضو.
    مرجع‌ها از تعریف تنش و جابه‌جایی‌های آزاد (بدون بار مکانیکی) استخراج شده‌اند.

محدودیت‌ها: تغییر دمای متغیر در طول عضو، گرادیان غیرخطی در مقطع، و تنش‌های پسماند پشتیبانی نمی‌شوند.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_thermal.py" -v
"""

import math
import unittest

from structpin.fem.frame3d import solve_space_frame
from structpin.fem.internal_forces_3d import member_internal_forces_3d
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError

E, NU, ALPHA = 2.0e11, 0.3, 1.2e-5
A, IY, IZ, J = 0.01, 2.0e-5, 5.0e-5, 3.0e-5
L = 3.0


def _model(alpha=ALPHA):
    m = SpaceModel("th")
    m.add_material("s", E, NU, alpha)
    m.add_section("S", A, IY, IZ, J)
    return m


def _cantilever(**thermal):
    m = _model()
    m.add_node(1, 0.0, 0.0, 0.0)
    m.add_node(2, L, 0.0, 0.0)
    m.add_member(1, 1, 2, "s", "S")
    m.add_restraint(1, True, True, True, True, True, True)
    m.add_member_thermal(1, **thermal)
    return m


def _rel(test, actual, expected, rel=1e-9, abs_tol=1e-12):
    test.assertTrue(
        math.isclose(actual, expected, rel_tol=rel, abs_tol=abs_tol),
        msg=f"actual={actual!r} expected={expected!r}",
    )


class FreeExpansionTest(unittest.TestCase):
    """عضو آزاد (طره): انبساط آزاد بدون نیروی داخلی یا واکنش."""

    def test_uniform_temperature_free_expansion_equals_alpha_dT_L(self):
        dT = 50.0
        r = solve_space_frame(_cantilever(dT_mean=dT))
        _rel(self, r.displacements[2][0], ALPHA * dT * L)
        self.assertAlmostEqual(r.displacements[2][1], 0.0, places=12)

    def test_free_expansion_has_no_axial_force_or_reaction(self):
        m = _cantilever(dT_mean=50.0)
        r = solve_space_frame(m)
        f = member_internal_forces_3d(m, r, n_points=4)[1]
        for N in f["N"]:
            self.assertAlmostEqual(N, 0.0, delta=1e-6)
        for k in range(6):
            self.assertAlmostEqual(r.reactions[1][k], 0.0, delta=1e-6)

    def test_free_curvature_from_gradient_tip_deflection_and_rotation(self):
        """گرادیان dT/dy = gy بدون قید: انحنای آزاد κ = α·gy، نوک: δ = α·gy·L²/2، θ = α·gy·L."""
        gy = 100.0
        r = solve_space_frame(_cantilever(gy=gy))
        _rel(self, abs(r.displacements[2][1]), ALPHA * gy * L ** 2 / 2)
        _rel(self, abs(r.displacements[2][5]), ALPHA * gy * L)
        self.assertLess(r.displacements[2][1] * gy, 0.0)  # وجه گرم‌تر (y>0) بیشتر انبساط می‌یابد و عضو به سمت سرد خم می‌شود


class RestrainedMemberTest(unittest.TestCase):
    """عضو مقید در دو سر: نیروی محوری و لنگر حرارتی ثابت."""

    def _fixed_fixed(self, **thermal):
        m = _model()
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, L, 0.0, 0.0)
        m.add_member(1, 1, 2, "s", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_restraint(2, True, True, True, True, True, True)
        m.add_member_thermal(1, **thermal)
        return m

    def test_uniform_temperature_restrained_axial_force_is_minus_EA_alpha_dT(self):
        dT = 50.0
        m = self._fixed_fixed(dT_mean=dT)
        r = solve_space_frame(m)
        f = member_internal_forces_3d(m, r, n_points=4)[1]
        for N in f["N"]:
            _rel(self, N, -E * A * ALPHA * dT)  # تراکم هنگام گرم‌شدن مقید
        _rel(self, r.reactions[1][0], E * A * ALPHA * dT)
        _rel(self, r.reactions[2][0], -E * A * ALPHA * dT)
        self.assertAlmostEqual(r.displacements[2][0], 0.0, places=12)

    def test_gradient_restrained_end_moment_is_E_alpha_gy_Iz(self):
        gy = 100.0
        m = self._fixed_fixed(gy=gy)
        r = solve_space_frame(m)
        M_exact = E * ALPHA * gy * IZ
        f = member_internal_forces_3d(m, r, n_points=4)[1]
        for Mz in f["Mz"]:
            _rel(self, abs(Mz), M_exact)  # لنگر ثابت در طول عضو
        _rel(self, abs(r.reactions[1][5]), M_exact)
        self.assertAlmostEqual(r.displacements[2][5], 0.0, places=12)


class SimplySupportedThermalTest(unittest.TestCase):
    """تیر دوسر ساده (تعیین‌پذیر): تغییر دمای یکنواخت آزادانه و انحنای آزاد بدون واکنش."""

    def _ss(self, mesh, **thermal):
        m = _model()
        for k in range(mesh + 1):
            m.add_node(k + 1, L * k / mesh, 0.0, 0.0)
        for k in range(mesh):
            m.add_member(k + 1, k + 1, k + 2, "s", "S")
        m.add_member_thermal(1, **thermal) if mesh == 1 else None
        if mesh > 1:
            for k in range(mesh):
                m.add_member_thermal(k + 1, **thermal)
        m.add_restraint(1, ux=True, uy=True, uz=True, rx=True)
        m.add_restraint(mesh + 1, uy=True, uz=True)
        return m

    def test_simply_supported_uniform_temperature_expands_freely(self):
        dT = 40.0
        m = self._ss(1, dT_mean=dT)
        r = solve_space_frame(m)
        _rel(self, r.displacements[2][0], ALPHA * dT * L)
        for k in range(6):
            self.assertAlmostEqual(r.reactions[1][k] + r.reactions[2][k], 0.0, delta=1e-6)
        self.assertAlmostEqual(r.reactions[1][0], 0.0, delta=1e-6)

    def test_simply_supported_gradient_midspan_deflection_is_alpha_gy_L2_over_8(self):
        """تیر ساده با انحنای آزاد κ = α·gy: میان‌دهانه δ = κL²/8 و عکس‌العمل‌ها صفر."""
        gy = 100.0
        mesh = 4
        m = self._ss(mesh, gy=gy)
        r = solve_space_frame(m)
        mid = mesh // 2 + 1
        _rel(self, abs(r.displacements[mid][1]), ALPHA * gy * L ** 2 / 8)
        for nid in (1, mesh + 1):
            self.assertAlmostEqual(r.reactions[nid][1], 0.0, delta=1e-6)


class ThermalLimitationAndValidationTest(unittest.TestCase):

    def test_negative_dT_reverses_the_sign_of_the_restrained_force(self):
        m = SpaceModel("neg")
        m.add_material("s", E, NU, ALPHA)
        m.add_section("S", A, IY, IZ, J)
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, L, 0.0, 0.0)
        m.add_member(1, 1, 2, "s", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_restraint(2, True, True, True, True, True, True)
        m.add_member_thermal(1, dT_mean=-30.0)
        r = solve_space_frame(m)
        f = member_internal_forces_3d(m, r, n_points=2)[1]
        _rel(self, f["N"][0], E * A * ALPHA * 30.0)  # کشش هنگام سرد شدن مقید

    def test_zero_alpha_gives_no_thermal_effect(self):
        m = _model(alpha=0.0)
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, L, 0.0, 0.0)
        m.add_member(1, 1, 2, "s", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        m.add_member_thermal(1, dT_mean=100.0, gy=50.0)
        r = solve_space_frame(m)
        self.assertAlmostEqual(r.displacements[2][0], 0.0, places=12)

    def test_nonfinite_alpha_or_temperature_is_rejected(self):
        for bad in (float("nan"), float("inf")):
            with self.subTest(value=bad):
                m = _model(alpha=bad)
                m.add_node(1, 0.0, 0.0, 0.0)
                m.add_node(2, L, 0.0, 0.0)
                m.add_member(1, 1, 2, "s", "S")
                m.add_restraint(1, True, True, True, True, True, True)
                with self.assertRaises(ModelError):
                    solve_space_frame(m)
        m = _cantilever(dT_mean=float("nan"))
        with self.assertRaises(ModelError):
            solve_space_frame(m)

    def test_thermal_load_on_missing_member_is_rejected(self):
        m = _cantilever(dT_mean=10.0)
        m.add_member_thermal(99, dT_mean=5.0)
        with self.assertRaises(ModelError):
            solve_space_frame(m)


class ThermalInCombinationsTest(unittest.TestCase):
    """بار حرارتی در LoadCase/LoadCombination: جمع آثار خطی با بار مکانیکی."""

    def test_thermal_and_mechanical_cases_superpose_linearly(self):
        from structpin.services.load_combinations_3d import LoadCase, LoadCombination, analyze_combinations
        base = SpaceModel("cmb")
        base.add_material("s", E, NU, ALPHA)
        base.add_section("S", A, IY, IZ, J)
        base.add_node(1, 0.0, 0.0, 0.0)
        base.add_node(2, L, 0.0, 0.0)
        base.add_member(1, 1, 2, "s", "S")
        base.add_restraint(1, True, True, True, True, True, True)
        cases = [
            LoadCase("Heat", thermal=((1, 40.0, 0.0, 0.0),)),
            LoadCase("Tip", nodal=((2, 0.0, 0.0, 1000.0, 0.0, 0.0, 0.0),)),
        ]
        combos = [
            LoadCombination("C1", (("Heat", 1.0), ("Tip", 1.0))),
            LoadCombination("C2", (("Heat", 1.5), ("Tip", -0.5))),
        ]
        res = analyze_combinations(base, cases, combos)
        heat_ux = ALPHA * 40.0 * L
        tip_uz = 1000.0 * L ** 3 / (3 * E * IY)
        _rel(self, res["C1"].displacements[2][0], heat_ux, rel=1e-9, abs_tol=1e-12)
        _rel(self, res["C1"].displacements[2][2], tip_uz, rel=1e-9)
        _rel(self, res["C2"].displacements[2][0], 1.5 * heat_ux, rel=1e-9)
        _rel(self, res["C2"].displacements[2][2], -0.5 * tip_uz, rel=1e-9)


if __name__ == "__main__":
    unittest.main()
