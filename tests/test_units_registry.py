"""Single authoritative unit registry (structpin.units): meaning, compatibility, temperature, migration.

Golden values are the exact definitions of every unit that existed in the two previous tables, read from
the pre-unification code (inventory before the change). They prove that no existing unit changed meaning.
Synthetic ("[تست]") fixtures only; no engineering value or code provision is asserted.
"""

import ast
import json
import pathlib
import unittest
from fractions import Fraction

from structpin import quantities as Q
from structpin.codes import formulas as F
from structpin.units import (
    BASE_DIMENSIONS, Dimension, REGISTRY, TEMPERATURE, UnitError, UnitRegistry, _QUANTITY_UNITS, _build_definitions,
)

SRC = pathlib.Path(__file__).resolve().parents[1] / "src" / "structpin"

# (identifier, dimension (M, L, T, Theta), exact factor) — every unit of the two previous tables.
GOLDEN_PREVIOUS_UNITS = [
    ("-", (0, 0, 0, 0), "1"), ("Pa", (1, -1, -2, 0), "1"), ("kPa", (1, -1, -2, 0), "1000"),
    ("MPa", (1, -1, -2, 0), "1000000"), ("GPa", (1, -1, -2, 0), "1000000000"),
    ("kg/m3", (1, -3, 0, 0), "1"), ("g/cm3", (1, -3, 0, 0), "1000"),
    ("m", (0, 1, 0, 0), "1"), ("cm", (0, 1, 0, 0), "1/100"), ("mm", (0, 1, 0, 0), "1/1000"),
    ("m2", (0, 2, 0, 0), "1"), ("cm2", (0, 2, 0, 0), "1/10000"), ("mm2", (0, 2, 0, 0), "1/1000000"),
    ("m3", (0, 3, 0, 0), "1"), ("cm3", (0, 3, 0, 0), "1/1000000"), ("mm3", (0, 3, 0, 0), "1/1000000000"),
    ("m4", (0, 4, 0, 0), "1"), ("cm4", (0, 4, 0, 0), "1/100000000"),
    ("mm4", (0, 4, 0, 0), "1/1000000000000"),
    ("m6", (0, 6, 0, 0), "1"), ("mm6", (0, 6, 0, 0), "1/1000000000000000000"),
    ("N", (1, 1, -2, 0), "1"), ("kN", (1, 1, -2, 0), "1000"), ("MN", (1, 1, -2, 0), "1000000"),
    ("N.m", (1, 2, -2, 0), "1"), ("kN.m", (1, 2, -2, 0), "1000"), ("N.mm", (1, 2, -2, 0), "1/1000"),
    ("kN.mm", (1, 2, -2, 0), "1"),
    ("kg", (1, 0, 0, 0), "1"), ("s", (0, 0, 0, 1)[:0] + (0, 0, 1, 0), "1"),
]


class GoldenMeaningTest(unittest.TestCase):
    """Every previously supported unit keeps its dimension and factor exactly."""

    def test_every_previous_unit_retains_its_dimension_and_exact_factor(self):
        for symbol, dims, factor in GOLDEN_PREVIOUS_UNITS:
            with self.subTest(unit=symbol):
                unit = REGISTRY.unit(symbol)
                self.assertEqual(REGISTRY.dimension(symbol).as_tuple(), dims)
                self.assertEqual(unit.factor, Fraction(factor))

    def test_the_dimensionless_alias_resolves_to_the_dimensionless_identifier(self):
        self.assertEqual(REGISTRY.resolve("dimensionless"), "-")

    def test_formula_factors_agree_with_the_registry(self):
        for symbol in ("m", "mm", "mm2", "kN", "N", "Pa", "MPa", "kg", "s"):
            with self.subTest(unit=symbol):
                self.assertEqual(F._factor(symbol), float(REGISTRY.unit(symbol).factor))

    def test_formula_dimensions_agree_with_the_registry_including_theta(self):
        for symbol in ("N", "MPa", "mm2", "m", "kg", "s"):
            with self.subTest(unit=symbol):
                self.assertEqual(F._dim(symbol), REGISTRY.dimension(symbol))


