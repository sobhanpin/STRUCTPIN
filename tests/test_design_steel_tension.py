"""آزمون‌های بنیاد کشش فولاد (Stage 2).

هیچ ضابطهٔ آیین‌نامه‌ای در این فایل نیست و هیچ مقدار آیین‌نامه‌ای ساخته نمی‌شود.

داده‌های آزمایشی:
- فرمول‌های «تست ساختاری» فقط در رجیستری ساختگی همین فایل ثبت می‌شوند، با بند «[تست]»، و با شکل
  ضرب ساده (Fy·A و Fu·A) فقط برای سنجش مسیر دروازه، واحدها و سابقه. آن‌ها هیچ ضابطه، ضریب، یا حالت
  حدی واقعی نیستند و هیچ‌جا به‌عنوان نتیجهٔ آیین‌نامه‌ای گزارش نمی‌شوند.
- مقادیر (A=1000 mm²، Fy=250 MPa، Fu=400 MPa) فقط برای بررسی واحد و منطق حداقل‌گیری هستند.
- رجیستری تولیدی هیچ فرمولی ندارد؛ آزمون‌های «وضعیت تولیدی» این را می‌سنجند.
"""

import ast
import dataclasses
import json
import pathlib
import unittest

import codes_fixtures as fx
from structpin.codes import CodeRegistry, ParameterRecord, ProjectCodePolicy
from structpin.codes.formulas import FormulaRecord, Variable
from structpin.codes.records import strict_json
from structpin.codes.states import NotVerified
from structpin.design.steel.gate import (
    PropertyOrigin, bind_non_code, bind_official, bind_synthetic, verify_gated_result,
)
from structpin.design.steel.interfaces import CapacityResult, DesignContext
from structpin.design.steel.materials import SteelGrade
from structpin.design.steel.sections import SectionRecord
from structpin.design.steel.tension import (
    DEMAND_PROPERTY, GROSS_YIELDING, LIMIT_STATES, NET_RUPTURE, STATUS_COMPUTED, STATUS_NOT_VERIFIABLE,
    TENSION_CHECK_ID, TENSION_FORMULA_IDS, TensionComponent, TensionModule, VERDICT_EXCEEDS,
    VERDICT_NOT_VERIFIABLE, VERDICT_WITHIN, assemble_report, run_tension_check, verify_tension_report,
)
from structpin.units import UnitError

CODE, EID = "tension.test.code", "tension.test.code.ed1"
METHOD = "[تست] روش"
CLAUSE = "[تست] بند"
GROSS_FID = TENSION_FORMULA_IDS[GROSS_YIELDING]
NET_FID = TENSION_FORMULA_IDS[NET_RUPTURE]
ROOT = pathlib.Path(__file__).resolve().parents[1] / "src" / "structpin"


def _mul(a, b):
    return {"op": "mul", "left": {"op": "var", "name": a}, "right": {"op": "var", "name": b}}


def _register_test_formula(reg, fid, expr, variables):
    """فرمول ساختاری تست: فقط ثبت. بازبینی پس از فعال‌سازی (احراز منبع) انجام می‌شود."""
    formula = FormulaRecord(
        formula_id=fid, code_id=CODE, edition_id=EID, clause_ref=CLAUSE, output_name="[تست] خروجی",
        output_unit="N", variables=tuple(variables), expression_json=json.dumps(expr, sort_keys=True),
        conditions=(), assumptions=("[تست] ساختار، نه ضابطه",), source_sha256=fx.HASH_SRC, is_test_data=False,
    )
    reg.register_formula(CODE, EID, formula, actor="t", reason="[تست] ساختار")


def _review_test_formula(reg, fid):
    text = reg.formula_review_payload_for(CODE, EID, fid, actor=fx.REVIEWER_ID,
                                          verified_at=fx.REVIEW_STAMP, source_page="1")
    reg.review_formula(CODE, EID, fid, actor=fx.REVIEWER_ID, verified_at=fx.REVIEW_STAMP, source_page="1",
                       credential=(fx.REVIEWER_ID, fx.sign(fx.REVIEWER_ID, text)))


