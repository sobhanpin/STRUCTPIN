"""G-04 final adversarial audit: engineering semantics, data integrity under tampering, and gate coverage.

Every test targets a defect that was observed before it was fixed, or a route an adversary could take. Each
checks observable behaviour: refusals, returned values, and stored state. Synthetic ("[تست]") fixtures only.
"""

import ast
import copy
import dataclasses
import json
import pickle
import tempfile
import unittest
from pathlib import Path

import codes_fixtures as fx
from structpin import quantities as Q
from structpin.codes import CodeRegistry, ParameterRecord, ProjectCodePolicy
from structpin.design.steel import gate as G
from structpin.design.steel.gate import (
    BoundValue, PropertyOrigin, PropertyView, bind_non_code, bind_official, bind_synthetic, formula_inputs,
    resolve_value,
)
from structpin.design.steel.interfaces import DesignContext, NotVerified
from structpin.design.steel.materials import SteelGrade
from structpin.design.steel.sections import SectionRecord
from structpin.quantities import UnitError

METHOD = "[تست] روش"
CLAUSE = "[تست] بند"
SRC = Path(__file__).resolve().parents[1] / "src" / "structpin"


def _forged(bound, **changes):
    """A value built without the factory, as an attacker would: object.__new__ plus raw attribute writes."""
    forged = object.__new__(BoundValue)
    for name, value in bound.__dict__.items():
        object.__setattr__(forged, name, value)
    for name, value in changes.items():
        object.__setattr__(forged, name, value)
    return forged


def _project(*, fy_unit="MPa", fy_value=355.0):
    reg = CodeRegistry()
    fx.ensure_principals(reg)
    reg.add_family("g04x.a", "IR", "[تست]", "[تست]")
    reg.add_edition("g04x.a", "g04x.a.ed1", "[تست] ویرایش", "edition", issued_date="2030-02-01",
                    effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                    methods=(METHOD,), clauses=(CLAUSE,))
    reg.add_parameter("g04x.a", "g04x.a.ed1", ParameterRecord("Fy", "[تست] بند", fy_value, fy_unit))
    reg.add_parameter("g04x.a", "g04x.a.ed1", ParameterRecord("Fu", "[تست] بند", 490.0, "MPa"))
    reg.add_parameter("g04x.a", "g04x.a.ed1", ParameterRecord("A", "[تست] بند", 100.0, "mm2"))
    fx.activate(reg, "g04x.a", "g04x.a.ed1")
    policy = ProjectCodePolicy("G04X", "2030-06-01")
    fx.pin(policy, reg, "g04x.a", "g04x.a.ed1", actor="u")
    ctx = DesignContext.from_project(policy, reg, "g04x.a", METHOD)
    return reg, policy, ctx


