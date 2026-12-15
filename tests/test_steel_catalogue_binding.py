"""Catalogue -> design binding (G-04). SYNTHETIC and TEST-ONLY: every document and value is "[تست]"-labelled.

Official P1-4/P1-5 data are NotObtained; nothing here is official. The owner edition identifiers are used only to
exercise the bridge's gate; the synthetic editions are never test-data-flagged (the gate refuses those) and never
represent real catalogue content.
"""

import dataclasses
import unittest

import codes_fixtures as fx
from structpin.codes import CodeRegistry, ParameterRecord, ProjectCodePolicy
from structpin.codes.steel_catalogue import CatalogueNotVerified, CatalogueSchemaError, required_properties, value_key
from structpin.design.steel.catalogue_binding import grade_from_catalogue, section_from_catalogue
from structpin.design.steel.gate import bind_official
from structpin.design.steel.interfaces import DesignContext, NotVerified
from structpin.quantities import canonical_value

SEC = ("internal.sections", "internal.sections.ed")
GRD = ("internal.steel_grades", "internal.steel_grades.ed")
METHOD = "[تست] روش"
CLAUSE = "[تست] بند"
UNITS = {"A": "mm2", "Ix": "mm4", "Iy": "mm4", "Sx": "mm3", "Sy": "mm3", "Zx": "mm3", "Zy": "mm3",
         "rx": "mm", "ry": "mm", "J": "mm4", "Cw": "mm6", "bf": "mm", "tf": "mm", "h": "mm", "tw": "mm",
         "r_root": "mm", "r_toe": "mm", "Fy": "MPa", "Fu": "MPa", "E": "GPa", "G": "GPa", "density": "kg/m3"}


def _doc(kind, entry_ids, *, standard="[تست] استاندارد", values_override=None):
    entries = []
    for eid in entry_ids:
        values = {pid: {"value": 1.0 + i, "unit": UNITS[pid]} for i, pid in enumerate(required_properties(kind))}
        if values_override and eid in values_override:
            values.update(values_override[eid])
        entries.append({"id": eid, "values": values})
    return {"catalogue_edition": "TEST-ONLY-EDITION", "catalogue_date": "2030-01-15",
            "standard": standard, "entries": entries}


def _owner_registry(kind, entry_ids, *, code_eid, activate=True, is_test=False, omit=None, extra_units=None):
    code, eid = code_eid
    reg = CodeRegistry()
    fx.ensure_principals(reg)
    reg.add_family(code, "IR", "[تست]", "[تست]")
    reg.add_edition(code, eid, "[تست] ویرایش", "edition", issued_date="2030-02-01", effective_from="2030-03-01",
                    source=fx.OFFICIAL, is_test_data=is_test, methods=(METHOD,), clauses=(CLAUSE,))
    doc = _doc(kind, entry_ids)
    for entry in doc["entries"]:
        for index, (pid, item) in enumerate(entry["values"].items()):
            if omit == (entry["id"], pid):
                continue
            unit = (extra_units or {}).get((entry["id"], pid), item["unit"])
            reg.add_parameter(code, eid, ParameterRecord(value_key(entry["id"], pid), CLAUSE, item["value"], unit))
    if activate:
        fx.activate(reg, code, eid)
    return reg


def _pinned_context(reg, code_eid):
    policy = ProjectCodePolicy("[تست] پروژه", "2030-06-01")
    fx.pin(policy, reg, code_eid[0], code_eid[1])
    return policy, DesignContext.from_project(policy, reg, code_eid[0], METHOD)


class SectionBindingTest(unittest.TestCase):

    def test_positive_control_a_trusted_section_binds_every_required_property_canonically(self):
        doc = _doc("sections", ["TEST-S-001"])
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC)
        policy, ctx = _pinned_context(reg, SEC)
        record = section_from_catalogue(section_entry_id="TEST-S-001", document=doc, registry=reg,
                                        store=fx.STORE, policy=policy, context=ctx)
        for index, pid in enumerate(required_properties("sections")):
            with self.subTest(pid=pid):
                expected = canonical_value(pid, 1.0 + index, UNITS[pid])
                self.assertEqual(record.get(pid, context=ctx, registry=reg, policy=policy), expected[0])
        self.assertEqual(record.kind, "rolled")
        self.assertIn("P1-4", record.catalogue)

    def test_a_document_unit_that_differs_but_is_canonically_equal_is_accepted(self):
        doc = _doc("sections", ["TEST-S-001"])
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC,
                              extra_units={("TEST-S-001", "Fy"): "MPa"})
        policy, ctx = _pinned_context(reg, SEC)
        doc["entries"][0]["values"]["A"] = {"value": 1.0, "unit": "mm2"}
        record = section_from_catalogue(section_entry_id="TEST-S-001", document=doc, registry=reg,
                                        store=fx.STORE, policy=policy, context=ctx)
        self.assertIsNotNone(record)


