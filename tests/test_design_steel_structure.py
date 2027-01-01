"""آزمون‌های ساختاری لایهٔ طراحی فولاد و قرارداد ماژول‌های ظرفیت.

این آزمون‌ها هیچ ضابطهٔ آیین‌نامه‌ای را محاسبه نمی‌کنند. هدف:
- مدل مقطع و مصالح منبع، واحد، وضعیت تأیید و کامل بودن را نگه می‌دارند،
- داده آزمایشی با داده معتبر مخلوط نمی‌شود،
- ماژول‌های ظرفیت پیش از تأیید ویرایش هرگز مقدار تولید نمی‌کنند،
- در کد طراحی و آیین‌نامه هیچ عدد ثابت (غیر از ۰ و ۱) وجود ندارد تا ضابطه‌ای پنهان نشود.
"""

import ast
import pathlib
import unittest

from structpin.codes import ProjectCodePolicy, CodeRegistry, LifecycleStatus, NotVerified, ParameterRecord, SourceRef
from structpin.codes.states import VerificationStatus
from structpin.design.steel.interfaces import (
    CapacityResult,
    DesignContext,
    UnimplementedCapacityModule,
)
from structpin.design.steel.gate import bind_non_code, bind_synthetic, bind_official, PropertyOrigin, require_official
from structpin.design.steel.materials import REQUIRED_MATERIAL_PROPERTIES, SteelGrade
from structpin.design.steel.sections import REQUIRED_SECTION_PROPERTIES, SectionRecord

ROOT = pathlib.Path(__file__).resolve().parents[1] / "src" / "structpin"
import codes_fixtures as fx
HASH = fx.HASH_SRC
SRC = fx.OFFICIAL


def _canonical_unit(name):
    """واحد متعارف تعریف‌شدهٔ خاصیت: هر مقدار آزمایشی باید بعد درست داشته باشد (G-04)."""
    from structpin.quantities import QUANTITIES, property_def
    return QUANTITIES[property_def(name).quantity].canonical


def _user(name, value):
    """ورودی کاربر: غیرآیین‌نامه‌ای و غیررسمی، با واحد متعارف خاصیت."""
    return bind_non_code(name=name, value=value, unit=_canonical_unit(name), origin=PropertyOrigin.USER,
                         label="[تست] ورودی کاربر")


def _synthetic(name, value):
    """داده آزمایشی: برچسب با پیشوند synthetic. شروع می‌شود؛ هرگز در محاسبه پذیرفته نیست."""
    return bind_synthetic(name=name, value=value, unit=_canonical_unit(name), label="synthetic.test-data")


class SectionModelTest(unittest.TestCase):

    def test_new_section_reports_all_required_properties_missing(self):
        sec = SectionRecord("S1", "rolled", "[تست] کاتالوگ")
        self.assertEqual(sorted(sec.missing()), sorted(REQUIRED_SECTION_PROPERTIES))
        self.assertFalse(sec.is_complete())

    def test_unknown_property_and_bad_kind_rejected(self):
        with self.assertRaises(ValueError):
            SectionRecord("S1", "wrong", "x")
        sec = SectionRecord("S1", "rolled", "x", is_test_data=True)
        with self.assertRaises(ValueError):
            sec.set_property("NotAProperty", _synthetic("NotAProperty", 1.0))

    def test_test_and_real_data_cannot_be_mixed(self):
        sec = SectionRecord("S1", "rolled", "x", is_test_data=True)
        with self.assertRaises(ValueError):
            sec.set_property("A", _user("A", 1.0))

    def test_section_cannot_change_test_data_flag_after_storing_properties(self):
        synthetic_section = SectionRecord("Sx", "rolled", "x", is_test_data=True)
        synthetic_section.set_property("A", _synthetic("A", 1.0))
        synthetic_section.is_test_data = False
        with self.assertRaises(ValueError):
            synthetic_section.set_property("Iy", _user("Iy", 1.0))

        user_section = SectionRecord("Su", "rolled", "x")
        user_section.set_property("A", _user("A", 1.0))
        user_section.is_test_data = True
        with self.assertRaises(ValueError):
            user_section.set_property("Iy", _synthetic("Iy", 1.0))

    def test_unverified_property_is_readable_but_never_accepted_by_a_code_check(self):
        sec = SectionRecord("S2", "built_up", "[تست] طرح ورق", is_test_data=False)
        stored = _user("A", 1.0)
        sec.set_property("A", stored)
        self.assertEqual(sec.get("A"), 1.0)                # برچسب غیرآیین‌نامه‌ای دارد
        self.assertEqual(sec.properties["A"].origin, "user")   # توصیف، نه مقدار
        with self.assertRaises(NotVerified):
            require_official([stored], None, None, None)

    def test_complete_section_requires_every_property(self):
        sec = SectionRecord("S3", "rolled", "x", is_test_data=True)
        for name in REQUIRED_SECTION_PROPERTIES:
            sec.set_property(name, _synthetic(name, 1.0))
        self.assertTrue(sec.is_complete())
        self.assertEqual(sec.missing(), [])


