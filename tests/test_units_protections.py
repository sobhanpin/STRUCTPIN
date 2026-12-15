"""Protection tests from the Task 4 mutation campaign (each one closes a demonstrated coverage gap).

Every test asserts observable behaviour of the production registry, formula validator, or registration path, or
of the structural guard. Synthetic fixtures only. No engineering value or code provision is asserted.
"""

import dataclasses
import json
import shutil
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

import codes_fixtures as fx
from structpin import units as U
from structpin.codes import CodeRegistry, ParameterRecord
from structpin.codes.formulas import FormulaError, FormulaRecord, Variable, validate_formula
from structpin.units import REGISTRY, TEMPERATURE, Dimension, UnitRegistry

SRC_ROOT = Path(__file__).resolve().parents[1] / "src" / "structpin"


def _definitions():
    quantities, units = U._build_definitions()
    return dict(quantities), dict(units)


def _formula(expression, variables, output_unit, *, binding_params=None):
    return FormulaRecord(formula_id="structural.p", code_id="c", edition_id="e", clause_ref="[تست] بند",
                         output_name="y", output_unit=output_unit, variables=variables,
                         expression_json=json.dumps(expression, sort_keys=True), conditions=(), assumptions=(),
                         source_sha256="0" * 64, is_test_data=False)


def _validate(formula, params=None):
    return validate_formula(formula, edition_clauses=("[تست] بند",), edition_parameters=params or {},
                            edition_source_sha256="0" * 64)


class RegistrySelfCheckTest(unittest.TestCase):
    """The registry refuses an internally inconsistent definition set (AR: self-check at construction)."""

    def test_a_canonical_unit_with_a_scale_other_than_one_is_refused(self):
        quantities, units = _definitions()
        units["Pa"] = dataclasses.replace(units["Pa"], factor=Fraction(2))
        with self.assertRaisesRegex(RuntimeError, "ضریب ۱"):
            UnitRegistry(quantities, units)

    def test_a_canonical_unit_with_an_offset_is_refused(self):
        quantities, units = _definitions()
        units["K"] = dataclasses.replace(units["K"], offset=Fraction(1))
        with self.assertRaisesRegex(RuntimeError, "جابه‌جایی ۰"):
            UnitRegistry(quantities, units)

    def test_an_offset_on_a_linear_unit_is_refused(self):
        quantities, units = _definitions()
        units["cm"] = dataclasses.replace(units["cm"], offset=Fraction(1))
        with self.assertRaisesRegex(RuntimeError, "فقط برای دمای مطلق"):
            UnitRegistry(quantities, units)

    def test_a_non_positive_scale_factor_is_refused(self):
        quantities, units = _definitions()
        units["cm"] = dataclasses.replace(units["cm"], factor=Fraction(0))
        with self.assertRaisesRegex(RuntimeError, "باید مثبت"):
            UnitRegistry(quantities, units)

    def test_a_canonical_unit_that_claims_another_quantity_is_refused(self):
        """Both the canonical clause and the per-quantity loop guard this; the test pins the combined behaviour."""
        quantities, units = _definitions()
        units["m"] = dataclasses.replace(units["m"], quantity="area")
        with self.assertRaises(RuntimeError):
            UnitRegistry(quantities, units)


class RegistryUniquenessTest(unittest.TestCase):

    def test_a_duplicate_unit_identifier_in_the_definitions_is_refused(self):
        data = dict(U._QUANTITY_UNITS)
        data["stress_again"] = (U.PRESSURE, "Pa", [U._u("stress", "MPa", "1")])
        with mock.patch.object(U, "_QUANTITY_UNITS", data):
            with self.assertRaisesRegex(RuntimeError, "تکراری"):
                U._build_definitions()

    def test_an_alias_that_collides_with_another_identifier_is_refused(self):
        quantities, units = _definitions()
        units["cm"] = dataclasses.replace(units["cm"], aliases=("mm",))
        with self.assertRaisesRegex(RuntimeError, "برخورد نام"):
            UnitRegistry(quantities, units)