def _registry(formulas=("gross", "net"), *, review=True, fy=250.0):
    reg = CodeRegistry()
    fx.ensure_principals(reg)
    reg.add_family(CODE, "IR", "[تست]", "[تست]")
    reg.add_edition(CODE, EID, "[تست] ویرایش", "edition", issued_date="2030-02-01",
                    effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                    methods=(METHOD,), clauses=(CLAUSE,))
    for pid, value, unit in (("A", 1000.0, "mm2"), ("Fy", fy, "MPa"), ("Fu", 400.0, "MPa")):
        reg.add_parameter(CODE, EID, ParameterRecord(pid, "[تست] بند", value, unit))
    fids = []
    if "gross" in formulas:
        _register_test_formula(reg, GROSS_FID, _mul("Fy", "A"),
                               (Variable("Fy", "MPa", "input"), Variable("A", "mm2", "input")))
        fids.append(GROSS_FID)
    if "net" in formulas:
        _register_test_formula(reg, NET_FID, _mul("Fu", "A"),
                               (Variable("Fu", "MPa", "input"), Variable("A", "mm2", "input")))
        fids.append(NET_FID)
    fx.activate(reg, CODE, EID)                       # احراز منبع و تأیید پارامترها
    if review:
        for fid in fids:
            _review_test_formula(reg, fid)
    policy = ProjectCodePolicy("TENSION-T", "2030-06-01")
    fx.pin(policy, reg, CODE, EID, actor="u")
    return reg, policy


def _context(reg, policy):
    return DesignContext.from_project(policy, reg, CODE, METHOD)


def _section_and_grade(reg, policy, ctx, *, a=True, fy=True, fu=True, a_origin=None):
    section = SectionRecord("S-T", "rolled", "[تست] کاتالوگ")
    grade = SteelGrade("G-T", "[تست] استاندارد")
    if a:
        if a_origin is None:
            section.set_property("A", bind_official(ctx, reg, policy, name="A", param_id="A"))
        else:
            section.set_property("A", bind_non_code(name="A", value=1000.0, unit="mm2",
                                                    origin=a_origin, label="[تست] ورودی"))
    if fy:
        grade.add("Fy", bind_official(ctx, reg, policy, name="Fy", param_id="Fy"))
    if fu:
        grade.add("Fu", bind_official(ctx, reg, policy, name="Fu", param_id="Fu"))
    return section, grade


def _demand(kn):
    return bind_non_code(name=DEMAND_PROPERTY, value=kn, unit="kN", origin=PropertyOrigin.USER,
                         label="[تست] نیروی کششی")


def _run(reg, policy, ctx, demand, *, section=None, grade=None, states=LIMIT_STATES):
    if section is None or grade is None:
        section, grade = _section_and_grade(reg, policy, ctx)
    return run_tension_check(member_id="M-T", section=section, grade=grade, demand=demand,
                             context=ctx, registry=reg, policy=policy, limit_states=states)


class _FullFixture(unittest.TestCase):
    """رجیستری با هر دو فرمول تست بازبینی‌شده و زمینهٔ pin شده."""

    def setUp(self):
        self.reg, self.policy = _registry()
        self.ctx = _context(self.reg, self.policy)
        self.section, self.grade = _section_and_grade(self.reg, self.policy, self.ctx)


