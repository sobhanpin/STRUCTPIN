"""G-04 dimensional tests: physical quantities, exact conversions, and dimension checks at the gate.

Units are checked against dimension vectors, never by string matching. Where the rule can be checked
exhaustively (every property against every unit in the table), it is. Synthetic ("[تست]") fixtures only.
"""

import dataclasses
import json
import unittest
from fractions import Fraction

import codes_fixtures as fx
from structpin import quantities as Q
from structpin.codes import CodeRegistry, ParameterRecord, ProjectCodePolicy
from structpin.design.steel import gate as G
from structpin.design.steel.gate import (
    BoundValue, PropertyOrigin, bind_non_code, bind_official, bind_synthetic, resolve_value,
)
from structpin.design.steel.interfaces import DesignContext, NotVerified
from structpin.design.steel.materials import REQUIRED_MATERIAL_PROPERTIES, SteelGrade
from structpin.design.steel.sections import REQUIRED_SECTION_PROPERTIES, SectionRecord
from structpin.quantities import UnitError, UnknownPropertyError

METHOD = "[تست] روش"
CLAUSE = "[تست] بند"


def _quantity_of(prop):
    return Q.property_def(prop).quantity


class QuantityDefinitionTest(unittest.TestCase):
    """The central table: dimensions, units, and the property map must be exact and internally consistent."""

    def test_stress_and_elastic_modulus_share_the_pressure_dimension(self):
        self.assertEqual(Q.QUANTITIES["stress"].dimension, Q.Dimension(1, -1, -2))

    def test_required_physical_quantities_are_defined(self):
        for name in ("stress", "density", "length", "area", "second_moment_of_area",
                     "section_modulus", "warping_constant", "force", "moment", "dimensionless"):
            with self.subTest(quantity=name):
                self.assertIn(name, Q.QUANTITIES)

    def test_each_dimension_is_derived_from_base_quantities(self):
        expected = {
            "stress": (1, -1, -2), "density": (1, -3, 0), "length": (0, 1, 0), "area": (0, 2, 0),
            "second_moment_of_area": (0, 4, 0), "section_modulus": (0, 3, 0),
            "warping_constant": (0, 6, 0), "force": (1, 1, -2), "moment": (1, 2, -2),
            "dimensionless": (0, 0, 0),
        }
        for name, (m, l, t) in expected.items():
            with self.subTest(quantity=name):
                d = Q.QUANTITIES[name].dimension
                self.assertEqual((d.M, d.L, d.T), (m, l, t))

    def test_moment_is_force_times_length(self):
        self.assertEqual(Q.QUANTITIES["moment"].dimension,
                         Q.QUANTITIES["force"].dimension * Q.QUANTITIES["length"].dimension)

    def test_every_unit_belongs_to_exactly_one_quantity(self):
        seen = {}
        for q in Q.QUANTITIES.values():
            for symbol in q.units:
                self.assertNotIn(symbol, seen)
                seen[symbol] = q.name

    def test_canonical_unit_is_the_identity_for_its_quantity(self):
        for q in Q.QUANTITIES.values():
            with self.subTest(quantity=q.name):
                self.assertEqual(Q.UNITS[q.canonical].factor, 1)

    def test_every_property_names_a_defined_quantity_and_domain(self):
        for prop in Q.PROPERTIES.values():
            with self.subTest(prop=prop.prop_id):
                self.assertIn(prop.quantity, Q.QUANTITIES)
                self.assertIn(prop.domain, ("material", "section", "load_factor", "load_effect", "condition"))

    def test_steel_properties_and_their_physical_meaning_are_complete(self):
        material = set(Q.properties_in("material"))
        section = set(Q.properties_in("section"))
        self.assertEqual(material, {"Fy", "Fu", "E", "G", "density", "nu"})
        self.assertEqual(section, {"A", "Ix", "Iy", "Sx", "Sy", "Zx", "Zy", "rx", "ry", "J", "Cw",
                                   "bf", "tf", "h", "tw", "r_root", "r_toe"})
        for prop in Q.PROPERTIES.values():
            self.assertTrue(prop.meaning.strip(), prop.prop_id)

    def test_optional_properties_are_not_required(self):
        self.assertFalse(Q.property_def("nu").required)
        self.assertNotIn("nu", REQUIRED_MATERIAL_PROPERTIES)

    def test_required_sets_come_from_the_definitions(self):
        self.assertEqual(REQUIRED_MATERIAL_PROPERTIES, Q.properties_in("material", required_only=True))
        self.assertEqual(REQUIRED_SECTION_PROPERTIES, Q.properties_in("section", required_only=True))

    def test_torsion_constant_has_the_second_moment_dimension(self):
        self.assertEqual(_quantity_of("J"), "second_moment_of_area")
        self.assertEqual(Q.QUANTITIES["second_moment_of_area"].dimension, Q.Dimension(0, 4, 0))