class SingleSourceTest(unittest.TestCase):

    def test_steel_quantities_and_formula_units_are_the_same_registry_object(self):
        self.assertIs(Q.QUANTITIES, REGISTRY.quantities)
        self.assertIs(Q.UNITS, REGISTRY.units)
        self.assertIs(F.REGISTRY, REGISTRY)

    def test_no_module_defines_an_independent_unit_table(self):
        """A dict literal keyed by unit symbols may appear only in units.py."""
        unit_keys = {"kN", "MPa", "mm2", "Pa"}
        offenders = []
        for path in SRC.rglob("*.py"):
            if path.name == "units.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Dict):
                    keys = {k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
                    if len(keys & unit_keys) >= 2:
                        offenders.append(f"{path.relative_to(SRC).as_posix()}:{node.lineno}")
        self.assertEqual(offenders, [])

    def test_the_formula_module_owns_no_unit_table(self):
        self.assertFalse(hasattr(F, "UNIT_TABLE"))

    def test_the_registry_has_one_definition_per_identifier(self):
        ids = list(REGISTRY.units)
        self.assertEqual(len(ids), len(set(ids)))


class TemperatureDimensionTest(unittest.TestCase):

    def test_temperature_is_an_independent_base_dimension_not_dimensionless(self):
        self.assertEqual(BASE_DIMENSIONS, ("M", "L", "T", "Theta"))
        self.assertEqual(TEMPERATURE.as_tuple(), (0, 0, 0, 1))
        self.assertNotEqual(REGISTRY.dimension("K"), REGISTRY.dimension("-"))

    def test_mechanical_dimensions_are_unchanged_by_the_new_base(self):
        self.assertEqual(REGISTRY.dimension("MPa").as_tuple(), (1, -1, -2, 0))
        self.assertEqual(REGISTRY.dimension("N.m").as_tuple(), (1, 2, -2, 0))

    def test_dimension_arithmetic_keeps_theta(self):
        self.assertEqual((TEMPERATURE * TEMPERATURE).Theta, 2)
        self.assertEqual((TEMPERATURE / TEMPERATURE).as_tuple(), (0, 0, 0, 0))


class AbsoluteTemperatureTest(unittest.TestCase):

    def test_kelvin_is_canonical(self):
        self.assertEqual(REGISTRY.canonical("temperature"), "K")
        self.assertEqual(REGISTRY.to_canonical(300, "K"), (300.0, "K"))

    def test_celsius_is_offset_not_scaled(self):
        self.assertEqual(REGISTRY.to_canonical(0, "degC"), (273.15, "K"))
        self.assertEqual(REGISTRY.convert(100, "degC", "K"), 373.15)

    def test_fahrenheit_uses_the_exact_affine_map(self):
        self.assertEqual(REGISTRY.to_canonical(32, "degF"), (273.15, "K"))
        self.assertEqual(REGISTRY.convert(212, "degF", "degC"), 100.0)
        self.assertEqual(REGISTRY.convert(100, "degC", "degF"), 212.0)

    def test_absolute_temperature_is_not_a_linear_factor(self):
        """Celsius and Fahrenheit must not share the linear conversion used for intervals."""
        self.assertNotEqual(REGISTRY.convert(10, "degC", "K") - 10, 0)
        self.assertEqual(REGISTRY.convert(0, "degC", "K") - REGISTRY.convert(0, "K", "K"), 273.15)

    def test_formulas_refuse_an_affine_unit_in_linear_arithmetic(self):
        with self.assertRaisesRegex(F.FormulaError, "آفین"):
            F._factor("degC")
        with self.assertRaisesRegex(F.FormulaError, "آفین"):
            F._factor("degF")


class TemperatureIntervalTest(unittest.TestCase):

    def test_interval_conversions_are_purely_linear(self):
        self.assertEqual(REGISTRY.convert(10, "delta_degC", "delta_K"), 10.0)
        self.assertEqual(REGISTRY.convert(100, "delta_degC", "delta_degF"), 180.0)
        self.assertEqual(REGISTRY.convert(180, "delta_degF", "delta_degC"), 100.0)

    def test_an_interval_is_not_an_absolute_temperature(self):
        with self.assertRaises(UnitError):
            REGISTRY.convert(10, "degC", "delta_degC")
        with self.assertRaises(UnitError):
            REGISTRY.convert(10, "delta_degC", "K")

    def test_absolute_and_interval_quantities_are_distinct_quantities_of_one_dimension(self):
        self.assertEqual(REGISTRY.dimension("K"), REGISTRY.dimension("delta_K"))
        self.assertFalse(REGISTRY.compatible("K", "delta_K"))
        self.assertTrue(REGISTRY.compatible("delta_degC", "delta_degF"))

    def test_a_temperature_tolerance_must_be_an_interval(self):
        self.assertAlmostEqual(Q.canonical_tolerance("temperature", 5, "delta_degF"), 5 * 5 / 9)
        with self.assertRaises(UnitError):
            Q.canonical_tolerance("temperature", 5, "degC")

    def test_a_temperature_condition_is_canonicalised_as_an_absolute_value(self):
        self.assertEqual(Q.canonical_value("temperature", 20, "degC"), (293.15, "K"))
        with self.assertRaises(UnitError):
            Q.canonical_value("temperature", 20, "delta_degC")


class RejectionTest(unittest.TestCase):

    def test_unknown_units_are_rejected_everywhere(self):
        with self.assertRaises(UnitError):
            REGISTRY.resolve("furlong")
        with self.assertRaises(UnitError):
            Q.canonical_value("Fy", 1, "furlong")
        with self.assertRaises(F.FormulaError):
            F._factor("furlong")
        with self.assertRaises(F.FormulaError):
            F._dim("furlong")

    def test_incompatible_dimensions_are_rejected(self):
        with self.assertRaises(UnitError):
            REGISTRY.convert(1, "kN", "m")
        with self.assertRaises(UnitError):
            Q.canonical_value("Fy", 1, "mm")

    def test_same_dimension_different_quantity_is_a_semantic_mismatch(self):
        """Temperature and temperature interval share Θ, but are different quantities."""
        with self.assertRaises(UnitError):
            Q.canonical_value("temperature", 1, "delta_K")
        self.assertFalse(REGISTRY.compatible("degC", "delta_degC"))

    def test_moment_and_force_stay_distinct_quantities(self):
        self.assertFalse(REGISTRY.compatible("N", "N.m"))
        with self.assertRaises(UnitError):
            Q.canonical_value("axial_force", 1, "N.m")

    def test_dimensionless_values_do_not_become_physical(self):
        self.assertFalse(REGISTRY.compatible("-", "MPa"))
        with self.assertRaises(UnitError):
            Q.canonical_value("nu", 0.3, "MPa")
        with self.assertRaises(UnitError):
            Q.canonical_value("load_factor", 1.4, "MPa")

    def test_torsion_and_second_moment_share_a_dimension_but_not_an_unchecked_binding(self):
        self.assertEqual(REGISTRY.dimension("m4"), REGISTRY.dimension("m4"))
        self.assertEqual(Q.property_def("J").quantity, Q.property_def("Ix").quantity)
        self.assertNotEqual(Q.property_def("J").meaning, Q.property_def("Ix").meaning)


class ConditionFormatTest(unittest.TestCase):

    def test_a_condition_is_a_validated_triple(self):
        from structpin.design.steel.gate import _conditions
        self.assertEqual(_conditions((("temperature", 20, "degC"),)), (("temperature", 293.15, "K"),))

    def test_the_unitless_pair_format_is_refused(self):
        from structpin.design.steel.gate import _conditions
        with self.assertRaisesRegex(ValueError, "سه‌تایی"):
            _conditions((("temperature", 20),))

    def test_an_unknown_condition_key_is_refused(self):
        from structpin.design.steel.gate import _conditions
        with self.assertRaises(Exception):
            _conditions((("pressure_hint", 1, "MPa"),))

    def test_a_non_condition_property_cannot_be_a_condition(self):
        from structpin.design.steel.gate import _conditions
        with self.assertRaisesRegex(ValueError, "شرط کاربرد تعریف‌شده نیست"):
            _conditions((("Fy", 1, "MPa"),))


class SerialisationAndIdentityTest(unittest.TestCase):

    def test_the_registry_document_is_deterministic(self):
        self.assertEqual(REGISTRY.serialise(), REGISTRY.serialise())
        self.assertEqual(REGISTRY.digest(), REGISTRY.digest())
        json.loads(REGISTRY.serialise())

    def test_the_digest_changes_when_any_definition_changes(self):
        quantities, units = _build_definitions()
        units = dict(units)
        units["MPa"] = type(units["MPa"])("MPa", "stress", Fraction(1000), Fraction(0), ())
        self.assertNotEqual(UnitRegistry(quantities, units).digest(), REGISTRY.digest())

    def test_an_alias_and_its_identifier_produce_the_same_stored_formula(self):
        from structpin.codes.formulas import FormulaRecord, Variable, formula_digest, normalise_formula_units
        base = dict(formula_id="structural.alias", code_id="c", edition_id="e", clause_ref="[تست]",
                    output_name="y", output_unit="-", variables=(Variable("A", "kN", "input"),),
                    expression_json='{"op":"var","name":"A"}', conditions=(), assumptions=(),
                    source_sha256="0" * 64, is_test_data=False)
        alias = FormulaRecord(**dict(base, output_unit="dimensionless"))
        canonical = FormulaRecord(**base)
        self.assertEqual(formula_digest(normalise_formula_units(alias)), formula_digest(canonical))
        self.assertNotEqual(formula_digest(alias), formula_digest(canonical))

    def test_a_stored_record_with_an_unknown_unit_is_rejected_on_load(self):
        from structpin.codes.formulas import FormulaRecord
        data = {"formula_id": "structural.legacy", "code_id": "c", "edition_id": "e", "clause_ref": "[تست]",
                "output_name": "y", "output_unit": "furlong", "variables": [],
                "expression_json": '{"op":"const","value":1}', "conditions": [], "assumptions": [],
                "source_sha256": "0" * 64, "is_test_data": False}
        with self.assertRaises(F.FormulaError):
            FormulaRecord.from_dict(data)

    def test_a_legacy_alias_record_still_loads_with_its_stored_meaning(self):
        from structpin.codes.formulas import FormulaRecord
        data = {"formula_id": "structural.legacy", "code_id": "c", "edition_id": "e", "clause_ref": "[تست]",
                "output_name": "y", "output_unit": "dimensionless", "variables": [],
                "expression_json": '{"op":"const","value":1}', "conditions": [], "assumptions": [],
                "source_sha256": "0" * 64, "is_test_data": False}
        loaded = FormulaRecord.from_dict(data)
        self.assertEqual(loaded.output_unit, "dimensionless")       # stored text is never rewritten on load


class FormulaAliasAndThetaTest(unittest.TestCase):

    def _formula(self, expression, variables, output_unit):
        from structpin.codes.formulas import FormulaRecord
        import json
        return FormulaRecord(formula_id="structural.t", code_id="c", edition_id="e", clause_ref="[تست]",
                             output_name="y", output_unit=output_unit, variables=variables,
                             expression_json=json.dumps(expression, sort_keys=True), conditions=(),
                             assumptions=(), source_sha256="0" * 64, is_test_data=False)

    def test_a_variable_given_by_alias_is_stored_by_identifier(self):
        from structpin.codes.formulas import Variable, normalise_formula_units
        formula = self._formula({"op": "var", "name": "R"}, (Variable("R", "dimensionless", "input"),), "-")
        normalised = normalise_formula_units(formula)
        self.assertEqual(normalised.variables[0].unit, "-")
        self.assertEqual(normalised.output_unit, "-")

    def test_a_variable_alias_and_its_identifier_yield_the_same_stored_identity(self):
        """Stored identity must not depend on the spelling of a variable's unit: alias and identifier agree."""
        from structpin.codes.formulas import Variable, formula_digest, normalise_formula_units
        expression = {"op": "var", "name": "R"}
        alias = self._formula(expression, (Variable("R", "dimensionless", "input"),), "-")
        canonical = self._formula(expression, (Variable("R", "-", "input"),), "-")
        self.assertNotEqual(formula_digest(alias), formula_digest(canonical))   # the raw spellings differ
        self.assertEqual(formula_digest(normalise_formula_units(alias)),
                         formula_digest(normalise_formula_units(canonical)))

    def test_temperature_flows_through_multiplication_in_formula_validation(self):
        """A temperature (Θ) times a dimensionless factor is a temperature. Dropping Θ would refuse this."""
        from structpin.codes.formulas import Variable, validate_formula
        formula = self._formula({"op": "mul", "left": {"op": "var", "name": "T"},
                                 "right": {"op": "var", "name": "X"}},
                                (Variable("T", "K", "input"), Variable("X", "-", "input")), "K")
        self.assertTrue(validate_formula(formula, edition_clauses=("[تست]",), edition_parameters={},
                                         edition_source_sha256="0" * 64))

    def test_temperature_times_a_dimensionless_constant_keeps_theta_through_the_output_check(self):
        """Θ must survive the mul branch of the formula validator: the combined dimension is still a temperature,
        so a kelvin output is accepted, and the combined dimension is exactly Θ¹ (not Θ⁰)."""
        from structpin.codes.formulas import Variable, validate_formula, _check_expression_text
        import json
        expression = {"op": "mul", "left": {"op": "var", "name": "T"},
                      "right": {"op": "const", "value": 2.5}}
        formula = self._formula(expression, (Variable("T", "K", "input"),), "K")
        names = {"T": REGISTRY.dimension("K")}
        self.assertEqual(_check_expression_text(json.dumps(expression, sort_keys=True), names), TEMPERATURE)
        self.assertTrue(validate_formula(formula, edition_clauses=("[تست]",), edition_parameters={},
                                         edition_source_sha256="0" * 64))

    def test_temperature_times_a_dimensionless_constant_is_refused_for_a_mechanical_output(self):
        """Negative: the Θ-carrying product must not validate against a stress output."""
        from structpin.codes.formulas import Variable, validate_formula
        expression = {"op": "mul", "left": {"op": "var", "name": "T"},
                      "right": {"op": "const", "value": 2.5}}
        formula = self._formula(expression, (Variable("T", "K", "input"),), "MPa")
        with self.assertRaisesRegex(F.FormulaError, "بعد عبارت"):
            validate_formula(formula, edition_clauses=("[تست]",), edition_parameters={},
                             edition_source_sha256="0" * 64)

    def test_a_temperature_cannot_be_an_output_of_a_product_of_two_temperatures(self):
        """Θ² has no registered unit; the output check must refuse rather than reinterpret it."""
        from structpin.codes.formulas import Variable, validate_formula
        formula = self._formula({"op": "mul", "left": {"op": "var", "name": "T"},
                                 "right": {"op": "var", "name": "T"}}, (Variable("T", "K", "input"),), "K")
        with self.assertRaises(F.FormulaError):
            validate_formula(formula, edition_clauses=("[تست]",), edition_parameters={},
                             edition_source_sha256="0" * 64)


class NoDuplicateMappingTest(unittest.TestCase):

    def test_no_source_module_maps_a_quantity_to_a_literal_unit_identifier(self):
        """A dictionary value equal to a registered unit identifier, outside units.py, is a second definition."""
        ids = set(REGISTRY.units)
        offenders = []
        for path in SRC.rglob("*.py"):
            if path.name == "units.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Dict):
                    for value in node.values:
                        if isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value in ids:
                            offenders.append(f"{path.relative_to(SRC).as_posix()}:{value.lineno}:{value.value}")
        self.assertEqual(offenders, [])


class FormulaAndSteelUseTheSameDefinitionsTest(unittest.TestCase):

    def test_a_stress_bound_in_pascals_converts_exactly_to_a_megapascal_formula_input(self):
        from structpin.design.steel.gate import PropertyOrigin, bind_non_code, formula_inputs
        from structpin.codes.formulas import FormulaRecord, Variable
        formula = FormulaRecord(formula_id="structural.s", code_id="c", edition_id="e", clause_ref="[تست]",
                                output_name="y", output_unit="MPa", variables=(Variable("S", "MPa", "input"),),
                                expression_json='{"op":"var","name":"S"}', conditions=(), assumptions=(),
                                source_sha256="0" * 64, is_test_data=False)
        bound = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        numbers = formula_inputs(formula, {"S": bound}, None, None, None)
        self.assertEqual(numbers["S"], REGISTRY.convert(355000000.0, "Pa", "MPa"))
        self.assertAlmostEqual(numbers["S"], 355.0, places=9)


if __name__ == "__main__":
    unittest.main()
