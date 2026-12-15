"""Phase 0b tests: the calculation gate (G-09) and code-bound material and section properties (G-04).

Every test runs the real entry point, not a helper alone. Fixtures are synthetic ("[تست]") and
exist only to exercise the mechanism. No regulatory value, provision or formula is asserted.
"""

import dataclasses
import unittest

import codes_fixtures as fx
from structpin.codes import CodeRegistry, ParameterRecord, ProjectCodePolicy
from structpin.codes import formulas as _formulas_module
from structpin.codes.states import VerificationStatus
from structpin.design.steel.gate import (
    BoundValue, CalculationProvenance, PropertyOrigin, bind_non_code, bind_official, bind_synthetic,
    calculation_provenance, evaluate_formula_gated, require_code_context, require_official,
    require_single_edition, resolve_value, run_capacity_check,
)
from structpin.design.steel.interfaces import CapacityResult, DesignContext, GatedCapacityModule, NotVerified
from structpin.design.steel.materials import REQUIRED_MATERIAL_PROPERTIES, SteelGrade
from structpin.design.steel.sections import SectionRecord
from structpin.services.load_combinations_3d import LoadCombination, analyze_combinations
from structpin.services import analysis_service

METHOD = "[تست] روش"
CLAUSE = "[تست] بند"


def _project(code="g09.a", edition="g09.a.ed1", *, value=2.0, approved_at=fx.APPROVED_AT, reg=None,
             policy=None, pin=True, clauses=(CLAUSE,)):
    reg = reg or CodeRegistry()
    fx.ensure_principals(reg)
    if code not in reg._families:
        reg.add_family(code, "IR", "[تست]", "[تست]")
    reg.add_edition(code, edition, "[تست] ویرایش", "edition", issued_date="2030-02-01",
                    effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                    methods=(METHOD,), clauses=clauses)
    reg.add_parameter(code, edition, ParameterRecord("Fy", "[تست] بند", value, "MPa"))
    reg.add_parameter(code, edition, ParameterRecord("E", "[تست] بند", value + 1.0, "MPa"))
    reg.add_parameter(code, edition, ParameterRecord("A", "[تست] بند", 100.0, "mm2"))
    reg.add_parameter(code, edition, ParameterRecord("Ix", "[تست] بند", 1.0e6, "mm4"))
    reg.add_parameter(code, edition, ParameterRecord("load_factor", "[تست] بند", 1.5, "-"))
    fx.activate(reg, code, edition)
    policy = policy or ProjectCodePolicy("P0B", "2030-06-01")
    if pin:
        fx.pin(policy, reg, code, edition, actor="u", approved_at=approved_at)
    return reg, policy


def _context(reg, policy, code="g09.a"):
    return DesignContext.from_project(policy, reg, code, METHOD)


class _Module:
    """A capacity module that records whether the gate allowed it to run."""
    check_id = "test.module"

    def __init__(self, result=None):
        self.calls = 0
        self.result = result

    def check(self, member, demand, context, registry):
        self.calls += 1
        return self.result or CapacityResult("test.module", (CLAUSE,), (), capacity=10.0, demand=5.0)


# ---------- G-09: the context and the pinned project ----------