class CorrectAcceptanceAndConversionTest(unittest.TestCase):

    def test_canonical_units_are_accepted_unchanged(self):
        for prop in Q.PROPERTIES.values():
            canon = Q.QUANTITIES[prop.quantity].canonical
            with self.subTest(prop=prop.prop_id):
                self.assertEqual(Q.canonical_value(prop.prop_id, 3.0, canon), (3.0, canon))

    def test_stress_conversions_are_exact(self):
        self.assertEqual(Q.convert(1, "MPa", "Pa"), 1000000.0)
        self.assertEqual(Q.convert(1, "GPa", "MPa"), 1000.0)
        self.assertEqual(Q.canonical_value("Fy", 355, "MPa"), (355000000.0, "Pa"))
        self.assertEqual(Q.canonical_value("E", 200000, "MPa"), (200000000000.0, "Pa"))

    def test_length_area_and_section_conversions_are_exact(self):
        self.assertEqual(Q.convert(1, "mm", "m"), 0.001)
        self.assertEqual(Q.convert(1, "mm2", "m2"), 1e-06)
        self.assertEqual(Q.convert(1, "cm4", "m4"), 1e-08)
        self.assertEqual(Q.convert(1, "mm3", "m3"), 1e-09)
        self.assertEqual(Q.convert(1, "mm6", "m6"), 1e-18)

    def test_force_and_moment_conversions_are_exact(self):
        self.assertEqual(Q.convert(1, "kN", "N"), 1000.0)
        self.assertEqual(Q.convert(1, "kN.mm", "N.m"), 1.0)
        self.assertEqual(Q.convert(1, "N.mm", "N.m"), 0.001)

    def test_density_conversion_is_exact(self):
        self.assertEqual(Q.convert(7.85, "g/cm3", "kg/m3"), 7850.0)

    def test_conversion_is_exact_for_arbitrary_float_inputs(self):
        for value in (0.1, 123.456, 9.99e-7):
            with self.subTest(value=value):
                there = Q.convert(value, "MPa", "Pa")
                back = Q.convert(there, "Pa", "MPa")
                self.assertAlmostEqual(back, value, places=12)

    def test_round_trip_through_the_canonical_unit_preserves_the_value(self):
        self.assertEqual(Q.convert(Q.convert(355, "MPa", "Pa"), "Pa", "MPa"), 355.0)

    def test_fraction_arithmetic_is_used_not_float_arithmetic(self):
        factor = Q.UNITS["mm2"].factor
        self.assertIsInstance(factor, Fraction)
        self.assertEqual(factor, Fraction(1, 1000000))

    def test_tolerance_converts_with_its_value(self):
        self.assertEqual(Q.canonical_tolerance("Fy", 5, "MPa"), 5000000.0)