class RegistryDigestTest(unittest.TestCase):

    def test_changing_an_offset_changes_the_registry_identity(self):
        quantities, units = _definitions()
        units["degC"] = dataclasses.replace(units["degC"], offset=Fraction(27316, 100))
        self.assertNotEqual(UnitRegistry(quantities, units).digest(), REGISTRY.digest())


class ThetaDivisionAndPowerTest(unittest.TestCase):
    """Θ must follow division and integer powers, not only multiplication. Inputs are chosen so that a dropped Θ
    changes the result (T/T is zero under both correct and corrupted arithmetic, so it cannot detect either)."""

    def test_division_removes_theta_by_its_exponent_not_discards_it(self):
        self.assertEqual((TEMPERATURE * TEMPERATURE) / TEMPERATURE, TEMPERATURE)

    def test_a_power_multiplies_theta_by_the_exponent(self):
        self.assertEqual(TEMPERATURE ** 2, Dimension(Theta=2))

    def test_a_temperature_squared_over_a_temperature_validates_as_a_temperature_in_formulas(self):
        formula = _formula({"op": "div", "left": {"op": "mul", "left": {"op": "var", "name": "T"},
                                                  "right": {"op": "var", "name": "T"}},
                            "right": {"op": "var", "name": "T"}},
                           (Variable("T", "K", "input"),), "K")
        self.assertTrue(_validate(formula))

    def test_a_squared_length_validates_as_an_area_in_formulas(self):
        formula = _formula({"op": "pow", "base": {"op": "var", "name": "L"}, "exponent": 2},
                           (Variable("L", "m", "input"),), "m2")
        self.assertTrue(_validate(formula))


class ParameterUnitIdentityTest(unittest.TestCase):

    def test_a_parameter_spelled_by_alias_matches_its_identifier_in_a_formula(self):
        """'dimensionless' and '-' are the same unit: the parameter binding must accept either spelling."""
        formula = _formula({"op": "var", "name": "R"}, (Variable("R", "-", "parameter", "p"),), "-")
        params = {"p": ParameterRecord("p", "[تست] بند", 1.0, "dimensionless")}
        self.assertTrue(_validate(formula, params))

    def test_a_parameter_with_a_different_dimension_is_still_refused(self):
        formula = _formula({"op": "var", "name": "R"}, (Variable("R", "N", "parameter", "p"),), "N")
        params = {"p": ParameterRecord("p", "[تست] بند", 1.0, "kN")}
        with self.assertRaises(FormulaError):
            _validate(formula, params)


class RegistrationNormalisesUnitsTest(unittest.TestCase):
    """Registration through the registry stores the canonical identifier, not the alias the caller typed."""

    def test_a_formula_registered_with_an_alias_output_is_stored_canonically(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family("g21u.c", "IR", "[تست]", "[تست]")
        reg.add_edition("g21u.c", "g21u.c.ed1", "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                        methods=("[تست] روش",), clauses=("[تست] بند",))
        formula = _formula({"op": "var", "name": "R"}, (Variable("R", "-", "input"),), "dimensionless")
        formula = dataclasses.replace(formula, code_id="g21u.c", edition_id="g21u.c.ed1",
                                      source_sha256=fx.HASH_SRC, clause_ref="[تست] بند")
        reg.register_formula("g21u.c", "g21u.c.ed1", formula, actor="u", reason="[تست]")
        stored = reg.get_formula("g21u.c", "g21u.c.ed1", "structural.p")
        self.assertEqual(stored.output_unit, "-")


class RecursiveGuardTest(unittest.TestCase):
    """The structural guard must examine every production module, including subpackages."""

    def test_a_duplicate_table_in_a_subpackage_is_rejected(self):
        import test_unit_registry_structure as guard
        tmp = Path(tempfile.mkdtemp(prefix="g21u-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        copy = tmp / "structpin"
        shutil.copytree(SRC_ROOT, copy, ignore=shutil.ignore_patterns("__pycache__"))
        (copy / "fem" / "shadow_units.py").write_text('SCALE = {"kN": "1000", "MPa": "1000000"}\n', encoding="utf-8")
        found = guard.scan_tree(copy)
        self.assertTrue(any("fem/shadow_units.py" in v and "AR-U1/D1" in v for v in found), found)


if __name__ == "__main__":
    unittest.main()