class InputValidationTest(_FullFixture):

    def test_demand_must_be_a_bound_value_with_the_expected_name(self):
        with self.assertRaises(ValueError):
            _run(self.reg, self.policy, self.ctx, 100.0, section=self.section, grade=self.grade)
        wrong = bind_non_code(name="Fy", value=1.0, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(ValueError):
            _run(self.reg, self.policy, self.ctx, wrong, section=self.section, grade=self.grade)

    def test_demand_unit_must_be_a_force_unit(self):
        with self.assertRaises(UnitError):
            bind_non_code(name=DEMAND_PROPERTY, value=100.0, unit="mm2", origin=PropertyOrigin.USER, label="[تست]")

    def test_compression_demand_is_refused(self):
        with self.assertRaises(ValueError):
            _run(self.reg, self.policy, self.ctx, _demand(-5.0))

    def test_synthetic_demand_is_refused(self):
        synthetic = bind_synthetic(name=DEMAND_PROPERTY, value=10.0, unit="kN", label="synthetic.demand")
        with self.assertRaises(NotVerified):
            _run(self.reg, self.policy, self.ctx, synthetic)

    def test_section_and_grade_types_are_checked(self):
        with self.assertRaises(ValueError):
            run_tension_check(member_id="M", section=None, grade=self.grade, demand=_demand(1.0),
                              context=self.ctx, registry=self.reg, policy=self.policy)

    def test_member_identifier_and_state_list_are_checked(self):
        with self.assertRaises(ValueError):
            run_tension_check(member_id=" ", section=self.section, grade=self.grade, demand=_demand(1.0),
                              context=self.ctx, registry=self.reg, policy=self.policy)
        with self.assertRaises(ValueError):
            _run(self.reg, self.policy, self.ctx, _demand(1.0), states=())
        with self.assertRaises(ValueError):
            _run(self.reg, self.policy, self.ctx, _demand(1.0), states=("bending",))
        with self.assertRaises(ValueError):
            _run(self.reg, self.policy, self.ctx, _demand(1.0), states=(GROSS_YIELDING, GROSS_YIELDING))


class GateEnforcementTest(_FullFixture):

    def test_direct_module_check_is_refused_outside_the_gate(self):
        """ورودی‌ها کامل و رسمی‌اند؛ تنها دروازه باید جلوی اجرا را بگیرد (نه نبود ورودی)."""
        from structpin.design.steel.gate import stored_bound
        inputs = {"A": stored_bound(self.section, "A"), "Fy": stored_bound(self.grade, "Fy"),
                  "Fu": stored_bound(self.grade, "Fu")}
        module = TensionModule(policy=self.policy, limit_states=LIMIT_STATES, inputs=inputs)
        with self.assertRaises(NotVerified) as ctx_err:
            module.check(None, _demand(1.0), self.ctx, self.reg)
        self.assertIn("دروازه", str(ctx_err.exception))
        self.assertEqual(module.components, ())

    def test_missing_or_wrong_context_is_refused(self):
        with self.assertRaises(NotVerified):
            run_tension_check(member_id="M", section=self.section, grade=self.grade, demand=_demand(1.0),
                              context=None, registry=self.reg, policy=self.policy)
        with self.assertRaises(NotVerified):
            run_tension_check(member_id="M", section=self.section, grade=self.grade, demand=_demand(1.0),
                              context="not a context", registry=self.reg, policy=self.policy)

    def test_context_cannot_be_constructed_directly(self):
        with self.assertRaises(TypeError):
            DesignContext(code_id=CODE, edition_id=EID, method=METHOD, data_sha256="0" * 64, source_sha256="0" * 64)

    def test_unpinned_project_cannot_create_a_context(self):
        fresh = ProjectCodePolicy("TENSION-U", "2030-06-01")
        with self.assertRaises(NotVerified):
            DesignContext.from_project(fresh, self.reg, CODE, METHOD)

    def test_a_computed_result_passes_the_gate_and_is_sealed(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        self.assertIsNotNone(report.gated_result)
        self.assertTrue(verify_gated_result(report.gated_result))
        self.assertEqual(report.gate_seal, report.gated_result.gate_seal)


class ProvenanceEnforcementTest(_FullFixture):

    def test_report_carries_the_gate_provenance_digest(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        self.assertEqual(report.provenance_digest, report.gated_result.provenance.digest)
        self.assertTrue(verify_tension_report(report))

    def test_forged_capacity_in_the_sealed_result_is_refused(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        forged = dataclasses.replace(report.gated_result, capacity=1.0)
        with self.assertRaises(NotVerified):
            verify_tension_report(dataclasses.replace(report, gated_result=forged))

    def test_changed_demand_after_sealing_is_refused(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        with self.assertRaises(NotVerified):
            verify_tension_report(dataclasses.replace(report, demand_N=1.0))

    def test_removed_or_copied_seal_is_refused(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        with self.assertRaises(NotVerified):
            verify_tension_report(dataclasses.replace(report, gate_seal=""))
        copied = CapacityResult(TENSION_CHECK_ID, (CLAUSE,), (GROSS_FID,), capacity=250000.0, demand=100000.0,
                                provenance=report.gated_result.provenance)
        with self.assertRaises(NotVerified):
            verify_tension_report(dataclasses.replace(report, gated_result=copied))

    def test_a_verdict_without_a_gated_result_is_refused(self):
        unverified = _run(*self._unverified_args())
        self.assertIsNone(unverified.gated_result)
        with self.assertRaises(NotVerified):
            verify_tension_report(dataclasses.replace(unverified, verdict=VERDICT_WITHIN))

    def test_unsealed_report_cannot_expose_a_computed_capacity_component(self):
        component = TensionComponent(GROSS_YIELDING, STATUS_COMPUTED, 123.0, "[تست] فرمول", CLAUSE, ())
        report = assemble_report(
            member_id="M-T", code_id=CODE, edition_id=EID, method=METHOD,
            date_basis="2030-06-01", limit_states=(GROSS_YIELDING,),
            components=(component,), demand_N=10.0,
        )
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        with self.assertRaises(NotVerified):
            verify_tension_report(report)

    def test_unsealed_report_cannot_expose_a_forged_governing_capacity(self):
        report = _run(*self._unverified_args())
        forged = dataclasses.replace(report, governing_capacity_N=1.0, dcr=0.1)
        with self.assertRaises(NotVerified):
            verify_tension_report(forged)

    def _unverified_args(self):
        reg, policy = _registry(formulas=())
        ctx = _context(reg, policy)
        return reg, policy, ctx, _demand(100.0)


class FormulaRefusalTest(unittest.TestCase):

    def test_missing_formulas_yield_not_verifiable_without_any_gate_run(self):
        reg, policy = _registry(formulas=())
        ctx = _context(reg, policy)
        section, grade = _section_and_grade(reg, policy, ctx)
        report = _run(reg, policy, ctx, _demand(100.0), section=section, grade=grade)
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        self.assertIsNone(report.gated_result)
        self.assertEqual(report.gate_seal, "")
        self.assertIsNone(report.dcr)
        for comp in report.components:
            self.assertEqual(comp.status, STATUS_NOT_VERIFIABLE)
            self.assertIsNone(comp.capacity_N)
            self.assertTrue(any("ثبت نشده" in r for r in comp.reasons))

    def test_unreviewed_formula_is_refused(self):
        reg, policy = _registry(formulas=("gross", "net"), review=False)
        ctx = _context(reg, policy)
        report = _run(reg, policy, ctx, _demand(100.0))
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        self.assertIsNone(report.gated_result)
        gross = [c for c in report.components if c.limit_state == GROSS_YIELDING][0]
        self.assertTrue(any("بازبینی" in r for r in gross.reasons))

    def test_one_missing_limit_state_blocks_every_computation(self):
        reg, policy = _registry(formulas=("gross",))
        ctx = _context(reg, policy)
        report = _run(reg, policy, ctx, _demand(100.0))
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        self.assertIsNone(report.gated_result)
        gross = [c for c in report.components if c.limit_state == GROSS_YIELDING][0]
        self.assertEqual(gross.status, STATUS_NOT_VERIFIABLE)
        self.assertIsNone(gross.capacity_N)
        self.assertTrue(any("اجرا نشد" in r for r in gross.reasons))

    def test_production_state_has_no_tension_formula_and_refuses(self):
        """رجیستری بدون هیچ فرمول (وضعیت تولیدی امروز) هیچ عددی نمی‌دهد."""
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family(CODE, "IR", "[تست]", "[تست]")
        reg.add_edition(CODE, EID, "[تست] ویرایش", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                        methods=(METHOD,), clauses=(CLAUSE,))
        ed = reg.get_edition(CODE, EID)
        self.assertEqual(ed.formulas, {})
        for fid in TENSION_FORMULA_IDS.values():
            self.assertNotIn(fid, ed.formulas)


class MissingOrUnverifiedPropertyTest(_FullFixture):

    def test_missing_section_property_is_not_verifiable(self):
        section, grade = _section_and_grade(self.reg, self.policy, self.ctx, a=False)
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0), section=section, grade=grade)
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        self.assertIsNone(report.gated_result)
        self.assertTrue(any("'A'" in r or "A" in r for c in report.components for r in c.reasons))

    def test_missing_grade_property_is_not_verifiable(self):
        section, grade = _section_and_grade(self.reg, self.policy, self.ctx, fy=False)
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0), section=section, grade=grade)
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        self.assertIsNone(report.gated_result)

    def test_user_supplied_section_area_is_never_accepted_as_official(self):
        section, grade = _section_and_grade(self.reg, self.policy, self.ctx, a_origin=PropertyOrigin.USER)
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0), section=section, grade=grade)
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        self.assertIsNone(report.gated_result)
        self.assertTrue(any("رسمی نیست" in r for c in report.components for r in c.reasons))

    def test_synthetic_test_section_is_never_computed(self):
        section = SectionRecord("S-SYN", "rolled", "[تست]", is_test_data=True)
        section.set_property("A", bind_synthetic(name="A", value=1000.0, unit="mm2", label="synthetic.area"))
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0), section=section, grade=self.grade)
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        self.assertIsNone(report.gated_result)


