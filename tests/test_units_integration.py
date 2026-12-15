"""Task 5 integration tests: unit boundaries across formula validation, loading, overrides and parameters.

Each test runs the production path it names. Positive controls sit beside every refusal, so a refusal cannot be
explained by a broken fixture. Synthetic ("[تست]") fixtures only; no engineering value or provision is asserted.
"""

import dataclasses
import json
import unittest

import codes_fixtures as fx
from structpin.codes import CodeRegistry, ParameterRecord, RegistryError
from structpin.codes.formulas import FormulaError, FormulaRecord, Variable, formula_digest, validate_formula
from structpin.codes.project import OverrideRecord
from structpin.units import REGISTRY

CLAUSE = "[تست] بند"


def _formula(expression, variables, output_unit):
    return FormulaRecord(formula_id="structural.i", code_id="c", edition_id="e", clause_ref=CLAUSE,
                         output_name="y", output_unit=output_unit, variables=variables,
                         expression_json=json.dumps(expression, sort_keys=True), conditions=(), assumptions=(),
                         source_sha256="0" * 64, is_test_data=False)


def _validate(formula):
    return validate_formula(formula, edition_clauses=(CLAUSE,), edition_parameters={},
                            edition_source_sha256="0" * 64)


class AffineUnitsInFormulasTest(unittest.TestCase):
    """Affine (absolute-temperature) units can never be evaluated by linear formula arithmetic, so the validator
    must refuse them up front, exactly where the evaluator would later refuse them."""

    def test_a_linear_temperature_variable_and_output_are_accepted_as_positive_control(self):
        formula = _formula({"op": "var", "name": "T"}, (Variable("T", "K", "input"),), "K")
        self.assertTrue(_validate(formula))

    def test_an_affine_variable_is_refused_at_validation(self):
        formula = _formula({"op": "var", "name": "T"}, (Variable("T", "degC", "input"),), "K")
        with self.assertRaisesRegex(FormulaError, "آفین"):
            _validate(formula)

    def test_an_affine_output_is_refused_at_validation(self):
        formula = _formula({"op": "var", "name": "T"}, (Variable("T", "K", "input"),), "degC")
        with self.assertRaisesRegex(FormulaError, "آفین"):
            _validate(formula)

    def test_an_affine_constant_is_refused_at_validation(self):
        formula = _formula({"op": "const", "value": 20.0, "unit": "degC"}, (), "K")
        with self.assertRaisesRegex(FormulaError, "آفین"):
            _validate(formula)

    def test_an_affine_unit_in_a_stored_record_is_refused_on_load(self):
        data = {"formula_id": "structural.legacy", "code_id": "c", "edition_id": "e", "clause_ref": CLAUSE,
                "output_name": "y", "output_unit": "K", "variables": [{"name": "T", "unit": "degF",
                                                                        "binding": "input", "param_id": ""}],
                "expression_json": '{"op":"var","name":"T"}', "conditions": [], "assumptions": [],
                "source_sha256": "0" * 64, "is_test_data": False}
        with self.assertRaisesRegex(FormulaError, "آفین"):
            FormulaRecord.from_dict(data)

    def test_a_linear_interval_unit_remains_valid_in_formulas(self):
        formula = _formula({"op": "var", "name": "D"}, (Variable("D", "delta_degC", "input"),), "delta_K")
        self.assertTrue(_validate(formula))


class LegacyRecordIdentityTest(unittest.TestCase):
    """A stored record whose units are spelled by an alias is a different record from its canonical twin.
    Its digest must reflect what was stored, so a legacy record is never silently rewritten."""

    def test_stored_alias_and_canonical_records_have_distinct_digests_but_load_to_the_same_meaning(self):
        base = {"formula_id": "structural.legacy", "code_id": "c", "edition_id": "e", "clause_ref": CLAUSE,
                "output_name": "y", "output_unit": "dimensionless", "variables": [],
                "expression_json": '{"op":"const","value":1}', "conditions": [], "assumptions": [],
                "source_sha256": "0" * 64, "is_test_data": False}
        alias = FormulaRecord.from_dict(base)
        canonical = FormulaRecord.from_dict(dict(base, output_unit="-"))
        self.assertNotEqual(formula_digest(alias), formula_digest(canonical))
        self.assertEqual(REGISTRY.resolve(alias.output_unit), REGISTRY.resolve(canonical.output_unit))