class GradeBindingTest(unittest.TestCase):

    def test_positive_control_a_trusted_grade_takes_its_standard_from_the_document(self):
        doc = _doc("steel_grades", ["TEST-G-001"], standard="[تست] استاندارد ملی")
        reg = _owner_registry("steel_grades", ["TEST-G-001"], code_eid=GRD)
        policy, ctx = _pinned_context(reg, GRD)
        grade = grade_from_catalogue(grade_entry_id="TEST-G-001", document=doc, registry=reg, store=fx.STORE,
                                     policy=policy, context=ctx)
        self.assertEqual(grade.standard, "[تست] استاندارد ملی")
        self.assertEqual(grade.get("Fy", context=ctx, registry=reg, policy=policy),
                         canonical_value("Fy", 1.0 + list(required_properties("steel_grades")).index("Fy"), "MPa")[0])


class WrongEntryAndPropertyTest(unittest.TestCase):

    def test_an_entry_absent_from_the_document_is_refused(self):
        doc = _doc("sections", ["TEST-S-001"])
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC)
        policy, ctx = _pinned_context(reg, SEC)
        with self.assertRaisesRegex(NotVerified, "در سند کاتالوگ نیست"):
            section_from_catalogue(section_entry_id="TEST-S-999", document=doc, registry=reg, store=fx.STORE,
                                   policy=policy, context=ctx)

    def test_a_document_entry_with_no_parameters_in_the_edition_is_refused(self):
        doc = _doc("sections", ["TEST-S-001", "TEST-S-002"])
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC)
        policy, ctx = _pinned_context(reg, SEC)
        with self.assertRaisesRegex(CatalogueSchemaError, "وجود ندارد"):
            section_from_catalogue(section_entry_id="TEST-S-002", document=doc, registry=reg, store=fx.STORE,
                                   policy=policy, context=ctx)

    def test_a_key_of_another_property_of_the_same_quantity_is_refused_by_identity(self):
        # Sx and Sy share one quantity (section modulus): only the identity check can refuse this binding
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC)
        policy, ctx = _pinned_context(reg, SEC)
        with self.assertRaises(NotVerified):
            bind_official(ctx, reg, policy, name="Sy", param_id=value_key("TEST-S-001", "Sx"),
                          catalogue_entry="TEST-S-001")

    def test_a_key_of_another_property_of_the_same_quantity_is_refused_for_steel_grades(self):
        # Fy and Fu are both stresses: the Fy value must not be bound as the ultimate strength Fu
        reg = _owner_registry("steel_grades", ["TEST-G-001"], code_eid=GRD)
        policy, ctx = _pinned_context(reg, GRD)
        with self.assertRaises(NotVerified):
            bind_official(ctx, reg, policy, name="Fu", param_id=value_key("TEST-G-001", "Fy"),
                          catalogue_entry="TEST-G-001")

    def test_a_bare_property_name_on_the_catalogue_branch_is_refused(self):
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC)
        policy, ctx = _pinned_context(reg, SEC)
        with self.assertRaises(NotVerified):
            bind_official(ctx, reg, policy, name="Sy", param_id="Sy", catalogue_entry="TEST-S-001")

    def test_the_legacy_identity_rule_is_unchanged_for_non_catalogue_callers(self):
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC)
        policy, ctx = _pinned_context(reg, SEC)
        with self.assertRaises(NotVerified):
            bind_official(ctx, reg, policy, name="Sy", param_id=value_key("TEST-S-001", "Sy"))