class ComputationTest(_FullFixture):
    """فقط با فرمول‌های تست ساختاری. آنچه سنجیده می‌شود: واحد، حداقل‌گیری، و سابقه."""

    def test_gross_only_run_is_computed_through_the_gate_but_stays_partial(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0), states=(GROSS_YIELDING,))
        self.assertIsNotNone(report.gated_result)
        self.assertFalse(report.complete)
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        self.assertIsNone(report.governing_capacity_N)
        self.assertIsNone(report.dcr)
        comp = report.components[0]
        self.assertEqual(comp.status, STATUS_COMPUTED)
        self.assertAlmostEqual(comp.capacity_N, 250000.0)        # 250 MPa × 1000 mm² = 250 kN
        self.assertTrue(verify_tension_report(report))

    def test_complete_run_governs_by_the_smaller_capacity_and_reports_dcr(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        self.assertTrue(report.complete)
        self.assertEqual(report.governing_limit_state, GROSS_YIELDING)     # 250 kN < 400 kN
        self.assertAlmostEqual(report.governing_capacity_N, 250000.0)
        self.assertAlmostEqual(report.demand_N, 100000.0)                  # واحد متعارف N
        self.assertAlmostEqual(report.dcr, 0.4)
        self.assertEqual(report.verdict, VERDICT_WITHIN)
        self.assertAlmostEqual(report.gated_result.capacity, 250000.0)
        self.assertTrue(verify_tension_report(report))

    def test_tampered_non_governing_component_is_rejected_by_sealed_details(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        altered = dataclasses.replace(report.components[1], capacity_N=report.components[1].capacity_N + 1.0)
        forged = dataclasses.replace(report, components=(report.components[0], altered))
        with self.assertRaises(NotVerified):
            verify_tension_report(forged)

    def test_tampered_sealed_component_details_are_rejected(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        gated = dataclasses.replace(report.gated_result, details=())
        forged = dataclasses.replace(report, gated_result=gated)
        with self.assertRaises(NotVerified):
            verify_tension_report(forged)

    def test_report_member_identity_cannot_be_replaced(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        forged = dataclasses.replace(report, member_id="OTHER-MEMBER")
        with self.assertRaises(NotVerified):
            verify_tension_report(forged)

    def test_report_inputs_cannot_be_replaced_independently_of_provenance(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        changed = dict(report.inputs[0])
        changed["value"] = changed["value"] + 1.0
        forged = dataclasses.replace(report, inputs=(changed,) + report.inputs[1:])
        with self.assertRaises(NotVerified):
            verify_tension_report(forged)

    def test_demand_above_capacity_exceeds(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(300.0))
        self.assertAlmostEqual(report.dcr, 1.2)
        self.assertEqual(report.verdict, VERDICT_EXCEEDS)

    def test_demand_equal_to_capacity_is_within_with_dcr_one(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(250.0))
        self.assertEqual(report.dcr, 1.0)
        self.assertEqual(report.verdict, VERDICT_WITHIN)

    def test_both_components_are_present_and_computed_in_newtons(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        values = {c.limit_state: c.capacity_N for c in report.components}
        self.assertAlmostEqual(values[GROSS_YIELDING], 250000.0)
        self.assertAlmostEqual(values[NET_RUPTURE], 400000.0)


class ReproducibilityTest(_FullFixture):

    def test_identical_inputs_give_identical_report_and_digest(self):
        first = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        second = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        self.assertEqual(first.as_dict(), second.as_dict())
        self.assertEqual(first.digest(), second.digest())
        self.assertEqual(first.gate_seal, second.gate_seal)

    def test_serialisation_round_trips_without_loss(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        data = report.as_dict()
        self.assertEqual(json.loads(strict_json(data)), data)
        self.assertIn("gate_seal", data)
        self.assertNotIn("gated_result", data)

    def test_a_different_demand_changes_the_digest(self):
        a = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        b = _run(self.reg, self.policy, self.ctx, _demand(200.0))
        self.assertNotEqual(a.digest(), b.digest())

    def test_changed_input_value_changes_the_provenance(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        reg2, policy2 = _registry(fy=300.0)               # همان ساختار، مقدار رسمی متفاوت
        other = _run(reg2, policy2, _context(reg2, policy2), _demand(100.0))
        self.assertNotEqual(report.provenance_digest, other.provenance_digest)

    def test_identical_registries_give_identical_provenance(self):
        report = _run(self.reg, self.policy, self.ctx, _demand(100.0))
        reg2, policy2 = _registry()
        other = _run(reg2, policy2, _context(reg2, policy2), _demand(100.0))
        self.assertEqual(report.provenance_digest, other.provenance_digest)


class ContractTest(unittest.TestCase):
    """قرارداد نتیجه با مؤلفه‌های مصنوعی جدا از دروازه. هیچ مقدار آیین‌نامه‌ای نیست."""

    def _comp(self, state, capacity):
        return TensionComponent(state, STATUS_COMPUTED, float(capacity), "[تست] فرمول", CLAUSE, ())

    def _assemble(self, comps, demand, states=LIMIT_STATES):
        return assemble_report(member_id="M-C", code_id=CODE, edition_id=EID, method=METHOD,
                               date_basis="2030-06-01", limit_states=states, components=comps,
                               demand_N=demand)

    def test_governing_is_the_smaller_capacity_and_dcr_uses_it(self):
        report = self._assemble([self._comp(GROSS_YIELDING, 300000.0), self._comp(NET_RUPTURE, 200000.0)], 150000.0)
        self.assertEqual(report.governing_limit_state, NET_RUPTURE)
        self.assertAlmostEqual(report.dcr, 0.75)
        self.assertEqual(report.verdict, VERDICT_WITHIN)

    def test_boundary_and_just_above_boundary(self):
        comps = [self._comp(GROSS_YIELDING, 300000.0), self._comp(NET_RUPTURE, 200000.0)]
        self.assertEqual(self._assemble(comps, 200000.0).verdict, VERDICT_WITHIN)
        self.assertEqual(self._assemble(comps, 200001.0).verdict, VERDICT_EXCEEDS)

    def test_tie_is_resolved_deterministically_by_limit_state_name(self):
        report = self._assemble([self._comp(NET_RUPTURE, 200000.0), self._comp(GROSS_YIELDING, 200000.0)], 1.0)
        self.assertEqual(report.governing_limit_state, GROSS_YIELDING)

    def test_one_non_computed_component_makes_the_verdict_not_verifiable(self):
        bad = TensionComponent(NET_RUPTURE, STATUS_NOT_VERIFIABLE, None, "[تست]", "", ("[تست] نبود",))
        report = self._assemble([self._comp(GROSS_YIELDING, 300000.0), bad], 1.0)
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        self.assertIsNone(report.dcr)
        self.assertIsNone(report.governing_capacity_N)

    def test_partial_scope_never_yields_a_verdict(self):
        report = self._assemble([self._comp(GROSS_YIELDING, 300000.0)], 1.0, states=(GROSS_YIELDING,))
        self.assertFalse(report.complete)
        self.assertEqual(report.verdict, VERDICT_NOT_VERIFIABLE)
        self.assertIsNone(report.dcr)

    def test_within_verdict_without_a_gate_result_is_not_authentic(self):
        report = self._assemble([self._comp(GROSS_YIELDING, 300000.0), self._comp(NET_RUPTURE, 200000.0)], 1.0)
        self.assertEqual(report.verdict, VERDICT_WITHIN)
        with self.assertRaises(NotVerified):
            verify_tension_report(report)

    def test_report_rejects_overflowing_demand_capacity_ratio(self):
        components = [self._comp(GROSS_YIELDING, 1e-308), self._comp(NET_RUPTURE, 2e-308)]
        with self.assertRaises(ValueError):
            self._assemble(components, 1e308)

    def test_component_contract_rejects_bad_values(self):
        with self.assertRaises(ValueError):
            TensionComponent(GROSS_YIELDING, STATUS_COMPUTED, 0.0, "f", CLAUSE, ())
        with self.assertRaises(ValueError):
            TensionComponent(GROSS_YIELDING, STATUS_COMPUTED, float("nan"), "f", CLAUSE, ())
        with self.assertRaises(ValueError):
            TensionComponent(GROSS_YIELDING, STATUS_COMPUTED, None, "f", CLAUSE, ())
        with self.assertRaises(ValueError):
            TensionComponent(GROSS_YIELDING, STATUS_NOT_VERIFIABLE, 1.0, "f", CLAUSE, ())
        with self.assertRaises(ValueError):
            TensionComponent("bending", STATUS_COMPUTED, 1.0, "f", CLAUSE, ())

    def test_report_contract_rejects_bad_structure(self):
        comps = [self._comp(GROSS_YIELDING, 300000.0), self._comp(NET_RUPTURE, 200000.0)]
        with self.assertRaises(ValueError):
            self._assemble(comps, -1.0)
        with self.assertRaises(ValueError):
            self._assemble([self._comp(GROSS_YIELDING, 300000.0), self._comp(GROSS_YIELDING, 1.0)], 1.0)
        with self.assertRaises(ValueError):
            self._assemble([self._comp(GROSS_YIELDING, 300000.0)], 1.0)            # missing NET
        with self.assertRaises(ValueError):
            self._assemble(comps, float("inf"))
        with self.assertRaises(ValueError):
            self._assemble(comps, 10**1000)

    def test_serialisation_of_a_contract_report_is_reproducible(self):
        comps = [self._comp(GROSS_YIELDING, 300000.0), self._comp(NET_RUPTURE, 200000.0)]
        a, b = self._assemble(comps, 150000.0), self._assemble(comps, 150000.0)
        self.assertEqual(a.digest(), b.digest())
        self.assertNotEqual(a.digest(), self._assemble(comps, 150001.0).digest())


class StructuralIsolationTest(unittest.TestCase):

    def test_tension_module_is_independent_of_the_user_interface(self):
        tree = ast.parse((ROOT / "design" / "steel" / "tension.py").read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
        for name in imported:
            self.assertFalse(name.startswith("structpin.ui"), name)
            self.assertFalse(name.startswith("tkinter"), name)

    def test_no_provision_text_is_embedded_in_the_tension_module(self):
        source = (ROOT / "design" / "steel" / "tension.py").read_text(encoding="utf-8")
        for forbidden in ("\"op\":", "'op':", "expression", "phi", "resistance factor"):
            self.assertNotIn(forbidden, source.lower())


if __name__ == "__main__":
    unittest.main()