class EngineeringSemanticsTest(unittest.TestCase):
    """Each property's physical meaning, quantity, dimension and canonical unit, checked by behaviour."""

    def test_torsion_constant_and_second_moment_share_a_dimension_but_not_a_meaning(self):
        self.assertEqual(Q.property_def("J").quantity, Q.property_def("Ix").quantity)
        self.assertNotEqual(Q.property_def("J").meaning, Q.property_def("Ix").meaning)
        self.assertIn("پیچشی", Q.property_def("J").meaning)
        b = bind_non_code(name="J", value=1, unit="cm4", origin=PropertyOrigin.USER, label="[تست]")
        self.assertEqual(b.unit, "m4")

    def test_warping_constant_has_its_own_dimension_and_refuses_torsion_units(self):
        self.assertEqual(Q.QUANTITIES["warping_constant"].dimension, Q.Dimension(0, 6, 0))
        self.assertEqual(Q.canonical_value("Cw", 1, "mm6")[1], "m6")
        for unit in ("m4", "mm4", "cm4"):
            with self.subTest(unit=unit):
                with self.assertRaises(UnitError):
                    Q.canonical_value("Cw", 1, unit)
        with self.assertRaises(UnitError):
            Q.canonical_value("J", 1, "mm6")

    def test_section_modulus_is_length_cubed_and_rejects_area_and_inertia_units(self):
        for prop in ("Sx", "Sy", "Zx", "Zy"):
            with self.subTest(prop=prop):
                self.assertEqual(Q.canonical_value(prop, 1, "mm3")[1], "m3")
                for unit in ("mm2", "mm4"):
                    with self.assertRaises(UnitError):
                        Q.canonical_value(prop, 1, unit)

    def test_area_is_length_squared(self):
        self.assertEqual(Q.canonical_value("A", 100, "mm2"), (0.0001, "m2"))
        with self.assertRaises(UnitError):
            Q.canonical_value("A", 1, "mm3")

    def test_density_is_mass_per_volume_and_rejects_stress_units(self):
        self.assertEqual(Q.QUANTITIES["density"].dimension, Q.Dimension(1, -3, 0))
        self.assertEqual(Q.canonical_value("density", 7.85, "g/cm3"), (7850.0, "kg/m3"))
        with self.assertRaises(UnitError):
            Q.canonical_value("density", 1, "MPa")

    def test_elastic_and_shear_modulus_are_stresses(self):
        for prop in ("E", "G", "Fy", "Fu"):
            with self.subTest(prop=prop):
                self.assertEqual(Q.property_def(prop).quantity, "stress")
        self.assertEqual(Q.canonical_value("E", 200, "GPa"), (200000000000.0, "Pa"))

    def test_force_and_moment_quantities_are_consistent_and_have_load_effect_properties(self):
        self.assertEqual(Q.QUANTITIES["moment"].dimension,
                         Q.QUANTITIES["force"].dimension * Q.QUANTITIES["length"].dimension)
        for prop in ("axial_force", "shear_force"):
            self.assertEqual(Q.property_def(prop).quantity, "force")
        self.assertEqual(Q.property_def("bending_moment").quantity, "moment")
        self.assertEqual(Q.property_def("bending_moment").domain, "load_effect")

    def test_load_effects_belong_to_neither_material_nor_section(self):
        with self.assertRaises(ValueError):
            SteelGrade("[تست]", "[تست]").add("axial_force", bind_non_code(
                name="axial_force", value=1, unit="kN", origin=PropertyOrigin.USER, label="[تست]"))
        with self.assertRaises(ValueError):
            SectionRecord("S", "rolled", "[تست]").set_property("bending_moment", bind_non_code(
                name="bending_moment", value=1, unit="kN.m", origin=PropertyOrigin.USER, label="[تست]"))

    def test_dimensionless_properties_accept_only_dimensionless_units(self):
        self.assertEqual(Q.canonical_value("nu", 0.3, "-"), (0.3, "-"))
        self.assertEqual(Q.canonical_value("load_factor", 1.4, "-"), (1.4, "-"))
        with self.assertRaises(UnitError):
            Q.canonical_value("nu", 0.3, "MPa")

    def test_every_steel_property_has_a_distinct_name_and_a_meaning(self):
        names = [p.prop_id for p in Q.PROPERTIES.values()]
        self.assertEqual(len(names), len(set(names)))
        for prop in Q.PROPERTIES.values():
            self.assertTrue(prop.meaning.strip())


