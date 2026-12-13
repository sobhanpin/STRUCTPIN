"""G-21 tests: formula registry infrastructure.

This suite contains NO engineering formula and asserts no engineering value. Two kinds of fixture are
used, and both are labelled in their names:
- "synthetic.*" formulas: test data only. They must never be reviewable, usable, or placed in a production
  edition, and the tests check that.
- "structural.*" formulas: structural examples used to test registration, review and binding mechanics.
  They are not engineering provisions and are never offered for use.
"""

import dataclasses
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import codes_fixtures as fx
from structpin.codes import (
    CodeRegistry, LifecycleStatus, ParameterRecord, ProjectCodePolicy, RegistryError, SourceStore,
    edition_sha256,
)
from structpin.codes.formulas import (
    BASE_DIMENSIONS, Condition, FormulaError, FormulaRecord, MAX_DEPTH, MAX_NODES, SUPPORTED_OPS,
    Variable, _evaluate_formula_unchecked as evaluate_formula, formula_digest, validate_formula,
)
from structpin.design.steel.gate import evaluate_formula_gated
from structpin.design.steel.interfaces import NotVerified
from structpin.codes.persistence import _document_digest, load_registry, save_registry, export_document
from structpin.codes.edition_package import (
    PackageError, commit_staged, export_edition_package, serialise_package, stage_edition_package,
    _package_digest,
)
from structpin.codes.records import sha256_text, strict_json
from structpin.codes.states import VerificationStatus
from structpin.design.steel.interfaces import CapacityResult, DesignContext, NotVerified

CODE, EID = "g21.code", "g21.code.ed1"
CLAUSE = "[تست] بند"
METHOD = "[تست] روش"
SRC = fx.HASH_SRC


def _expr_product():
    return {"op": "mul", "left": {"op": "var", "name": "A"}, "right": {"op": "var", "name": "B"}}


def _formula(fid="structural.example", *, is_test=False, clause=CLAUSE, expr=None, out_unit="MPa",
             variables=None, conditions=(), code=CODE, edition=EID, source=SRC, assumptions=("[تست] فرض",)):
    if variables is None:
        variables = (Variable("A", "kN", "input"), Variable("B", "mm2", "input"))
    if expr is None:
        expr = {"op": "div", "left": {"op": "var", "name": "A"}, "right": {"op": "var", "name": "B"}}
    return FormulaRecord(formula_id=fid, code_id=code, edition_id=edition, clause_ref=clause,
                         output_name="y", output_unit=out_unit, variables=tuple(variables),
                         expression_json=json.dumps(expr, sort_keys=True), conditions=tuple(conditions),
                         assumptions=tuple(assumptions), source_sha256=source, is_test_data=is_test)


def _validate(f, clauses=(CLAUSE,), params=None):
    return validate_formula(f, edition_clauses=clauses, edition_parameters=params or {},
                            edition_source_sha256=SRC)