class MaterialModelTest(unittest.TestCase):

    def test_grade_lists_missing_required_properties(self):
        g = SteelGrade("[تست] گرید", "[تست] استاندارد")
        self.assertEqual(sorted(g.missing()), sorted(REQUIRED_MATERIAL_PROPERTIES))

    def test_unknown_material_property_rejected(self):
        g = SteelGrade("[تست] گرید", "[تست] استاندارد")
        with self.assertRaises(ValueError):
            g.add("Poisson", _user("Poisson", 0.3))

    def test_synthetic_material_value_is_refused_and_missing_values_too(self):
        g = SteelGrade("[تست] گرید", "[تست] استاندارد", is_test_data=True)
        g.add("Fy", _synthetic("Fy", 1.0))
        with self.assertRaises(NotVerified):
            g.get("Fy")
        with self.assertRaises(NotVerified):
            g.get("Fu")

    def test_grade_rejects_mixing_synthetic_and_real_properties(self):
        grade = SteelGrade("[تست] گرید", "[تست] استاندارد", is_test_data=True)
        grade.add("Fy", _synthetic("Fy", 1.0))
        with self.assertRaises(ValueError):
            grade.add("Fu", _user("Fu", 1.0))
        self.assertNotIn("Fu", grade.properties)

    def test_grade_cannot_change_test_data_flag_after_storing_properties(self):
        synthetic_grade = SteelGrade("[تست]", "[تست]", is_test_data=True)
        synthetic_grade.add("Fy", _synthetic("Fy", 1.0))
        synthetic_grade.is_test_data = False
        with self.assertRaises(ValueError):
            synthetic_grade.add("Fu", _user("Fu", 1.0))

        user_grade = SteelGrade("[تست]", "[تست]")
        user_grade.add("Fy", _user("Fy", 1.0))
        user_grade.is_test_data = True
        with self.assertRaises(ValueError):
            user_grade.add("Fu", _synthetic("Fu", 1.0))
    def test_grade_rejects_official_properties_from_mixed_editions_atomically(self):
        def official_bound(code_id, name):
            reg = CodeRegistry()
            reg.add_family(code_id, "IR", "[تست]", "[تست]")
            edition_id = code_id + ".ed1"
            reg.add_edition(code_id, edition_id, "ed1", "edition", issued_date="2030-02-01",
                            effective_from="2030-02-01", source=SRC, is_test_data=False, methods=("LRFD",))
            reg.add_parameter(code_id, edition_id,
                              ParameterRecord(param_id=name, clause_ref="[تست]", value=1.0,
                                              unit=_canonical_unit(name)))
            policy = ProjectCodePolicy(code_id, "2030-06-01")
            fx.activate(reg, code_id, edition_id, actor="tester")
            fx.pin(policy, reg, code_id, edition_id, actor="tester")
            context = DesignContext.from_project(policy, reg, code_id, "LRFD")
            return bind_official(context, reg, policy, name=name, param_id=name)

        grade = SteelGrade("[تست] گرید", "[تست] استاندارد")
        fy = official_bound("test.steel.code.a", "Fy")
        fu = official_bound("test.steel.code.b", "Fu")
        grade.add("Fy", fy)
        with self.assertRaises(NotVerified):
            grade.add("Fu", fu)
        self.assertNotIn("Fu", grade.properties)
        self.assertEqual(grade.properties["Fy"].edition_id, fy.edition_id)


class GateNumericValidationTest(unittest.TestCase):

    def test_extreme_integer_tolerance_is_rejected_as_value_error(self):
        with self.assertRaises(ValueError):
            bind_non_code(
                name="A", value=1.0, unit="mm2", origin=PropertyOrigin.USER,
                label="[تست] مقدار", tolerance=10**1000,
            )