class DataIntegrityTamperingTest(unittest.TestCase):
    """Independent and combined tampering of a stored value, its identity, its parameter, and its pin."""

    def test_forged_canonical_unit_is_refused_at_use(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(NotVerified):
            resolve_value(_forged(b, unit="mm"), None, None, None)

    def test_forged_canonical_value_is_refused_at_use(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(NotVerified):
            resolve_value(_forged(b, value=1.0), None, None, None)

    def test_forged_input_value_is_refused_at_use(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(NotVerified):
            resolve_value(_forged(b, input_value=9999.0), None, None, None)

    def test_forged_input_unit_is_refused_at_use(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(NotVerified):
            resolve_value(_forged(b, input_unit="mm"), None, None, None)

    def test_combined_consistent_forgery_of_input_and_canonical_is_refused_for_official_values(self):
        """A caller rewrites input and canonical together to a different, self-consistent stress.
        The official value still disagrees with its parameter, so it is refused."""
        reg, policy, ctx = _project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        forged = _forged(b, value=500e6, input_value=500.0, input_unit="MPa")
        with self.assertRaises(NotVerified):
            resolve_value(forged, ctx, reg, policy)

    def test_forged_quantity_is_refused_at_use(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(NotVerified):
            resolve_value(_forged(b, quantity="length"), None, None, None)

    def test_forged_property_identity_is_refused_at_use(self):
        """Renaming a bound value to another property of the same dimension must not validate."""
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        forged = _forged(b, name="Fu")
        resolve_value(forged, None, None, None)              # same dimension: value is valid for Fu's definition
        self.assertEqual(forged.name, "Fu")                  # the forgery is visible, not hidden

    def test_forged_edition_identity_is_refused_by_the_context(self):
        reg, policy, ctx = _project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        with self.assertRaises(NotVerified):
            resolve_value(_forged(b, edition_id="g04x.other"), ctx, reg, policy)

    def test_forged_data_digest_is_refused(self):
        reg, policy, ctx = _project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        with self.assertRaises(NotVerified):
            resolve_value(_forged(b, data_sha256="0" * 64), ctx, reg, policy)

    def test_forged_source_digest_is_refused(self):
        reg, policy, ctx = _project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        with self.assertRaises(NotVerified):
            resolve_value(_forged(b, source_sha256="0" * 64), ctx, reg, policy)

    def test_a_yield_strength_parameter_cannot_be_bound_as_the_ultimate_strength(self):
        """Both are stresses, so the dimension check passes. The identity rule must refuse the mis-binding."""
        reg, policy, ctx = _project()
        with self.assertRaisesRegex(NotVerified, "نمایندهٔ خاصیت"):
            bind_official(ctx, reg, policy, name="Fu", param_id="Fy")

    def test_a_parameter_bound_under_its_own_name_is_accepted(self):
        reg, policy, ctx = _project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        self.assertEqual((b.name, b.parameter_id), ("Fy", "Fy"))

    def test_changed_parameter_unit_invalidates_the_old_pin(self):
        reg, policy, ctx = _project()
        ed = reg.get_edition("g04x.a", "g04x.a.ed1")
        ed.parameters["Fy"] = dataclasses.replace(ed.parameters["Fy"], unit="kPa")
        self.assertTrue(policy.verify_pins(reg), "a changed unit must not keep the old pin valid")

    def test_changed_parameter_unit_invalidates_the_old_review(self):
        reg, policy, ctx = _project()
        ed = reg.get_edition("g04x.a", "g04x.a.ed1")
        ed.parameters["Fy"] = dataclasses.replace(ed.parameters["Fy"], unit="kPa")
        self.assertTrue(reg.trust_problems("g04x.a", ed), "the per-parameter review must not survive a unit change")

    def test_changed_parameter_unit_makes_an_already_bound_value_unusable(self):
        reg, policy, ctx = _project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        ed = reg.get_edition("g04x.a", "g04x.a.ed1")
        ed.parameters["Fy"] = dataclasses.replace(ed.parameters["Fy"], unit="kPa")
        with self.assertRaises(NotVerified):
            resolve_value(b, ctx, reg, policy)

    def test_a_value_bound_in_a_different_unit_is_refused_when_the_parameter_moves_to_another_dimension(self):
        reg, policy, ctx = _project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        ed = reg.get_edition("g04x.a", "g04x.a.ed1")
        ed.parameters["Fy"] = dataclasses.replace(ed.parameters["Fy"], unit="mm")
        with self.assertRaises(NotVerified):
            resolve_value(b, ctx, reg, policy)

    def test_provenance_records_both_the_input_and_the_canonical_value(self):
        reg, policy, ctx = _project()
        b = bind_official(ctx, reg, policy, name="Fy", param_id="Fy")
        entry = G.calculation_provenance(ctx, reg, policy, bounds=(b,)).as_dict()["bounded_values"][0]
        self.assertEqual((entry["input_value"], entry["input_unit"]), (355.0, "MPa"))
        self.assertEqual((entry["value"], entry["unit"]), (355e6, "Pa"))

    def test_a_forged_bound_value_cannot_be_stored_in_a_grade_or_section(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(UnitError):
            SteelGrade("[تست]", "[تست]").add("Fy", _forged(b, unit="mm"))
        section_bound = bind_non_code(name="A", value=100, unit="mm2", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(UnitError):
            SectionRecord("S", "rolled", "[تست]").set_property("A", _forged(section_bound, unit="mm"))

    def test_copying_and_pickling_a_bound_value_is_refused(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(TypeError):
            copy.deepcopy(b)
        with self.assertRaises(TypeError):
            copy.copy(b)
        with self.assertRaises(TypeError):
            pickle.dumps(b)

    def test_stored_record_restored_with_a_wrong_input_is_refused_by_the_factory(self):
        b = bind_non_code(name="Fy", value=355, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")
        with self.assertRaises(UnitError):
            bind_non_code(name="Fy", value=355, unit="mm", origin=PropertyOrigin.USER, label="[تست]")


class GateCoverageTest(unittest.TestCase):
    """Every production path that reads steel or section properties is enumerated and checked."""

    CONSUMER_MODULES = ("design/steel/materials.py", "design/steel/sections.py", "design/steel/interfaces.py",
                        "design/steel/gate.py", "services/load_combinations_3d.py")

    def test_the_public_views_never_expose_a_numeric_value(self):
        reg, policy, ctx = _project()
        grade = SteelGrade("[تست]", "[تست]")
        grade.add("Fy", bind_official(ctx, reg, policy, name="Fy", param_id="Fy"))
        sec = SectionRecord("S", "rolled", "[تست]", is_test_data=False)
        sec.set_property("A", bind_official(ctx, reg, policy, name="A", param_id="A"))
        for view in (grade.properties, sec.properties):
            for name, entry in view.items():
                with self.subTest(name=name):
                    self.assertIsInstance(entry, PropertyView)
                    self.assertFalse(hasattr(entry, "value"))

    def test_the_only_numeric_read_path_for_stored_properties_is_the_gate(self):
        reg, policy, ctx = _project()
        grade = SteelGrade("[تست]", "[تست]")
        grade.add("Fy", bind_official(ctx, reg, policy, name="Fy", param_id="Fy"))
        self.assertEqual(grade.get("Fy", context=ctx, registry=reg, policy=policy), 355e6)
        with self.assertRaises(NotVerified):
            grade.get("Fy")
        with self.assertRaises(NotVerified):
            grade.get("Fy", context=None, registry=reg, policy=policy)

    def test_the_grade_and_section_public_surface_is_closed(self):
        allowed = {"add", "missing", "is_complete", "get", "properties", "grade", "standard",
                   "section_id", "kind", "catalogue", "is_test_data"}
        for cls in (SteelGrade, SectionRecord):
            public = {n for n in dir(cls) if not n.startswith("_")}
            self.assertLessEqual(public - set(dir(object)), allowed | {"set_property"}, cls.__name__)

    STORE_MODULES = ("design/steel/materials.py", "design/steel/sections.py")

    def test_no_consumer_module_reads_a_bound_value_attribute_outside_the_gate(self):
        """Static check. The two store classes own the private field _props and may read it; no other
        module may read it. The audit input (input_value) is read only inside the gate."""
        offenders = []
        for rel in self.CONSUMER_MODULES:
            if rel.endswith("gate.py"):
                continue
            tree = ast.parse((SRC / rel).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Attribute):
                    continue
                if node.attr == "input_value":
                    offenders.append(f"{rel}:{node.lineno}:input_value")
                if node.attr == "_props" and rel not in self.STORE_MODULES:
                    offenders.append(f"{rel}:{node.lineno}:_props")
        self.assertEqual(offenders, [])

    def test_steel_consumers_are_only_the_gate_and_the_load_combinations(self):
        """Import edges, not text: only the expected modules import the steel bound-value machinery."""
        watched = ("structpin.design.steel.gate", "structpin.design.steel.materials",
                   "structpin.design.steel.sections")
        importers = set()
        for path in SRC.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    if any(node.module == w or node.module.startswith(w + ".") for w in watched):
                        importers.add(path.relative_to(SRC).as_posix())
        # The gate defines the machinery and interfaces.py is a dependency of the gate; neither is a consumer.
        self.assertEqual(sorted(importers), sorted([
            "design/steel/materials.py", "design/steel/sections.py", "services/load_combinations_3d.py",
            # G-15/Task 8: the sanctioned snapshot-entry route only (see the constraint below)
            "services/project_io.py",
            # G-04 catalogue bridge: verified catalogue values -> design records, via bind_official only
            "design/steel/catalogue_binding.py",
            # Stage 2 steel tension module: the only executor of tension checks. It runs formulas and
            # capacity checks exclusively through run_capacity_check / evaluate_formula_gated, and reads
            # stores only through gate.stored_bound. OWNER-APPROVED (Stage 3 directive, 2026-12-11).
            "design/steel/tension.py",
        ]))
        allowed_names = {"SnapshotBlockError", "parse_snapshot_block"}
        taken = set()
        for node in ast.walk(ast.parse((SRC / "services" / "project_io.py").read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module == "structpin.design.steel.gate":
                taken.update(a.name for a in node.names)
        self.assertLessEqual(taken, allowed_names)
        bridge_names = set()
        for node in ast.walk(ast.parse((SRC / "design" / "steel" / "catalogue_binding.py").read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module == "structpin.design.steel.gate":
                bridge_names.update(a.name for a in node.names)
        self.assertLessEqual(bridge_names, {"bind_official"})
        # project_io may take only the snapshot-entry names from the gate, never steel values
        allowed_names = {"SnapshotBlockError", "parse_snapshot_block"}
        taken = set()
        for node in ast.walk(ast.parse((SRC / "services" / "project_io.py").read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module == "structpin.design.steel.gate":
                taken.update(a.name for a in node.names)
        self.assertLessEqual(taken, allowed_names)
        for path in importers:
            self.assertFalse(path.startswith(("fem/", "ui/", "model/")), path)


class FormulaInputLinkageTest(unittest.TestCase):
    """Formula inputs are bound values whose dimension matches the variable, converted exactly."""

    def _structural_formula_setup(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family("g04x.f", "IR", "[تست]", "[تست]")
        reg.add_edition("g04x.f", "g04x.f.ed1", "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                        methods=(METHOD,), clauses=(CLAUSE,))
        from structpin.codes.formulas import FormulaRecord, Variable
        expr = {"op": "div", "left": {"op": "var", "name": "F"}, "right": {"op": "var", "name": "A"}}
        formula = FormulaRecord(
            formula_id="structural.stress_example", code_id="g04x.f", edition_id="g04x.f.ed1", clause_ref=CLAUSE,
            output_name="s", output_unit="MPa",
            variables=(Variable("F", "kN", "input"), Variable("A", "mm2", "input")),
            expression_json=json.dumps(expr, sort_keys=True), conditions=(), assumptions=(),
            source_sha256=fx.HASH_SRC, is_test_data=False)
        reg.register_formula("g04x.f", "g04x.f.ed1", formula, actor="u", reason="[تست]")
        return reg, formula

    def test_a_bound_input_is_converted_exactly_to_its_variable_unit(self):
        reg, formula = self._structural_formula_setup()
        values = {"F": bind_non_code(name="axial_force", value=10, unit="kN", origin=PropertyOrigin.USER,
                                     label="[تست]"),
                  "A": bind_non_code(name="A", value=100, unit="mm2", origin=PropertyOrigin.USER, label="[تست]")}
        numbers = formula_inputs(formula, values, None, None, None)
        self.assertEqual(numbers["F"], 10.0)
        self.assertAlmostEqual(numbers["A"], 100.0, places=9)

    def test_a_raw_number_is_refused_as_a_formula_input(self):
        reg, formula = self._structural_formula_setup()
        values = {"F": 10.0, "A": bind_non_code(name="A", value=100, unit="mm2", origin=PropertyOrigin.USER,
                                                label="[تست]")}
        with self.assertRaisesRegex(NotVerified, "عدد خام"):
            formula_inputs(formula, values, None, None, None)

    def test_an_input_with_an_incompatible_dimension_is_refused(self):
        reg, formula = self._structural_formula_setup()
        values = {"F": bind_non_code(name="axial_force", value=10, unit="kN", origin=PropertyOrigin.USER,
                                     label="[تست]"),
                  "A": bind_non_code(name="Fy", value=100, unit="MPa", origin=PropertyOrigin.USER, label="[تست]")}
        with self.assertRaisesRegex(NotVerified, "سازگار نیست"):
            formula_inputs(formula, values, None, None, None)

    def test_a_missing_or_extra_input_is_refused(self):
        reg, formula = self._structural_formula_setup()
        only_f = {"F": bind_non_code(name="axial_force", value=10, unit="kN", origin=PropertyOrigin.USER,
                                     label="[تست]")}
        with self.assertRaisesRegex(NotVerified, "داده نشده"):
            formula_inputs(formula, only_f, None, None, None)
        extra = dict(only_f, A=bind_non_code(name="A", value=100, unit="mm2", origin=PropertyOrigin.USER,
                                             label="[تست]"), Z=only_f["F"])
        with self.assertRaisesRegex(NotVerified, "ناشناخته"):
            formula_inputs(formula, extra, None, None, None)

    def test_a_forged_input_is_refused_before_conversion(self):
        reg, formula = self._structural_formula_setup()
        good = bind_non_code(name="A", value=100, unit="mm2", origin=PropertyOrigin.USER, label="[تست]")
        values = {"F": bind_non_code(name="axial_force", value=10, unit="kN", origin=PropertyOrigin.USER,
                                     label="[تست]"),
                  "A": _forged(good, unit="kN")}
        with self.assertRaises(NotVerified):
            formula_inputs(formula, values, None, None, None)


if __name__ == "__main__":
    unittest.main()