class _Base(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="g21-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)


class PureStructureTest(_Base):
    """Structure, dimensions, units, and the restricted evaluator (no registry)."""

    def test_structurally_valid_formula_validates(self):
        self.assertTrue(_validate(_formula()))

    def test_evaluation_is_correct_with_unit_conversion(self):
        # stress = force / area: 10 kN over 100 mm2 is 100 MPa
        value = evaluate_formula(_formula(), {"A": 10.0, "B": 100.0})
        self.assertAlmostEqual(value, 100.0, places=9)

    def test_evaluation_is_deterministic(self):
        a = evaluate_formula(_formula(), {"A": 3.0, "B": 7.0})
        b = evaluate_formula(_formula(), {"A": 3.0, "B": 7.0})
        self.assertEqual(a, b)

    def test_unknown_unit_is_refused(self):
        f = _formula(variables=(Variable("A", "furlong", "input"), Variable("B", "mm2", "input")))
        with self.assertRaises(FormulaError):
            _validate(f)

    def test_unknown_operation_is_refused(self):
        for op in ("call", "eval", "__import__", "getattr", "lambda"):
            with self.subTest(op=op):
                f = _formula(expr={"op": op, "left": {"op": "var", "name": "A"}})
                with self.assertRaises(FormulaError):
                    _validate(f)

    def test_unknown_operation_with_the_exact_binary_shape_is_refused(self):
        """Without the whitelist this node would fall through to a division. Only the whitelist refuses it."""
        node = {"op": "call", "left": {"op": "var", "name": "A"}, "right": {"op": "var", "name": "B"}}
        with self.assertRaisesRegex(FormulaError, "عملگر پشتیبانی‌نشده"):
            _validate(_formula(expr=node))

    def test_expression_cannot_name_an_undeclared_variable(self):
        f = _formula(expr={"op": "var", "name": "__import__"})
        with self.assertRaises(FormulaError):
            _validate(f)

    def test_non_numeric_or_non_finite_constants_are_refused(self):
        for bad in (True, "2", float("nan"), float("inf"), None):
            with self.subTest(value=repr(bad)):
                f = _formula(expr={"op": "const", "value": bad})
                with self.assertRaises((FormulaError, TypeError)):
                    _validate(f)

    def test_dimensionally_inconsistent_addition_is_refused(self):
        f = _formula(expr={"op": "add", "left": {"op": "var", "name": "A"}, "right": {"op": "var", "name": "B"}},
                     out_unit="kN")
        with self.assertRaisesRegex(FormulaError, "ابعاد یکسان"):
            _validate(f)

    def test_output_dimension_must_match_the_declared_unit(self):
        with self.assertRaisesRegex(FormulaError, "بعد عبارت"):
            _validate(_formula(out_unit="kN"))

    def test_non_integer_exponent_is_refused(self):
        for exp in (0.5, "2", True):
            with self.subTest(exp=repr(exp)):
                f = _formula(expr={"op": "pow", "base": {"op": "var", "name": "A"}, "exponent": exp})
                with self.assertRaises(FormulaError):
                    _validate(f)

    def test_depth_limit_is_enforced(self):
        node = {"op": "var", "name": "A"}
        for _ in range(MAX_DEPTH + 1):
            node = {"op": "neg", "arg": node}
        with self.assertRaisesRegex(FormulaError, "عمق"):
            _validate(_formula(expr=node, out_unit="kN"))

    def test_node_limit_is_enforced(self):
        """A shallow, wide tree: depth stays within bounds, node count exceeds the limit."""
        def balanced(levels):
            if levels == 0:
                return {"op": "var", "name": "A"}
            return {"op": "add", "left": balanced(levels - 1), "right": balanced(levels - 1)}
        levels = MAX_DEPTH // len("ab")          # shallow enough for the depth bound
        node = balanced(levels)
        self.assertGreater(2 ** (levels + 1) - 1, MAX_NODES)
        with self.assertRaisesRegex(FormulaError, "بزرگ"):
            _validate(_formula(expr=node, out_unit="kN"))

    def test_division_by_zero_is_a_formula_error_not_a_crash(self):
        with self.assertRaisesRegex(FormulaError, "تقسیم بر صفر"):
            evaluate_formula(_formula(), {"A": 10.0, "B": 0.0})

    def test_undefined_variable_in_evaluation_is_refused(self):
        with self.assertRaises(FormulaError):
            evaluate_formula(_formula(), {"A": 10.0})

    def test_non_numeric_or_non_finite_input_is_refused(self):
        for bad in (True, "10", float("nan")):
            with self.subTest(value=repr(bad)):
                with self.assertRaises(FormulaError):
                    evaluate_formula(_formula(), {"A": bad, "B": 100.0})

    def test_applicability_boundary_inclusive_and_exclusive(self):
        inclusive = _formula(conditions=(Condition("B", ">=", 100.0),))
        self.assertAlmostEqual(evaluate_formula(inclusive, {"A": 10.0, "B": 100.0}), 100.0)
        strict = _formula(conditions=(Condition("B", ">", 100.0),))
        with self.assertRaisesRegex(FormulaError, "محدودهٔ کاربرد"):
            evaluate_formula(strict, {"A": 10.0, "B": 100.0})

    def test_applicability_violation_is_refused_before_computation(self):
        f = _formula(conditions=(Condition("B", "<=", 50.0),))
        with self.assertRaisesRegex(FormulaError, "محدودهٔ کاربرد"):
            evaluate_formula(f, {"A": 10.0, "B": 100.0})

    def test_invalid_condition_operator_is_refused(self):
        with self.assertRaises(FormulaError):
            _validate(_formula(conditions=(Condition("B", "==", 1.0),)))

    def test_dimension_set_is_the_documented_base(self):
        self.assertEqual(BASE_DIMENSIONS, ("M", "L", "T", "Theta"))
        self.assertTrue({"const", "var", "add", "sub", "mul", "div", "neg", "pow"} == set(SUPPORTED_OPS))

    def test_evaluator_source_contains_no_dynamic_execution(self):
        """Syntax-tree check: no call to a dynamic-execution builtin, and no importlib import."""
        import ast
        import structpin.codes.formulas as module
        tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
        forbidden_calls = {"eval", "exec", "compile", "__import__", "getattr", "setattr", "globals", "locals"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                self.assertNotIn(node.func.id, forbidden_calls)
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                self.assertFalse(any("importlib" in n for n in names))

    def test_formulas_consult_the_single_registry_and_keep_no_unit_table(self):
        """One authoritative unit source (structpin.units). The formula module owns no unit table."""
        import structpin.codes.formulas as formulas_module
        from structpin.units import REGISTRY
        self.assertFalse(hasattr(formulas_module, "UNIT_TABLE"))
        self.assertIs(formulas_module.REGISTRY, REGISTRY)
        for symbol in ("N", "kN", "Pa", "MPa", "m", "mm", "mm2", "kg", "s"):
            with self.subTest(unit=symbol):
                self.assertIn(symbol, REGISTRY.units)


class SerialisationTest(_Base):

    def test_round_trip_preserves_the_digest(self):
        f = _formula(conditions=(Condition("B", ">=", 1.0),))
        self.assertEqual(formula_digest(FormulaRecord.from_dict(f.as_dict())), formula_digest(f))

    def test_serialisation_is_deterministic(self):
        f = _formula()
        self.assertEqual(strict_json(f.as_dict()), strict_json(f.as_dict()))

    def test_unknown_key_in_a_formula_document_is_refused(self):
        d = _formula().as_dict()
        d["hidden"] = 1
        with self.assertRaises(FormulaError):
            FormulaRecord.from_dict(d)

    def test_missing_key_in_a_formula_document_is_refused(self):
        d = _formula().as_dict()
        del d["clause_ref"]
        with self.assertRaises(FormulaError):
            FormulaRecord.from_dict(d)

    def test_synthetic_prefix_rule_in_both_directions(self):
        with self.assertRaisesRegex(FormulaError, "synthetic"):
            _validate(_formula(fid="synthetic.x", is_test=False))
        with self.assertRaisesRegex(FormulaError, "synthetic"):
            _validate(_formula(fid="structural.x", is_test=True))

    def test_records_are_immutable(self):
        f = _formula()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            f.clause_ref = "[تست] دیگر"


class BindingAndRegistryTest(_Base):

    def _edition(self, *, is_test=False, clauses=(CLAUSE,), activate=False):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family(CODE, "IR", "[تست]", "[تست]")
        reg.add_edition(CODE, EID, "[تست] ویرایش", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=is_test,
                        methods=(METHOD,), clauses=clauses)
        reg.add_parameter(CODE, EID, ParameterRecord("pA", "[تست] پارامتر الف", 10.0, "kN"))
        reg.add_parameter(CODE, EID, ParameterRecord("pB", "[تست] پارامتر ب", 100.0, "mm2"))
        if activate:
            fx.activate(reg, CODE, EID)
        return reg

    def test_unknown_formula_id_refused(self):
        reg = self._edition()
        problems = reg.formula_problems(CODE, EID, "structural.never_registered")
        self.assertTrue(any("ثبت نشده" in p for p in problems))
        result = CapacityResult("chk", (CLAUSE,), ("structural.never_registered",), capacity=10.0, demand=5.0)
        ctx = None
        with self.assertRaises(Exception):
            result.require_formulas(ctx, reg)

    def test_formula_clause_must_exist_in_edition(self):
        reg = self._edition(clauses=(CLAUSE,))
        with self.assertRaisesRegex(RegistryError, "فهرست بندهای"):
            reg.register_formula(CODE, EID, _formula(clause="[تست] بند دیگر"), actor="t", reason="[تست]")

    def test_formula_source_must_match_the_edition_source(self):
        reg = self._edition()
        with self.assertRaises(RegistryError):
            reg.register_formula(CODE, EID, _formula(source="0" * 64), actor="t", reason="[تست]")

    def test_formula_must_reference_its_own_edition(self):
        reg = self._edition()
        with self.assertRaises(RegistryError):
            reg.register_formula(CODE, EID, _formula(edition="g21.other"), actor="t", reason="[تست]")

    def test_formula_variables_must_bind_to_real_parameters_with_matching_units(self):
        reg = self._edition()
        bad_unit = _formula(variables=(Variable("A", "N", "parameter", "pA"), Variable("B", "mm2", "input")))
        with self.assertRaisesRegex(RegistryError, "واحد"):
            reg.register_formula(CODE, EID, bad_unit, actor="t", reason="[تست]")
        missing = _formula(variables=(Variable("A", "kN", "parameter", "pZ"), Variable("B", "mm2", "input")))
        with self.assertRaisesRegex(RegistryError, "پارامتر"):
            reg.register_formula(CODE, EID, missing, actor="t", reason="[تست]")

    def test_structural_registration_is_not_verification(self):
        reg = self._edition()
        reg.register_formula(CODE, EID, _formula(), actor="t", reason="[تست] ساختار")
        problems = reg.formula_problems(CODE, EID, "structural.example")
        self.assertTrue(any("بازبینی" in p for p in problems))
        self.assertTrue(any("Effective" in p for p in problems))

    def test_synthetic_formula_cannot_enter_a_production_edition(self):
        reg = self._edition(is_test=False)
        with self.assertRaisesRegex(RegistryError, "آزمایشی"):
            reg.register_formula(CODE, EID, _formula(fid="synthetic.x", is_test=True), actor="t", reason="[تست]")

    def test_production_formula_cannot_enter_a_test_edition(self):
        reg = self._edition(is_test=True)
        with self.assertRaisesRegex(RegistryError, "آزمایشی"):
            reg.register_formula(CODE, EID, _formula(), actor="t", reason="[تست]")

    def test_registration_requires_actor_and_reason(self):
        reg = self._edition()
        with self.assertRaises(RegistryError):
            reg.register_formula(CODE, EID, _formula(), actor="", reason="[تست]")

    def test_registration_changes_identity_and_resets_a_verified_edition(self):
        reg = self._edition(activate=True)
        before = edition_sha256(reg.get_edition(CODE, EID))
        reg.register_formula(CODE, EID, _formula(), actor="t", reason="[تست]")
        ed = reg.get_edition(CODE, EID)
        self.assertNotEqual(edition_sha256(ed), before)
        self.assertEqual(ed.verification, VerificationStatus.PENDING)
        self.assertIsNotNone(reg.activation_approval(CODE, EID))
        self.assertTrue(reg.check_approval(reg.activation_approval(CODE, EID), scope="activation",
                                           code_id=CODE, edition_id=EID))

    def test_identical_reregistration_is_a_no_op(self):
        reg = self._edition()
        reg.register_formula(CODE, EID, _formula(), actor="t", reason="[تست]")
        before = edition_sha256(reg.get_edition(CODE, EID))
        reg.register_formula(CODE, EID, _formula(), actor="t", reason="[تست]")
        self.assertEqual(edition_sha256(reg.get_edition(CODE, EID)), before)
        self.assertEqual(reg.get_edition(CODE, EID).formula_versions, {})

    def test_modification_preserves_history(self):
        reg = self._edition()
        v1 = _formula(conditions=())
        v2 = _formula(conditions=(Condition("B", ">=", 1.0),))
        reg.register_formula(CODE, EID, v1, actor="t", reason="[تست] نسخه ۱")
        reg.register_formula(CODE, EID, v2, actor="t", reason="[تست] نسخه ۲")
        ed = reg.get_edition(CODE, EID)
        self.assertEqual(formula_digest(ed.formulas["structural.example"]), formula_digest(v2))
        self.assertEqual([formula_digest(f) for f in ed.formula_versions["structural.example"]],
                         [formula_digest(v1)])

    def test_review_reregistration_invalidates_the_review(self):
        reg = self._edition()
        reg.register_formula(CODE, EID, _formula(), actor="t", reason="[تست]")
        reg.register_formula(CODE, EID, _formula(conditions=(Condition("B", ">=", 1.0),)), actor="t", reason="[تست]")
        self.assertNotIn("structural.example", reg.get_edition(CODE, EID).formula_reviews)


class ReviewAndUsabilityTest(_Base):

    def _ready(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family(CODE, "IR", "[تست]", "[تست]")
        reg.add_edition(CODE, EID, "[تست] ویرایش", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                        methods=(METHOD,), clauses=(CLAUSE,))
        reg.add_parameter(CODE, EID, ParameterRecord("pA", "[تست]", 10.0, "kN"))
        reg.add_parameter(CODE, EID, ParameterRecord("pB", "[تست]", 100.0, "mm2"))
        reg.register_formula(CODE, EID, _formula(), actor="t", reason="[تست] ساختار")
        return reg

    def _review(self, reg, actor=fx.REVIEWER_ID, signer=fx.REVIEWER_ID, page="1"):
        text = reg.formula_review_payload_for(CODE, EID, "structural.example", actor=actor,
                                              verified_at=fx.REVIEW_STAMP, source_page=page)
        return reg.review_formula(CODE, EID, "structural.example", actor=actor, verified_at=fx.REVIEW_STAMP,
                                  source_page=page, credential=(signer, fx.sign(signer, text)))

    def test_review_requires_an_attested_source(self):
        reg = self._ready()
        with self.assertRaises(RegistryError):
            self._review(reg)

    def test_review_requires_a_matching_signed_principal(self):
        reg = self._ready()
        fx.authoritative_verify(reg, CODE, EID, authenticated=True)
        with self.assertRaisesRegex(RegistryError, "نام بازبین"):
            self._review(reg, actor=fx.REVIEWER_B_ID, signer=fx.REVIEWER_ID)
        with self.assertRaisesRegex(RegistryError, "امضای"):
            text = reg.formula_review_payload_for(CODE, EID, "structural.example", actor=fx.REVIEWER_ID,
                                                  verified_at=fx.REVIEW_STAMP, source_page="1")
            reg.review_formula(CODE, EID, "structural.example", actor=fx.REVIEWER_ID, verified_at=fx.REVIEW_STAMP,
                               source_page="1", credential=(fx.REVIEWER_ID, fx.sign(fx.APPROVER_ID, text)))

    def test_review_is_refused_without_a_credential(self):
        reg = self._ready()
        fx.authoritative_verify(reg, CODE, EID, authenticated=True)
        with self.assertRaises(RegistryError):
            reg.review_formula(CODE, EID, "structural.example", actor=fx.REVIEWER_ID, verified_at=fx.REVIEW_STAMP,
                               source_page="1", credential=None)

    def test_reviewed_but_unactivated_formula_is_still_not_usable(self):
        reg = self._ready()
        fx.authoritative_verify(reg, CODE, EID, authenticated=True)
        self._review(reg)
        problems = reg.formula_problems(CODE, EID, "structural.example")
        self.assertEqual(problems, [p for p in problems if "Effective" in p or "تأیید" in p or "فعال" in p])
        self.assertTrue(problems)

    def test_formula_modified_after_review_is_refused(self):
        reg = self._ready()
        fx.authoritative_verify(reg, CODE, EID, authenticated=True)
        self._review(reg)
        ed = reg.get_edition(CODE, EID)
        ed.formulas["structural.example"] = _formula(conditions=(Condition("B", ">=", 1.0),))
        self.assertTrue(any("تغییر کرده" in p for p in reg.formula_problems(CODE, EID, "structural.example")))

    def test_forged_formula_review_signature_is_refused(self):
        reg = self._ready()
        fx.authoritative_verify(reg, CODE, EID, authenticated=True)
        rev = self._review(reg)
        ed = reg.get_edition(CODE, EID)
        ed.formula_reviews["structural.example"] = dataclasses.replace(rev, signature="0" * 64)
        self.assertTrue(any("امضای بازبینی فرمول" in p for p in reg.formula_problems(CODE, EID, "structural.example")))

    def test_review_payload_tampering_is_refused(self):
        reg = self._ready()
        fx.authoritative_verify(reg, CODE, EID, authenticated=True)
        rev = self._review(reg)
        ed = reg.get_edition(CODE, EID)
        ed.formula_reviews["structural.example"] = dataclasses.replace(rev, source_page="99")
        self.assertTrue(any("payload" in p for p in reg.formula_problems(CODE, EID, "structural.example")))

    def test_withdrawal_requires_an_approver_signature(self):
        reg = self._ready()
        fx.authoritative_verify(reg, CODE, EID, authenticated=True)
        self._review(reg)
        from structpin.codes.formulas import formula_withdrawal_payload
        f = reg.get_formula(CODE, EID, "structural.example")
        text = formula_withdrawal_payload(CODE, EID, "structural.example", formula_digest(f),
                                          fx.APPROVED_AT, "[تست] لغو", fx.REVIEWER_ID)
        with self.assertRaises(RegistryError):
            reg.withdraw_formula_review(CODE, EID, "structural.example", approver=fx.REVIEWER_ID,
                                        signature=fx.sign(fx.REVIEWER_ID, text), withdrawn_at=fx.APPROVED_AT,
                                        reason="[تست] لغو")
        text = formula_withdrawal_payload(CODE, EID, "structural.example", formula_digest(f),
                                          fx.APPROVED_AT, "[تست] لغو", fx.APPROVER_ID)
        reg.withdraw_formula_review(CODE, EID, "structural.example", approver=fx.APPROVER_ID,
                                    signature=fx.sign(fx.APPROVER_ID, text), withdrawn_at=fx.APPROVED_AT,
                                    reason="[تست] لغو")
        self.assertNotIn("structural.example", reg.get_edition(CODE, EID).formula_reviews)
        self.assertTrue(any("بازبینی" in p for p in reg.formula_problems(CODE, EID, "structural.example")))

    def test_evaluation_refuses_a_formula_that_is_not_usable(self):
        reg = self._ready()
        with self.assertRaises(NotVerified):
            evaluate_formula_gated(None, reg, None, "structural.example", {"A": 10.0, "B": 100.0})

    def test_policy_refuses_a_formula_when_the_edition_is_not_pinned(self):
        reg = self._ready()
        policy = ProjectCodePolicy("G21P", "2030-06-01")
        problems = reg.formula_problems(CODE, EID, "structural.example", policy=policy)
        self.assertTrue(any("pin" in p for p in problems))


class SyntheticNeverTrustedTest(_Base):

    def _test_edition(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family(CODE, "IR", "[تست]", "[تست]")
        reg.add_edition(CODE, EID, "[تست] آزمایشی", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=True,
                        methods=(METHOD,), clauses=(CLAUSE,))
        reg.add_parameter(CODE, EID, ParameterRecord("pA", "[تست]", 10.0, "kN"))
        reg.add_parameter(CODE, EID, ParameterRecord("pB", "[تست]", 100.0, "mm2"))
        reg.register_formula(CODE, EID, _formula(fid="synthetic.example", is_test=True),
                             actor="t", reason="[تست] داده آزمایشی")
        return reg

    def test_synthetic_formula_is_never_usable(self):
        reg = self._test_edition()
        problems = reg.formula_problems(CODE, EID, "synthetic.example")
        self.assertTrue(any("آزمایشی" in p for p in problems))

    def test_synthetic_formula_cannot_be_reviewed_even_with_a_valid_signature(self):
        """The signature is genuine, so only the test-data guards can refuse this review."""
        reg = self._test_edition()
        text = reg.formula_review_payload_for(CODE, EID, "synthetic.example", actor=fx.REVIEWER_ID,
                                              verified_at=fx.REVIEW_STAMP, source_page="1")
        with self.assertRaisesRegex(RegistryError, "آزمایشی"):
            reg.review_formula(CODE, EID, "synthetic.example", actor=fx.REVIEWER_ID, verified_at=fx.REVIEW_STAMP,
                               source_page="1", credential=(fx.REVIEWER_ID, fx.sign(fx.REVIEWER_ID, text)))

    def test_synthetic_evaluation_is_refused_for_engineering_use(self):
        reg = self._test_edition()
        with self.assertRaises(NotVerified):
            evaluate_formula_gated(None, reg, None, "synthetic.example", {"A": 10.0, "B": 100.0})

    def test_test_edition_cannot_be_activated_so_nothing_in_it_can_become_usable(self):
        reg = self._test_edition()
        with self.assertRaises(RegistryError):
            fx.authoritative_verify(reg, CODE, EID, authenticated=True)


class PersistenceAndPackageTest(_Base):

    def _ready(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family(CODE, "IR", "[تست]", "[تست]")
        reg.add_edition(CODE, EID, "[تست] ویرایش", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                        methods=(METHOD,), clauses=(CLAUSE,))
        reg.add_parameter(CODE, EID, ParameterRecord("pA", "[تست]", 10.0, "kN"))
        reg.add_parameter(CODE, EID, ParameterRecord("pB", "[تست]", 100.0, "mm2"))
        fx.activate(reg, CODE, EID)
        reg.register_formula(CODE, EID, _formula(), actor="t", reason="[تست]")
        reg.register_formula(CODE, EID, _formula(conditions=(Condition("B", ">=", 1.0),)), actor="t", reason="[تست]")
        return reg

    def test_persistence_round_trip_keeps_formulas_and_history(self):
        reg = self._ready()
        path = self.tmp / "reg.json"
        save_registry(reg, path)
        loaded = load_registry(path, principals=reg.principals)
        self.assertEqual(loaded.state_digest(), reg.state_digest())
        ed = loaded.get_edition(CODE, EID)
        self.assertEqual(formula_digest(ed.formulas["structural.example"]),
                         formula_digest(reg.get_edition(CODE, EID).formulas["structural.example"]))
        self.assertEqual(len(ed.formula_versions["structural.example"]), 1)

    def test_older_persistence_documents_without_formula_sections_still_load(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family(CODE, "IR", "[تست]", "[تست]")
        reg.add_edition(CODE, EID, "[تست]", "edition", issued_date="2030-02-01", effective_from="2030-03-01",
                        source=fx.OFFICIAL, is_test_data=False)
        reg.add_parameter(CODE, EID, ParameterRecord("pA", "[تست]", 10.0, "kN"))
        path = self.tmp / "old.json"
        save_registry(reg, path)
        doc = json.loads(path.read_text(encoding="utf-8"))
        for key in ("clauses", "formulas", "formula_versions", "formula_reviews"):
            doc["families"][0]["editions"][0].pop(key)
        doc["document_sha256"] = _document_digest(doc)
        path.write_text(strict_json(doc), encoding="utf-8")
        loaded = load_registry(path, principals=reg.principals)
        self.assertEqual(loaded.state_digest(), reg.state_digest())

    def test_tampered_formula_in_the_document_is_refused(self):
        reg = self._ready()
        path = self.tmp / "reg.json"
        save_registry(reg, path)
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["families"][0]["editions"][0]["formulas"]["structural.example"]["clause_ref"] = "[تست] دیگر"
        doc["document_sha256"] = _document_digest(doc)
        path.write_text(strict_json(doc), encoding="utf-8")
        with self.assertRaises(RegistryError):
            load_registry(path, principals=reg.principals)

    def test_package_carries_the_formula_but_never_its_review(self):
        reg = self._ready()
        text_p = reg.formula_review_payload_for(CODE, EID, "structural.example", actor=fx.REVIEWER_ID,
                                                verified_at=fx.REVIEW_STAMP, source_page="1")
        reg.review_formula(CODE, EID, "structural.example", actor=fx.REVIEWER_ID, verified_at=fx.REVIEW_STAMP,
                           source_page="1", credential=(fx.REVIEWER_ID, fx.sign(fx.REVIEWER_ID, text_p)))
        text = serialise_package(export_edition_package(reg, CODE, EID, store=fx.STORE))
        self.assertIn("structural.example", json.loads(text)["edition"]["formula_reviews"])   # the package HAS a review
        dst = CodeRegistry(principals=reg.principals, authorities=reg.authorities)
        staged = stage_edition_package(dst, text, principals=reg.principals, authorities=reg.authorities,
                                       store=SourceStore(self.tmp / "d"))
        commit_staged(dst, staged, actor="importer", reason="[تست]", store=SourceStore(self.tmp / "d"))
        imported = dst.get_edition(CODE, EID)
        self.assertIn("structural.example", imported.formulas)
        self.assertEqual(imported.formula_reviews, {})          # imported review is dropped: re-review locally

    def test_package_with_a_forged_formula_review_is_refused(self):
        reg = self._ready()
        fx.authoritative_verify(reg, CODE, EID, authenticated=True)
        text_p = reg.formula_review_payload_for(CODE, EID, "structural.example", actor=fx.REVIEWER_ID,
                                                verified_at=fx.REVIEW_STAMP, source_page="1")
        reg.review_formula(CODE, EID, "structural.example", actor=fx.REVIEWER_ID, verified_at=fx.REVIEW_STAMP,
                           source_page="1", credential=(fx.REVIEWER_ID, fx.sign(fx.REVIEWER_ID, text_p)))
        doc = json.loads(serialise_package(export_edition_package(reg, CODE, EID, store=fx.STORE)))
        doc["edition"]["formula_reviews"]["structural.example"]["signature"] = "0" * 64
        doc["identity_sha256"] = edition_sha256(reg.get_edition(CODE, EID))
        from structpin.codes.records import review_sha256 as _rs
        from structpin.codes.persistence import _dec_edition
        doc["review_sha256"] = _rs(_dec_edition(doc["edition"]))
        doc["package_sha256"] = _package_digest(doc)
        dst = CodeRegistry(principals=reg.principals, authorities=reg.authorities)
        with self.assertRaises(PackageError):
            stage_edition_package(dst, json.dumps(doc), principals=reg.principals, authorities=reg.authorities)


class SnapshotReproducibilityTest(_Base):

    def test_pinned_snapshot_is_not_silently_changed_by_a_formula_edit(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family(CODE, "IR", "[تست]", "[تست]")
        reg.add_edition(CODE, EID, "[تست]", "edition", issued_date="2030-02-01", effective_from="2030-03-01",
                        source=fx.OFFICIAL, is_test_data=False, methods=(METHOD,), clauses=(CLAUSE,))
        reg.add_parameter(CODE, EID, ParameterRecord("pA", "[تست]", 10.0, "kN"))
        reg.add_parameter(CODE, EID, ParameterRecord("pB", "[تست]", 100.0, "mm2"))
        fx.activate(reg, CODE, EID)
        policy = ProjectCodePolicy("G21S", "2030-06-01")
        fx.pin(policy, reg, CODE, EID, actor="u")
        snap = policy.authoritative_snapshot(reg)
        digest_before = snap.digest()
        reg.register_formula(CODE, EID, _formula(), actor="t", reason="[تست]")
        self.assertEqual(snap.digest(), digest_before)
        self.assertTrue(policy.verify_pins(reg))
        with self.assertRaises(RegistryError):
            policy.authoritative_snapshot(reg)


class CapacityGateTest(_Base):

    def test_capacity_gate_refuses_unknown_synthetic_and_unreviewed_formulas(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family(CODE, "IR", "[تست]", "[تست]")
        reg.add_edition(CODE, EID, "[تست]", "edition", issued_date="2030-02-01", effective_from="2030-03-01",
                        source=fx.OFFICIAL, is_test_data=False, methods=(METHOD,), clauses=(CLAUSE,))
        reg.add_parameter(CODE, EID, ParameterRecord("pA", "[تست]", 10.0, "kN"))
        reg.add_parameter(CODE, EID, ParameterRecord("pB", "[تست]", 100.0, "mm2"))
        fx.activate(reg, CODE, EID)
        policy = ProjectCodePolicy("G21C", "2030-06-01")
        fx.pin(policy, reg, CODE, EID, actor="u")
        ctx = DesignContext.from_project(policy, reg, CODE, METHOD)
        reg.register_formula(CODE, EID, _formula(), actor="t", reason="[تست]")
        for fid in ("structural.never_registered", "structural.example"):
            with self.subTest(formula=fid):
                result = CapacityResult("chk", (CLAUSE,), (fid,), capacity=10.0, demand=5.0)
                with self.assertRaises(NotVerified):
                    result.require_formulas(ctx, reg)

    def test_capacity_gate_passes_only_when_no_formula_is_cited_and_the_context_is_valid(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family(CODE, "IR", "[تست]", "[تست]")
        reg.add_edition(CODE, EID, "[تست]", "edition", issued_date="2030-02-01", effective_from="2030-03-01",
                        source=fx.OFFICIAL, is_test_data=False, methods=(METHOD,), clauses=(CLAUSE,))
        reg.add_parameter(CODE, EID, ParameterRecord("pA", "[تست]", 10.0, "kN"))
        fx.activate(reg, CODE, EID)
        policy = ProjectCodePolicy("G21C2", "2030-06-01")
        fx.pin(policy, reg, CODE, EID, actor="u")
        ctx = DesignContext.from_project(policy, reg, CODE, METHOD)
        self.assertTrue(CapacityResult("chk", (CLAUSE,), (), capacity=10.0, demand=5.0).require_formulas(ctx, reg))


if __name__ == "__main__":
    unittest.main()