class CapacityContractTest(unittest.TestCase):

    def test_unimplemented_module_refuses_to_compute(self):
        mod = UnimplementedCapacityModule("steel.tension.yield")
        with self.assertRaises(NotVerified):
            mod.check(None, None, None, None)

    def test_capacity_result_ratio_and_positive_capacity(self):
        res = CapacityResult("chk", ("[تست] بند",), ("f1",), capacity=10.0, demand=5.0)
        self.assertAlmostEqual(res.ratio, 0.5)
        with self.assertRaises(ValueError):
            CapacityResult("chk", (), (), capacity=0.0, demand=1.0)
        for bad in (float("nan"), float("inf"), -float("inf"), 10**1000, True):
            with self.subTest(capacity=type(bad).__name__):
                with self.assertRaises(ValueError):
                    CapacityResult("chk", (), (), capacity=bad, demand=1.0)
            with self.subTest(demand=type(bad).__name__):
                with self.assertRaises(ValueError):
                    CapacityResult("chk", (), (), capacity=10.0, demand=bad)
        with self.assertRaises(ValueError):
            CapacityResult("chk", (), (), capacity=1e-308, demand=1e308)

    def test_design_context_requires_active_verified_edition(self):
        """S4 (G-05): a context exists only for a pinned, active, verified edition, and dies with a change."""
        reg = CodeRegistry()
        reg.add_family("d.code", "IR", "[تست]", "[تست]")
        reg.add_edition("d.code", "d.code.ed1", "ed1", "edition", issued_date="2030-02-01",
                        effective_from="2030-02-01", source=SRC, is_test_data=False,
                        methods=("[تست] روش",))
        p = ParameterRecord(param_id="d.v", clause_ref="[تست]", value=1.0, unit="-")
        reg.add_parameter("d.code", "d.code.ed1", p)
        policy = ProjectCodePolicy("D1", "2030-06-01")
        with self.assertRaises(NotVerified):
            DesignContext.from_project(policy, reg, "d.code", "[تست] روش")     # هنوز pin نشده
        fx.activate(reg, "d.code", "d.code.ed1", actor="t")
        fx.pin(policy, reg, "d.code", "d.code.ed1", actor="t")
        ctx = DesignContext.from_project(policy, reg, "d.code", "[تست] روش")
        self.assertEqual(ctx.require_verified(reg).edition_id, "d.code.ed1")
        reg.add_parameter("d.code", "d.code.ed1", ParameterRecord(param_id="d.w", clause_ref="[تست]", value=2.0, unit="-"))
        with self.assertRaises(NotVerified):
            ctx.require_verified(reg)                    # داده تغییر کرد؛ زمینهٔ قبلی معتبر نیست


class NoHiddenCodeConstantsTest(unittest.TestCase):
    """هیچ عدد ثابت آیین‌نامه‌ای در کد زیرساخت و طراحی وجود ندارد (به جز ۰ و ۱ برای منطق ساختاری)."""

    ALLOWED = {0, 1, 0.0, 1.0}
    # این مقادیر فقط در ماژول هندسهٔ خالص مجازند؛ آن‌ها هویت‌های ریاضی‌اند، نه ضرایب طراحی.
    GEOMETRY_IDENTITIES = {2.0, 3.0, 4.0, 12.0, 24.0, 64.0}

    def _numeric_constants(self, path):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        allowed = set(self.ALLOWED)
        if path.as_posix().endswith("design/concrete/geometry.py"):
            allowed.update(self.GEOMETRY_IDENTITIES)
        if path.as_posix().endswith("design/concrete/moment_curvature.py"):
            # Solver controls only; these are not code coefficients or resistance factors.
            allowed.update({0.5, 1e-6, 100})
        if path.as_posix().endswith("design/concrete/meshing.py"):
            # Geometric quadrature, subdivision and numerical comparison controls only.
            allowed.update({2.0, 3.0, 4, 6, 1e-10, 64.0, 1e-3})
        if path.as_posix().endswith("design/concrete/section_equilibrium.py"):
            # 3x3 mechanics solver dimensions, pivot/line-search controls and tolerances.
            allowed.update({2, 3, 4, 16, 50, 64.0, 0.5, 1e-3})
        if path.as_posix().endswith("design/steel/weld_group_mechanics.py"):
            # Exact line-integral identities for a straight segment's second moments.
            allowed.update({2.0, 3.0})
        if path.as_posix().endswith("design/steel/bolt_group_mechanics.py"):
            # 3x3 rigid-plate mechanics system and its pivoting/geometry constants.
            allowed.update({2.0, 3, 4, 64.0})
        if path.as_posix().endswith("design/steel/connection_geometry.py"):
            # Pure geometric identities for radii, centre spacing and planar coordinates.
            allowed.update({2.0})
        if path.as_posix().endswith("design/steel/weld_group_out_of_plane.py"):
            # Exact straight-line integration identities and scaled-pivot tolerance.
            allowed.update({0.0, 0.5, 1.0, 2.0, 3.0, 4.0, 2, 3, 4, 5, 6, 1e-12})
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
                    and not isinstance(node.value, bool) and node.value not in allowed:
                found.append((node.lineno, node.value))
        return found

    def test_codes_and_design_sources_have_no_numeric_provisions(self):
        files = list((ROOT / "codes").glob("*.py")) + list((ROOT / "design").rglob("*.py"))
        self.assertTrue(files)
        offenders = {}
        for f in files:
            hits = self._numeric_constants(f)
            if hits:
                offenders[str(f.relative_to(ROOT))] = hits
        self.assertEqual(offenders, {})


if __name__ == "__main__":
    unittest.main()