def _pinned_registry():
    from test_s5_approvals import _pinned
    return _pinned()


class OverrideUnitIdentityTest(unittest.TestCase):
    """An override names the parameter's unit. The same unit spelled by an alias must be accepted, and a
    different unit must still be refused."""

    def _override(self, reg, policy, unit):
        from test_s5_approvals import _override_for, _approve_override
        probe = _override_for(reg, policy, unit=unit)
        aid = _approve_override(reg, probe)
        return dataclasses.replace(probe, approval_id=aid)

    def test_an_override_with_the_parameter_unit_in_canonical_spelling_is_accepted_as_positive_control(self):
        reg, policy = _pinned_registry()
        override = self._override(reg, policy, unit="-")
        self.assertTrue(policy.authoritative_snapshot(reg, overrides=[override]).overrides)

    def test_an_override_with_the_same_unit_spelled_by_alias_is_accepted(self):
        reg, policy = _pinned_registry()
        override = self._override(reg, policy, unit="dimensionless")
        self.assertTrue(policy.authoritative_snapshot(reg, overrides=[override]).overrides)

    def test_an_override_with_a_different_unit_is_still_refused(self):
        reg, policy = _pinned_registry()
        override = self._override(reg, policy, unit="MPa")
        with self.assertRaisesRegex(RegistryError, "واحد"):
            policy.authoritative_snapshot(reg, overrides=[override])


class ParameterUnitLoadBoundaryTest(unittest.TestCase):
    """A document is a construction boundary too: a legacy or stored parameter with an unknown unit must not load,
    while a legitimate alias must still load and keep its stored spelling."""

    def _document(self, unit):
        from structpin.codes.persistence import export_document
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family("c", "IR", "[تست]", "[تست]")
        reg.add_edition("c", "c.e", "[تست]", "edition", issued_date="2030-02-01", effective_from="2030-03-01",
                        source=fx.OFFICIAL, is_test_data=False, methods=("[تست] روش",), clauses=(CLAUSE,))
        ed = reg.get_edition("c", "c.e")
        ed.parameters["P1"] = ParameterRecord("P1", CLAUSE, 1.0, unit)
        reg._refresh_data_hash(ed, changed_by="boundary-test")
        return reg, export_document(reg)

    def test_a_document_with_an_alias_unit_still_loads_with_its_stored_spelling(self):
        from structpin.codes.persistence import load_registry_document
        reg, doc = self._document("dimensionless")
        loaded = load_registry_document(doc, principals=reg.principals)
        self.assertEqual(loaded.get_edition("c", "c.e").parameters["P1"].unit, "dimensionless")

    def test_a_document_with_an_unknown_unit_is_refused_on_load(self):
        from structpin.codes.persistence import load_registry_document
        reg, doc = self._document("furlong")
        with self.assertRaisesRegex(RegistryError, "واحد"):
            load_registry_document(doc, principals=reg.principals)


class ParameterUnitConstructionTest(unittest.TestCase):
    """Edition parameters are the construction point for unit data: an unknown unit must not enter an edition."""

    def _edition(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family("c", "IR", "[تست]", "[تست]")
        reg.add_edition("c", "c.e", "[تست]", "edition", issued_date="2030-02-01", effective_from="2030-03-01",
                        source=fx.OFFICIAL, is_test_data=False, methods=("[تست] روش",), clauses=(CLAUSE,))
        return reg

    def test_a_parameter_with_a_known_alias_unit_is_accepted_as_positive_control(self):
        reg = self._edition()
        reg.add_parameter("c", "c.e", ParameterRecord("P1", CLAUSE, 1.0, "dimensionless"))
        self.assertIn("P1", reg.get_edition("c", "c.e").parameters)

    def test_a_parameter_with_an_unknown_unit_is_refused_at_construction(self):
        reg = self._edition()
        with self.assertRaisesRegex(RegistryError, "واحد"):
            reg.add_parameter("c", "c.e", ParameterRecord("P9", CLAUSE, 1.0, "furlong"))
        self.assertNotIn("P9", reg.get_edition("c", "c.e").parameters)


if __name__ == "__main__":
    unittest.main()