class ContextGateTest(unittest.TestCase):

    def test_missing_context_is_refused(self):
        reg, policy = _project()
        with self.assertRaises(NotVerified):
            require_code_context(None, reg, policy)

    def test_direct_context_construction_is_refused(self):
        with self.assertRaises(TypeError):
            DesignContext("g09.a", "g09.a.ed1", METHOD, "0" * 64, "1" * 64)

    def test_context_from_an_unpinned_project_is_refused(self):
        reg, policy = _project(pin=False)
        with self.assertRaises(NotVerified):
            DesignContext.from_project(policy, reg, "g09.a", METHOD)

    def test_valid_pinned_context_passes_the_gate(self):
        reg, policy = _project()
        ed = require_code_context(_context(reg, policy), reg, policy)
        self.assertEqual(ed.edition_id, "g09.a.ed1")

    def test_wrong_types_are_refused(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        for args in ((ctx, None, policy), (ctx, reg, None), (ctx, reg, "not a policy")):
            with self.subTest(args=repr(args)[:40]):
                with self.assertRaises(NotVerified):
                    require_code_context(*args)

    def test_stale_context_after_repinning_with_a_new_approval_is_refused(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        fx.pin(policy, reg, "g09.a", "g09.a.ed1", actor="u", approved_at="2030-08-01T10:00:00+00:00")
        with self.assertRaisesRegex(NotVerified, "منسوخ"):
            require_code_context(ctx, reg, policy)

    def test_revoked_pin_approval_refuses_the_context(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        aid = policy.pin_approvals["g09.a"]
        text = reg.revocation_payload_for(aid, approver=fx.APPROVER_ID, revoked_at="2030-07-01T10:00:00+00:00",
                                          reason="[تست] لغو")
        reg.revoke_approval(aid, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                            revoked_at="2030-07-01T10:00:00+00:00", reason="[تست] لغو")
        with self.assertRaises(NotVerified):
            require_code_context(ctx, reg, policy)

    def test_revoked_activation_refuses_the_context(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        aid = reg.activation_approval("g09.a", "g09.a.ed1")
        text = reg.revocation_payload_for(aid, approver=fx.APPROVER_ID, revoked_at="2030-07-01T10:00:00+00:00",
                                          reason="[تست] لغو")
        reg.revoke_approval(aid, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                            revoked_at="2030-07-01T10:00:00+00:00", reason="[تست] لغو")
        with self.assertRaises(NotVerified):
            require_code_context(ctx, reg, policy)

    def test_changed_date_basis_refuses_the_context(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        policy.date_basis = "2030-07-01"
        with self.assertRaises(NotVerified):
            require_code_context(ctx, reg, policy)

    def test_changed_edition_identity_refuses_the_context(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        reg.update_edition("g09.a", "g09.a.ed1", actor="u", reason="[تست]", label="[تست] دیگر")
        with self.assertRaises(NotVerified):
            require_code_context(ctx, reg, policy)

    def test_policy_pinning_a_different_edition_refuses_the_context(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        policy.pins["g09.a"] = "g09.a.other"
        with self.assertRaises(NotVerified):
            require_code_context(ctx, reg, policy)


# ---------- G-09: every calculation entry point ----------

class CapacityEntryPointTest(unittest.TestCase):

    def _bound(self, reg, policy, ctx, name="Fy"):
        return bind_official(ctx, reg, policy, name=name, param_id=name)

    def test_capacity_check_refuses_without_context_and_never_runs_the_module(self):
        reg, policy = _project()
        module = _Module()
        with self.assertRaises(NotVerified):
            run_capacity_check(module, None, None, None, reg, policy)
        self.assertEqual(module.calls, 0)

    def test_capacity_check_refuses_a_non_official_input_and_never_runs_the_module(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        user = bind_non_code(name="Fy", value=2.0, unit="MPa", origin=PropertyOrigin.USER, label="[تست] کاربر")
        module = _Module()
        with self.assertRaises(NotVerified):
            run_capacity_check(module, None, None, ctx, reg, policy, bounds=(user,))
        self.assertEqual(module.calls, 0)

    def test_capacity_check_with_official_input_attaches_provenance(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        module = _Module()
        result = run_capacity_check(module, None, None, ctx, reg, policy,
                                    bounds=(self._bound(reg, policy, ctx),))
        self.assertEqual(module.calls, 1)
        self.assertIsInstance(result.provenance, CalculationProvenance)

    def test_capacity_check_refuses_a_result_that_cites_an_unregistered_formula(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        module = _Module(CapacityResult("c", (CLAUSE,), ("structural.never",), capacity=10.0, demand=5.0))
        with self.assertRaises(NotVerified):
            run_capacity_check(module, None, None, ctx, reg, policy)

    def test_capacity_check_refuses_a_module_that_returns_a_non_result(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        module = _Module(result=None)
        module.check = lambda *a, **k: "a bare number"
        with self.assertRaises(NotVerified):
            run_capacity_check(module, None, None, ctx, reg, policy)

    def test_unimplemented_module_still_refuses_even_through_the_gate(self):
        from structpin.design.steel.interfaces import UnimplementedCapacityModule
        reg, policy = _project()
        ctx = _context(reg, policy)
        with self.assertRaises(NotVerified):
            run_capacity_check(UnimplementedCapacityModule("steel.x"), None, None, ctx, reg, policy)

    def test_load_combination_with_code_origin_needs_the_gate(self):
        combo = LoadCombination("ترکیب", (("case", bind_synthetic(name="load_factor", value=1.0, unit="-",
                                                                  label="synthetic.f")),), origin="code")
        with self.assertRaisesRegex(ValueError, "دروازه"):
            analyze_combinations(None, [], [combo])

    def test_load_combination_code_factor_must_be_official(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        user = bind_non_code(name="load_factor", value=1.5, unit="-", origin=PropertyOrigin.USER, label="[تست]")
        combo = LoadCombination("ترکیب", (("case", user),), origin="code")
        with self.assertRaisesRegex(ValueError, "رسمی"):
            analyze_combinations(None, [], [combo], code_gate=(ctx, reg, policy))

    def test_load_combination_plain_numeric_factors_are_the_unchanged_user_path(self):
        combo = LoadCombination("ترکیب", (("case", 1.5),))
        self.assertEqual(combo.origin, "user")
        self.assertIs(analysis_service.AnalysisReport.__dataclass_fields__["analysis_kind"].default,
                      "code_independent")

    def test_analysis_report_declares_itself_code_independent(self):
        self.assertEqual(
            analysis_service.AnalysisReport.__dataclass_fields__["analysis_kind"].default, "code_independent")


# ---------- G-04: binding, origins, and invalidation ----------

class BoundValueTest(unittest.TestCase):

    def test_direct_construction_is_refused(self):
        with self.assertRaises(TypeError):
            BoundValue("Fy", 1.0, "-", PropertyOrigin.USER, "x")

    def test_replace_cannot_forge_an_official_binding(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        official = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        with self.assertRaises(TypeError):
            dataclasses.replace(official, value=999.0)

    def test_official_binding_requires_a_pinned_context(self):
        reg, policy = _project(pin=False)
        with self.assertRaises(NotVerified):
            bind_official(None, reg, policy, name="Fy", param_id="Fy")

    def test_official_binding_refuses_unverified_or_missing_parameters(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        with self.assertRaises(NotVerified):
            bind_official(ctx, reg, policy, name="Fy", param_id="NotThere")
        reg.get_edition("g09.a", "g09.a.ed1").parameters["Fy"].verification = VerificationStatus.PENDING
        with self.assertRaisesRegex(NotVerified, "Verified"):
            bind_official(ctx, reg, policy, name="Fy", param_id="Fy")

    def test_official_binding_records_edition_and_hashes(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        ed = reg.get_edition("g09.a", "g09.a.ed1")
        self.assertEqual((b.code_id, b.edition_id), ("g09.a", "g09.a.ed1"))
        self.assertEqual((b.data_sha256, b.source_sha256), (ed.data_sha256, fx.HASH_SRC))

    def test_official_value_is_readable_through_the_gate_only(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        self.assertEqual(resolve_value(b, ctx, reg, policy), 2.0e6)
        with self.assertRaises(NotVerified):
            resolve_value(b, None, reg, policy)

    def test_official_value_from_a_different_edition_is_refused(self):
        reg, policy = _project(code="g09.a", edition="g09.a.ed1")
        _project(code="g09.b", edition="g09.b.ed1", reg=reg, policy=policy)
        ctx_a = _context(reg, policy, "g09.a")
        ctx_b = _context(reg, policy, "g09.b")
        from_b = bind_official(ctx_b, reg, policy, name="Fy", param_id="Fy")
        with self.assertRaisesRegex(NotVerified, "ویرایش دیگری"):
            resolve_value(from_b, ctx_a, reg, policy)

    def test_property_change_invalidates_the_bound_value(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        reg.add_parameter("g09.a", "g09.a.ed1", ParameterRecord("Z", "[تست] بند", 9.0, "-"))
        with self.assertRaises(NotVerified):
            resolve_value(b, ctx, reg, policy)

    def test_non_code_values_are_readable_but_never_official(self):
        user = bind_non_code(name="Fy", value=2.0, unit="MPa", origin=PropertyOrigin.USER, label="[تست] کاربر")
        self.assertEqual(resolve_value(user, None, None, None), 2.0e6)
        with self.assertRaises(NotVerified):
            require_official([user], None, None, None)

    def test_non_code_origin_must_not_be_official_or_synthetic(self):
        with self.assertRaises(ValueError):
            bind_non_code(name="Fy", value=1.0, unit="MPa", origin=PropertyOrigin.OFFICIAL, label="[تست]")
        with self.assertRaises(ValueError):
            bind_non_code(name="Fy", value=1.0, unit="MPa", origin=PropertyOrigin.SYNTHETIC, label="[تست]")

    def test_synthetic_value_is_never_usable_in_a_calculation(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        s = bind_synthetic(name="Fy", value=1.0, unit="MPa", label="synthetic.test-data")
        with self.assertRaisesRegex(NotVerified, "آزمایشی"):
            resolve_value(s, ctx, reg, policy)

    def test_synthetic_marker_is_a_label_rule(self):
        with self.assertRaises(ValueError):
            bind_synthetic(name="Fy", value=1.0, unit="MPa", label="[تست] بدون پیشوند")

    def test_raw_parameter_records_are_refused_by_the_material_model(self):
        g = SteelGrade("[تست] گرید", "[تست] استاندارد")
        with self.assertRaises(ValueError):
            g.add("Fy", ParameterRecord("Fy", "[تست]", 1.0, "-"))

    def test_non_finite_or_boolean_values_are_refused(self):
        for bad in (float("nan"), float("inf"), True):
            with self.subTest(value=repr(bad)):
                with self.assertRaises(ValueError):
                    bind_non_code(name="Fy", value=bad, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")


class SectionAndMaterialIntegrationTest(unittest.TestCase):

    def test_section_refuses_properties_bound_to_two_editions(self):
        reg, policy = _project(code="g09.a", edition="g09.a.ed1")
        _project(code="g09.b", edition="g09.b.ed1", reg=reg, policy=policy)
        ba = bind_official(_context(reg, policy, "g09.a"), reg, policy, name="A", param_id="A")
        bb = bind_official(_context(reg, policy, "g09.b"), reg, policy, name="Ix", param_id="Ix")
        sec = SectionRecord("S1", "rolled", "[تست] کاتالوگ", is_test_data=False)
        sec.set_property("A", ba)                               # ویرایش a
        with self.assertRaisesRegex(NotVerified, "ویرایش‌های مختلف"):
            sec.set_property("Ix", bb)                          # ویرایش b: باید رد شود
        self.assertEqual(sorted(sec.properties), ["A"])

    def test_section_refuses_synthetic_values_in_a_real_section(self):
        sec = SectionRecord("S2", "rolled", "[تست]", is_test_data=False)
        with self.assertRaises(ValueError):
            sec.set_property("A", bind_synthetic(name="A", value=1.0, unit="mm2", label="synthetic.x"))

    def test_grade_official_read_needs_the_gate(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        grade = SteelGrade("[تست] گرید", "[تست] استاندارد")
        grade.add("Fy", bind_official(ctx, reg, policy, name="Fy", param_id="Fy"))
        self.assertEqual(grade.get("Fy", context=ctx, registry=reg, policy=policy), 2.0e6)
        with self.assertRaises(NotVerified):
            grade.get("Fy")

    def test_grade_rejects_a_bound_value_under_the_wrong_property_name(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        grade = SteelGrade("[تست] گرید", "[تست] استاندارد")
        with self.assertRaises(ValueError):
            grade.add("Fu", bind_official(ctx, reg, policy, name="Fy", param_id="Fy"))


# ---------- G-21 integration: the formula route ----------

class FormulaRouteTest(unittest.TestCase):

    def test_there_is_no_public_evaluation_route(self):
        self.assertFalse(hasattr(CodeRegistry, "evaluate_usable_formula"))
        self.assertFalse(hasattr(_formulas_module, "evaluate_formula"))

    def test_formula_evaluation_refuses_without_a_registered_formula(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        with self.assertRaises(NotVerified):
            evaluate_formula_gated(ctx, reg, policy, "structural.never", {"A": 1.0})

    def test_formula_evaluation_refuses_an_unpinned_project(self):
        reg, policy = _project(pin=False)
        with self.assertRaises(NotVerified):
            evaluate_formula_gated(None, reg, policy, "structural.never", {"A": 1.0})


# ---------- bypass regressions found during the verification pass ----------

class BypassRegressionTest(unittest.TestCase):

    def test_user_combination_refuses_an_official_bound_factor(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        official = bind_official(ctx, reg, policy, name="load_factor", param_id="load_factor")
        combo = LoadCombination("ترکیب کاربر", (("case", official),))
        with self.assertRaisesRegex(ValueError, "نمی‌پذیرد"):
            analyze_combinations(None, [], [combo])

    def test_user_combination_refuses_non_numeric_factors(self):
        for bad in (True, "1.5", None):
            with self.subTest(factor=repr(bad)):
                combo = LoadCombination("ترکیب کاربر", (("case", bad),))
                with self.assertRaises(ValueError):
                    analyze_combinations(None, [], [combo])

    def test_steel_grade_property_store_cannot_be_written_directly(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        grade = SteelGrade("[تست] گرید", "[تست] استاندارد")
        grade.add("Fy", bind_official(ctx, reg, policy, name="Fy", param_id="Fy"))
        with self.assertRaises(TypeError):
            grade.properties["Fu"] = ParameterRecord("Fu", "[تست]", 1.0, "-")
        with self.assertRaises(TypeError):
            del grade.properties["Fy"]
        self.assertEqual(sorted(grade.missing()), sorted(set(REQUIRED_MATERIAL_PROPERTIES) - {"Fy"}))

    def test_section_property_store_cannot_be_written_directly(self):
        sec = SectionRecord("S9", "rolled", "[تست]", is_test_data=True)
        sec.set_property("A", bind_synthetic(name="A", value=1.0, unit="mm2", label="synthetic.x"))
        with self.assertRaises(TypeError):
            sec.properties["Ix"] = ParameterRecord("Ix", "[تست]", 1.0, "-")
        self.assertEqual(list(sec.properties), ["A"])

    def test_revoked_authority_refuses_the_capacity_gate(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        text = reg.authorities.payload_for("revoke", fx.TEST_AUTHORITY, approver=fx.APPROVER_ID,
                                           approved_at=fx.APPROVED_AT, reason="[تست] لغو")
        reg.authorities.revoke(fx.TEST_AUTHORITY, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                               revoked_at=fx.APPROVED_AT, reason="[تست] لغو")
        module = _Module()
        with self.assertRaises(NotVerified):
            run_capacity_check(module, None, None, ctx, reg, policy)
        self.assertEqual(module.calls, 0)

    def test_revoked_activation_refuses_formula_evaluation(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        aid = reg.activation_approval("g09.a", "g09.a.ed1")
        text = reg.revocation_payload_for(aid, approver=fx.APPROVER_ID, revoked_at="2030-07-01T10:00:00+00:00",
                                          reason="[تست] لغو")
        reg.revoke_approval(aid, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                            revoked_at="2030-07-01T10:00:00+00:00", reason="[تست] لغو")
        with self.assertRaises(NotVerified):
            evaluate_formula_gated(ctx, reg, policy, "structural.never", {"A": 1.0})


class GatedModuleTest(unittest.TestCase):

    class Gated(GatedCapacityModule):
        def check(self, member, demand, context, registry):
            return CapacityResult("gated", (CLAUSE,), (), capacity=10.0, demand=5.0)

    def test_direct_check_call_is_refused_even_with_a_valid_context(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        with self.assertRaisesRegex(NotVerified, "دروازهٔ محاسبه"):
            self.Gated().check(None, None, ctx, reg)

    def test_check_runs_through_the_gate(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        result = run_capacity_check(self.Gated(), None, None, ctx, reg, policy)
        self.assertEqual(result.check_id, "gated")
        self.assertIsNotNone(result.provenance)

    def test_flag_is_restored_after_a_failing_check(self):
        from structpin.design.steel.interfaces import GATE_ACTIVE

        class Failing(self.Gated):
            def check(self, member, demand, context, registry):
                raise RuntimeError("[تست] خطای ماژول")

        reg, policy = _project()
        ctx = _context(reg, policy)
        with self.assertRaises(RuntimeError):
            run_capacity_check(Failing(), None, None, ctx, reg, policy)
        self.assertFalse(GATE_ACTIVE.get())
        with self.assertRaises(NotVerified):
            self.Gated().check(None, None, ctx, reg)


class ResultSealTest(unittest.TestCase):
    """Authenticity of gated results: a result is genuine only if the gate sealed exactly its content."""

    def _gated(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        return run_capacity_check(_Module(), None, None, ctx, reg, policy)

    def test_gated_result_verifies(self):
        from structpin.design.steel.gate import verify_gated_result
        self.assertTrue(verify_gated_result(self._gated()))

    def test_directly_constructed_result_with_copied_provenance_is_refused(self):
        from structpin.design.steel.gate import verify_gated_result
        gated = self._gated()
        forged = CapacityResult("forged", (CLAUSE,), (), capacity=10.0, demand=5.0, provenance=gated.provenance)
        with self.assertRaises(NotVerified):
            verify_gated_result(forged)

    def test_forged_seal_string_is_refused(self):
        from structpin.design.steel.gate import verify_gated_result
        gated = self._gated()
        forged = dataclasses.replace(gated, gate_seal="0" * 64)
        with self.assertRaises(NotVerified):
            verify_gated_result(forged)

    def test_altering_a_sealed_field_breaks_the_seal(self):
        from structpin.design.steel.gate import verify_gated_result
        gated = self._gated()
        tampered = dataclasses.replace(gated, capacity=1.0e9, gate_seal=gated.gate_seal)
        with self.assertRaises(NotVerified):
            verify_gated_result(tampered)

    def test_replacing_the_provenance_with_another_payload_is_refused(self):
        from structpin.design.steel.gate import verify_gated_result, CalculationProvenance
        gated = self._gated()
        fake = CalculationProvenance(digest=gated.provenance.digest, payload_json='{"fake": true}')
        with self.assertRaises(NotVerified):
            verify_gated_result(dataclasses.replace(gated, provenance=fake))

    def test_seal_from_one_result_cannot_be_moved_to_another(self):
        from structpin.design.steel.gate import verify_gated_result
        a = self._gated()
        reg, policy = _project()
        ctx = _context(reg, policy)
        different = _Module(CapacityResult("test.module", (CLAUSE,), (), capacity=10.0, demand=9.0))
        b = run_capacity_check(different, None, None, ctx, reg, policy)
        self.assertNotEqual(a.demand, b.demand)
        moved = dataclasses.replace(b, gate_seal=a.gate_seal)
        with self.assertRaises(NotVerified):
            verify_gated_result(moved)

    def test_unsealed_result_is_not_gated(self):
        from structpin.design.steel.gate import verify_gated_result
        reg, policy = _project()
        ctx = _context(reg, policy)
        unsealed = dataclasses.replace(self._gated(), gate_seal="")
        with self.assertRaises(NotVerified):
            verify_gated_result(unsealed)


class SealLifecycleTest(unittest.TestCase):

    def test_an_unaltered_copy_keeps_authenticity(self):
        import copy
        from structpin.design.steel.gate import verify_gated_result
        reg, policy = _project()
        ctx = _context(reg, policy)
        gated = run_capacity_check(_Module(), None, None, ctx, reg, policy)
        self.assertTrue(verify_gated_result(copy.deepcopy(gated)))

    def test_an_altered_clone_loses_authenticity(self):
        import copy
        from structpin.design.steel.gate import verify_gated_result
        reg, policy = _project()
        ctx = _context(reg, policy)
        gated = run_capacity_check(_Module(), None, None, ctx, reg, policy)
        clone = copy.deepcopy(gated)
        object.__setattr__(clone, "demand", 0.001)
        with self.assertRaises(NotVerified):
            verify_gated_result(clone)

    def test_seal_key_is_not_exposed_through_any_public_name(self):
        import structpin.design.steel.gate as gate_module
        key = gate_module._SEAL_KEY
        for name in dir(gate_module):
            if name.startswith("_"):
                continue
            self.assertIsNot(getattr(gate_module, name), key, name)
        self.assertNotIn("_SEAL_KEY", [n for n in dir(CapacityResult) if not n.startswith("__")])


# ---------- provenance: deterministic, complete, invalidated by change ----------

class ProvenanceTest(unittest.TestCase):

    def test_provenance_is_deterministic(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        a = calculation_provenance(ctx, reg, policy)
        b = calculation_provenance(ctx, reg, policy)
        self.assertEqual(a.digest, b.digest)
        self.assertEqual(a.payload_json, b.payload_json)

    def test_provenance_names_the_edition_pin_snapshot_and_engine(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        payload = calculation_provenance(ctx, reg, policy).as_dict()
        for key in ("code_id", "edition_id", "edition_identity_sha256", "data_sha256", "source_sha256",
                    "date_basis", "pin_approval_id", "activation_approval_id", "snapshot_digest",
                    "engine_version", "engine_source_sha256", "unit_registry_sha256"):
            self.assertIn(key, payload)
        from structpin.units import REGISTRY
        self.assertEqual(payload["unit_registry_sha256"], REGISTRY.digest())
        self.assertEqual(payload["pin_approval_id"], policy.pin_approvals["g09.a"])

    def test_provenance_changes_when_the_project_is_repinned(self):
        reg, policy = _project()
        before = calculation_provenance(_context(reg, policy), reg, policy).digest
        fx.pin(policy, reg, "g09.a", "g09.a.ed1", actor="u", approved_at="2030-08-01T10:00:00+00:00")
        after = calculation_provenance(_context(reg, policy), reg, policy).digest
        self.assertNotEqual(before, after)

    def test_capacity_result_provenance_equals_the_direct_provenance(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        result = run_capacity_check(_Module(), None, None, ctx, reg, policy)
        self.assertEqual(result.provenance.digest, calculation_provenance(ctx, reg, policy).digest)

    def test_bound_values_enter_the_provenance(self):
        reg, policy = _project()
        ctx = _context(reg, policy)
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        payload = calculation_provenance(ctx, reg, policy, bounds=(b,)).as_dict()
        self.assertEqual(payload["bounded_values"][0]["name"], "Fy")
        self.assertEqual(payload["bounded_values"][0]["origin"], "official")


if __name__ == "__main__":
    unittest.main()