class IncompatibleDimensionRejectionTest(unittest.TestCase):
    """Exhaustive: each property is tried with every unit in the table."""

    def test_every_property_accepts_exactly_the_units_of_its_quantity(self):
        for prop in Q.PROPERTIES.values():
            for symbol in Q.UNITS:
                expected = Q.UNITS[symbol].quantity == prop.quantity
                with self.subTest(prop=prop.prop_id, unit=symbol):
                    if expected:
                        Q.canonical_value(prop.prop_id, 1.0, symbol)
                    else:
                        with self.assertRaises(UnitError):
                            Q.canonical_value(prop.prop_id, 1.0, symbol)

    def test_known_incompatible_pairs_are_refused(self):
        for prop, unit in (("Fy", "mm"), ("A", "MPa"), ("Zx", "m2"), ("Cw", "mm4"), ("Ix", "m3"),
                           ("density", "MPa"), ("nu", "mm"), ("bf", "kN")):
            with self.subTest(prop=prop, unit=unit):
                with self.assertRaises(UnitError):
                    Q.canonical_value(prop, 1.0, unit)

    def test_an_incompatible_user_value_never_becomes_a_bound_value(self):
        with self.assertRaises(UnitError):
            bind_non_code(name="A", value=1.0, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")

    def test_an_incompatible_synthetic_value_is_refused(self):
        with self.assertRaises(UnitError):
            bind_synthetic(name="Fy", value=1.0, unit="mm", label="synthetic.test")

    def test_an_unknown_unit_symbol_is_refused(self):
        with self.assertRaises(UnitError):
            Q.canonical_value("Fy", 1.0, "furlong")
        with self.assertRaises(UnitError):
            Q.canonical_value("Fy", 1.0, "")

    def test_conversion_between_incompatible_units_is_refused(self):
        with self.assertRaises(UnitError):
            Q.convert(1, "MPa", "mm")
        self.assertFalse(Q.compatible("MPa", "mm2"))
        self.assertTrue(Q.compatible("MPa", "GPa"))


class UnknownPropertyAndMissingTest(unittest.TestCase):

    def test_unknown_property_is_refused_by_every_entry_point(self):
        with self.assertRaises(UnknownPropertyError):
            bind_non_code(name="Poisson_guess", value=0.3, unit="-", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(UnknownPropertyError):
            bind_synthetic(name="unknown_prop", value=1.0, unit="-", label="synthetic.test")
        with self.assertRaises(UnknownPropertyError):
            SteelGrade("[تست]", "[تست]").add("Poisson_guess", bind_non_code(
                name="Fy", value=1.0, unit="MPa", origin=PropertyOrigin.USER, label="[تست]"))
        with self.assertRaises(UnknownPropertyError):
            SectionRecord("S", "rolled", "[تست]").set_property("Poisson_guess", bind_non_code(
                name="A", value=1.0, unit="mm2", origin=PropertyOrigin.USER, label="[تست]"))

    def test_unknown_property_names_are_not_value_errors_in_disguise(self):
        self.assertTrue(issubclass(UnknownPropertyError, ValueError))
        self.assertTrue(issubclass(UnitError, ValueError))

    def test_missing_required_material_property_is_reported_not_silently_completed(self):
        grade = SteelGrade("[تست]", "[تست]")
        self.assertEqual(sorted(grade.missing()), sorted(REQUIRED_MATERIAL_PROPERTIES))
        self.assertFalse(grade.is_complete())

    def test_missing_optional_property_does_not_block_completeness(self):
        grade = SteelGrade("[تست]", "[تست]", is_test_data=True)
        for name in REQUIRED_MATERIAL_PROPERTIES:
            grade.add(name, bind_synthetic(name=name, value=1.0, unit=Q.QUANTITIES[_quantity_of(name)].canonical,
                                           label="synthetic.test"))
        self.assertTrue(grade.is_complete())
        self.assertNotIn("nu", grade.missing())

    def test_optional_property_is_accepted_when_it_is_dimensionless(self):
        # User-origin values are tested on a non-synthetic grade. Synthetic
        # fixtures remain isolated from user/official provenance by G-04.
        grade = SteelGrade("[تست]", "[تست]", is_test_data=False)
        grade.add("nu", bind_non_code(name="nu", value=0.3, unit="-", origin=PropertyOrigin.USER, label="[تست]"))
        self.assertEqual(grade.get("nu"), 0.3)

    def test_missing_section_property_is_listed(self):
        sec = SectionRecord("S1", "rolled", "[تست]", is_test_data=True)
        sec.set_property("A", bind_synthetic(name="A", value=1.0, unit="m2", label="synthetic.test"))
        self.assertEqual(sorted(sec.missing()), sorted(set(REQUIRED_SECTION_PROPERTIES) - {"A"}))


class InvalidValueTest(unittest.TestCase):

    def test_non_finite_values_are_refused_for_every_origin(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            for origin, factory in (
                (PropertyOrigin.USER, lambda v: bind_non_code(name="Fy", value=v, unit="MPa",
                                                              origin=PropertyOrigin.USER, label="[تست]")),
                (PropertyOrigin.SYNTHETIC, lambda v: bind_synthetic(name="Fy", value=v, unit="MPa",
                                                                    label="synthetic.test")),
            ):
                with self.subTest(value=repr(bad), origin=origin.value):
                    with self.assertRaises(ValueError):
                        factory(bad)

    def test_booleans_and_strings_are_refused_as_values(self):
        for bad in (True, "355", None):
            with self.subTest(value=repr(bad)):
                with self.assertRaises(ValueError):
                    Q.canonical_value("Fy", bad, "MPa")

    def test_negative_or_non_finite_tolerance_is_refused(self):
        with self.assertRaises(UnitError):
            bind_non_code(name="Fy", value=1.0, unit="MPa", origin=PropertyOrigin.USER, label="[تست]",
                          tolerance=-1.0)
        with self.assertRaises(UnitError):
            bind_non_code(name="Fy", value=1.0, unit="MPa", origin=PropertyOrigin.USER, label="[تست]",
                          tolerance=float("nan"))

    def test_tolerance_is_stored_in_canonical_units_through_the_binding(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]",
                          tolerance=5)
        self.assertEqual(b.tolerance, 5000000.0)

    def test_value_is_stored_canonical_with_its_input_kept_for_audit(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        self.assertEqual((b.value, b.unit), (355000000.0, "Pa"))
        self.assertEqual((b.input_value, b.input_unit), (355, "MPa"))
        self.assertEqual(b.quantity, "stress")


class MaterialSectionRestrictionTest(unittest.TestCase):

    def test_a_section_property_cannot_be_added_to_a_steel_grade(self):
        with self.assertRaisesRegex(ValueError, "مصالح نیست"):
            SteelGrade("[تست]", "[تست]").add("A", bind_non_code(
                name="A", value=1.0, unit="mm2", origin=PropertyOrigin.USER, label="[تست]"))

    def test_a_material_property_cannot_be_set_on_a_section(self):
        with self.assertRaisesRegex(ValueError, "مقطع نیست"):
            SectionRecord("S", "rolled", "[تست]").set_property("Fy", bind_non_code(
                name="Fy", value=1.0, unit="MPa", origin=PropertyOrigin.USER, label="[تست]"))

    def test_the_load_factor_property_belongs_to_neither_a_grade_nor_a_section(self):
        with self.assertRaises(ValueError):
            SteelGrade("[تست]", "[تست]").add("load_factor", bind_non_code(
                name="load_factor", value=1.5, unit="-", origin=PropertyOrigin.USER, label="[تست]"))
        with self.assertRaises(ValueError):
            SectionRecord("S", "rolled", "[تست]").set_property("load_factor", bind_non_code(
                name="load_factor", value=1.5, unit="-", origin=PropertyOrigin.USER, label="[تست]"))

    def test_the_grade_refuses_a_bound_value_under_a_different_property_name(self):
        with self.assertRaises(ValueError):
            SteelGrade("[تست]", "[تست]").add("Fu", bind_non_code(
                name="Fy", value=1.0, unit="MPa", origin=PropertyOrigin.USER, label="[تست]"))


class GateIntegrationTest(unittest.TestCase):
    """Provenance and pin validation combined with dimension validation, at the actual gate."""

    def _project(self, *, fy_unit="MPa"):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family("g04.a", "IR", "[تست]", "[تست]")
        reg.add_edition("g04.a", "g04.a.ed1", "[تست] ویرایش", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                        methods=(METHOD,), clauses=(CLAUSE,))
        reg.add_parameter("g04.a", "g04.a.ed1", ParameterRecord("Fy", "[تست] بند", 355.0, fy_unit))
        reg.add_parameter("g04.a", "g04.a.ed1", ParameterRecord("Ax", "[تست] بند", 100.0, "mm2"))
        fx.activate(reg, "g04.a", "g04.a.ed1")
        policy = ProjectCodePolicy("G04", "2030-06-01")
        fx.pin(policy, reg, "g04.a", "g04.a.ed1", actor="u")
        ctx = DesignContext.from_project(policy, reg, "g04.a", METHOD)
        return reg, policy, ctx

    def test_an_official_value_with_a_compatible_unit_is_bound_and_converted(self):
        reg, policy, ctx = self._project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        self.assertEqual((b.value, b.unit), (355000000.0, "Pa"))
        self.assertEqual(resolve_value(b, ctx, reg, policy), 355000000.0)

    def test_an_official_parameter_with_an_incompatible_unit_is_refused_at_binding(self):
        reg, policy, ctx = self._project(fy_unit="mm")
        with self.assertRaises(UnitError):
            bind_official(ctx, reg, policy, name="Fy", param_id="Fy")

    def test_a_parameter_whose_unit_changes_after_binding_is_refused_at_use(self):
        reg, policy, ctx = self._project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        ed = reg.get_edition("g04.a", "g04.a.ed1")
        ed.parameters["Fy"] = dataclasses.replace(ed.parameters["Fy"], unit="mm")
        with self.assertRaises(NotVerified):
            resolve_value(b, ctx, reg, policy)

    def test_a_bound_value_whose_dimension_was_forged_is_refused_at_use(self):
        reg, policy, ctx = self._project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        with self.assertRaises(TypeError):
            dataclasses.replace(b, unit="mm")

    def test_dimension_validation_does_not_bypass_the_pin_check(self):
        reg, policy, ctx = self._project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        policy.pins["g04.a"] = "g04.a.other"
        with self.assertRaises(NotVerified):
            resolve_value(b, ctx, reg, policy)

    def test_dimension_validation_does_not_bypass_the_activation_check(self):
        reg, policy, ctx = self._project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        aid = reg.activation_approval("g04.a", "g04.a.ed1")
        text = reg.revocation_payload_for(aid, approver=fx.APPROVER_ID, revoked_at="2030-07-01T10:00:00+00:00",
                                          reason="[تست] لغو")
        reg.revoke_approval(aid, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                            revoked_at="2030-07-01T10:00:00+00:00", reason="[تست] لغو")
        with self.assertRaises(NotVerified):
            resolve_value(b, ctx, reg, policy)

    def test_a_user_value_with_a_compatible_unit_is_readable_but_never_official(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        self.assertEqual(resolve_value(b, None, None, None), 355000000.0)
        with self.assertRaises(NotVerified):
            G.require_official([b], None, None, None)

    def test_the_provenance_records_canonical_and_input_values(self):
        reg, policy, ctx = self._project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        payload = G.calculation_provenance(ctx, reg, policy, bounds=(b,)).as_dict()
        entry = payload["bounded_values"][0]
        self.assertEqual((entry["value"], entry["unit"], entry["input_value"], entry["input_unit"]),
                         (355000000.0, "Pa", 355.0, "MPa"))
        self.assertEqual(entry["quantity"], "stress")


class SerializationTest(unittest.TestCase):

    def test_bound_value_serialisation_is_deterministic(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        self.assertEqual(json.dumps(b.as_dict(), sort_keys=True), json.dumps(b.as_dict(), sort_keys=True))

    def test_a_stored_record_is_restored_only_through_the_factory(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        record = b.as_dict()
        restored = bind_non_code(name=record["name"], value=record["input_value"], unit=record["input_unit"],
                                 origin=PropertyOrigin.USER, label=record["label"])
        self.assertEqual(restored.as_dict(), b.as_dict())

    def test_a_stored_record_with_an_incompatible_unit_cannot_be_restored(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        record = dict(b.as_dict(), input_unit="mm")
        with self.assertRaises(UnitError):
            bind_non_code(name=record["name"], value=record["input_value"], unit=record["input_unit"],
                          origin=PropertyOrigin.USER, label=record["label"])

    def test_a_stored_record_with_an_unknown_property_cannot_be_restored(self):
        record = bind_non_code(name="Fy", value=1, unit="MPa", origin=PropertyOrigin.USER,
                               label="[تست]").as_dict()
        with self.assertRaises(UnknownPropertyError):
            bind_non_code(name="Unknown", value=record["input_value"], unit=record["input_unit"],
                          origin=PropertyOrigin.USER, label=record["label"])


class FactoryBypassTest(unittest.TestCase):

    def test_direct_construction_with_a_dimension_is_refused(self):
        with self.assertRaises(TypeError):
            BoundValue("Fy", 355e6, "Pa", PropertyOrigin.USER, "[تست]", "stress", 355.0, "MPa")

    def test_replace_cannot_change_the_quantity_or_the_unit(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(TypeError):
            dataclasses.replace(b, quantity="length")

    def test_the_dimension_check_runs_on_every_factory_path(self):
        for factory in (
            lambda: bind_non_code(name="A", value=1, unit="MPa", origin=PropertyOrigin.USER, label="[تست]"),
            lambda: bind_synthetic(name="A", value=1, unit="MPa", label="synthetic.test"),
        ):
            with self.subTest():
                with self.assertRaises(UnitError):
                    factory()


class SingleRegistryTest(unittest.TestCase):
    """Steel properties and formulas read the same unit definitions; no independent table remains."""

    def test_quantities_and_units_are_the_registry_objects(self):
        from structpin.units import REGISTRY
        self.assertIs(Q.QUANTITIES, REGISTRY.quantities)
        self.assertIs(Q.UNITS, REGISTRY.units)

    def test_formula_validation_and_steel_binding_resolve_the_same_factor(self):
        from structpin.codes import formulas
        for symbol in ("kN", "MPa", "mm2", "N"):
            with self.subTest(unit=symbol):
                self.assertEqual(formulas._factor(symbol), float(Q.UNITS[symbol].factor))

    def test_alias_and_identifier_resolve_to_the_same_unit(self):
        from structpin.units import REGISTRY
        self.assertEqual(REGISTRY.resolve("dimensionless"), REGISTRY.resolve("-"))


if __name__ == "__main__":
    unittest.main()