class TrustAndDataRefusalTest(unittest.TestCase):

    def test_an_untrusted_edition_is_refused_before_any_context_is_used(self):
        doc = _doc("sections", ["TEST-S-001"])
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC, activate=False)
        with self.assertRaisesRegex(CatalogueNotVerified, "ObtainedUnverified"):
            section_from_catalogue(section_entry_id="TEST-S-001", document=doc, registry=reg, store=fx.STORE,
                                   policy=None, context=None)

    def test_test_data_editions_are_refused_under_the_owner_identifiers(self):
        doc = _doc("steel_grades", ["TEST-G-001"])
        reg = _owner_registry("steel_grades", ["TEST-G-001"], code_eid=GRD, is_test=True, activate=False)
        with self.assertRaises(CatalogueNotVerified):
            grade_from_catalogue(grade_entry_id="TEST-G-001", document=doc, registry=reg, store=fx.STORE,
                                 policy=None, context=None)

    def test_a_pinned_context_for_another_edition_is_refused(self):
        doc = _doc("sections", ["TEST-S-001"])
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC)
        other = ("other.code", "other.code.ed1")
        reg.add_family(other[0], "IR", "[تست]", "[تست]")
        reg.add_edition(other[0], other[1], "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                        methods=(METHOD,), clauses=(CLAUSE,))
        reg.add_parameter(other[0], other[1], ParameterRecord("p", CLAUSE, 1.0, "MPa"))
        fx.activate(reg, other[0], other[1])
        policy, ctx = _pinned_context(reg, other)
        with self.assertRaisesRegex(NotVerified, "زمینهٔ pin"):
            section_from_catalogue(section_entry_id="TEST-S-001", document=doc, registry=reg, store=fx.STORE,
                                   policy=policy, context=ctx)


class DocumentConsistencyTest(unittest.TestCase):

    def test_a_forged_load_object_in_place_of_the_document_is_refused(self):
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC)
        policy, ctx = _pinned_context(reg, SEC)
        forged = dataclasses.make_dataclass("Forged", ["entries"])(entries=(("TEST-S-001", ()),))
        with self.assertRaises(CatalogueSchemaError):
            section_from_catalogue(section_entry_id="TEST-S-001", document=forged, registry=reg, store=fx.STORE,
                                   policy=policy, context=ctx)

    def test_a_document_value_that_differs_from_the_verified_edition_is_refused(self):
        doc = _doc("sections", ["TEST-S-001"], values_override={"TEST-S-001": {"A": {"value": 999.0, "unit": "mm2"}}})
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC)
        policy, ctx = _pinned_context(reg, SEC)
        with self.assertRaisesRegex(CatalogueSchemaError, "همخوان نیست"):
            section_from_catalogue(section_entry_id="TEST-S-001", document=doc, registry=reg, store=fx.STORE,
                                   policy=policy, context=ctx)

    def test_a_missing_edition_parameter_for_a_required_property_is_refused(self):
        doc = _doc("sections", ["TEST-S-001"])
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC, omit=("TEST-S-001", "Cw"))
        policy, ctx = _pinned_context(reg, SEC)
        with self.assertRaisesRegex(CatalogueSchemaError, "وجود ندارد"):
            section_from_catalogue(section_entry_id="TEST-S-001", document=doc, registry=reg, store=fx.STORE,
                                   policy=policy, context=ctx)

    def test_an_edition_parameter_with_a_unit_of_the_wrong_quantity_is_refused_as_not_verified(self):
        doc = _doc("sections", ["TEST-S-001"])
        reg = _owner_registry("sections", ["TEST-S-001"], code_eid=SEC,
                              extra_units={("TEST-S-001", "A"): "mm3"})
        policy, ctx = _pinned_context(reg, SEC)
        with self.assertRaisesRegex(NotVerified, "ناسازگاری واحد"):
            section_from_catalogue(section_entry_id="TEST-S-001", document=doc, registry=reg, store=fx.STORE,
                                   policy=policy, context=ctx)

    def test_a_different_value_in_a_different_unit_is_refused(self):
        doc = _doc("steel_grades", ["TEST-G-001"], values_override={"TEST-G-001": {"Fy": {"value": 355.0, "unit": "GPa"}}})
        reg = _owner_registry("steel_grades", ["TEST-G-001"], code_eid=GRD)
        policy, ctx = _pinned_context(reg, GRD)
        with self.assertRaisesRegex(CatalogueSchemaError, "همخوان نیست"):
            grade_from_catalogue(grade_entry_id="TEST-G-001", document=doc, registry=reg, store=fx.STORE,
                                 policy=policy, context=ctx)


if __name__ == "__main__":
    unittest.main()
