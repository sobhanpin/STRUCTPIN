"""ادغام اختیاری بازسازی نیروهای مقطع با تحلیل تاریخچهٔ زمانی Frame3D.

موارد:
    - section_positions=None: خروجی‌های قبلی کاملاً بدون تغییر و section_forces برابر None.
    - section_positions داده‌شده: بازسازی برای همهٔ اعضا، با همان نتیجهٔ تابع مستقل section_forces.
    - نیروهای انتهایی ذخیره‌شده (member_end_forces) و پاسخ‌های گره‌ای در هر دو حالت یکسان‌اند.
    - نقاط ابتدا (ξ=0)، انتها (ξ=1) و داخل عضو.
    - متادیتای روش و فرض‌ها، و ورودی‌های نامعتبر.
"""

import math
import unittest
from unittest import mock

try:
    import tests.test_frame3d_internal_forces_dynamic as B
except ImportError:  # اجرا با discover -s tests
    import test_frame3d_internal_forces_dynamic as B

from structpin.fem.frame3d_section_forces import METHOD, section_forces
import structpin.fem.frame3d_time_history as TH
from structpin.fem.frame3d_time_history import GroundMotion, solve_space_frame_time_history

L = B.L
N_EL = 8


def _pulse_run(section_positions=None):
    dt = 0.002
    steps = 201
    record = tuple(math.sin(2.0 * math.pi * 2.0 * k * dt) for k in range(steps))
    return solve_space_frame_time_history(
        B._beam(N_EL, "xy"), GroundMotion(dt, {"Y": record}), damping=0.05,
        section_positions=section_positions,
    )


class DefaultBehaviourUnchangedTest(unittest.TestCase):

    def test_none_gives_no_section_output_and_same_fields_as_positions_run(self):
        base = _pulse_run(None)
        with_sec = _pulse_run((0.0, 0.5, 1.0))
        self.assertIsNone(base.section_forces)
        self.assertIsNotNone(with_sec.section_forces)
        self.assertEqual(base.t, with_sec.t)
        self.assertEqual(base.displacements, with_sec.displacements)
        self.assertEqual(base.velocities, with_sec.velocities)
        self.assertEqual(base.absolute_accelerations, with_sec.absolute_accelerations)
        self.assertEqual(base.reactions, with_sec.reactions)
        self.assertEqual(base.member_end_forces, with_sec.member_end_forces)
        self.assertEqual(base.extrema, with_sec.extrema)
        self.assertEqual(base.warnings, with_sec.warnings)

    def test_result_has_no_model_reference(self):
        base = _pulse_run(None)
        self.assertFalse(hasattr(base, "model"))


class SectionIntegrationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.positions = (0.0, 0.5, 1.0)
        cls.result = _pulse_run(cls.positions)
        cls.model = B._beam(N_EL, "xy")

    def test_all_members_have_series_matching_standalone_function(self):
        self.assertEqual(set(self.result.section_forces), set(self.model.members))
        plain = _pulse_run(None)
        for mid in self.model.members:
            direct = section_forces(plain, self.model, mid, self.positions)
            integrated = self.result.section_forces[mid]
            for name in ("N", "Vy", "Vz", "T", "My", "Mz"):
                self.assertEqual(integrated.values[name], direct.values[name], msg=f"member {mid} {name}")

    def test_start_point_moment_equals_stored_end_action(self):
        """ξ = 0: Mz برابر لنگر انتهایی ذخیره‌شدهٔ i است (بدون تغییر قرارداد)."""
        series = self.result.section_forces[3]
        for k in range(len(self.result.t)):
            self.assertAlmostEqual(series.values["Mz"][k][0],
                                   self.result.member_end_forces[3]["i"][k][5], delta=1e-12)

    def test_interior_and_end_points_agree_with_closed_form_beam(self):
        """ξ = 0، ۰٫۵ و ۱ با تیر طرهٔ تحلیلی در نوسان آزاد (شرط اولیه مود اول)."""
        res, omega, c, ei = B._bending_run(N_EL, "xy")
        model = B._beam(N_EL, "xy")
        sf_all = {e: section_forces(res, model, e, self.positions) for e in range(1, N_EL + 1)}
        scale = 0.0
        err = 0.0
        for e in range(1, N_EL + 1):
            sf = sf_all[e]
            for k, t in enumerate(res.t):
                for p, s in enumerate(self.positions):
                    x = L * (e - 1) / N_EL + s * L / N_EL
                    _f, _f1, f2, _f3 = B._f_and_derivs(x)
                    m_ex = ei * c * f2 * math.cos(omega * t)
                    err = max(err, abs(sf.values["Mz"][k][p] - m_ex))
                    scale = max(scale, abs(m_ex))
        self.assertLess(err / scale, 6e-3)

    def test_metadata_is_recorded(self):
        series = self.result.section_forces[1]
        self.assertEqual(series.method, METHOD)
        self.assertEqual(METHOD, "inertia-recovery-v1")
        self.assertTrue(any("۱۲" in note or "12" in note for note in series.assumptions))
        self.assertTrue(any("لنگر" in note for note in series.assumptions))

    def test_invalid_positions_rejected(self):
        with self.assertRaises(ValueError):
            _pulse_run(())
        with self.assertRaises(ValueError):
            _pulse_run((0.2, 1.2))
        with self.assertRaises(ValueError):
            _pulse_run((float("nan"),))


class InvalidPositionFailsBeforeSolverTest(unittest.TestCase):

    def test_invalid_positions_raise_before_assembly_or_solve(self):
        """ورودی نامعتبر باید پیش از مونتاژ و حل‌گر رد شود."""
        dt = 0.002
        record = tuple(0.0 for _ in range(10))
        for bad in ((), (0.2, 1.5), (float("nan"),), (-0.1,)):
            with self.subTest(bad=bad):
                with mock.patch.object(TH, "assemble_space_frame_stiffness",
                                       side_effect=AssertionError("solver must not run")) as asm, \
                     mock.patch.object(TH, "solve_space_frame_modal",
                                       side_effect=AssertionError("modal must not run")) as modal:
                    with self.assertRaises(ValueError):
                        solve_space_frame_time_history(
                            B._beam(N_EL, "xy"), GroundMotion(dt, {"Y": record}),
                            section_positions=bad)
                    asm.assert_not_called()
                    modal.assert_not_called()



if __name__ == "__main__":
    unittest.main()
