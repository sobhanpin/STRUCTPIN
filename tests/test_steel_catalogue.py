"""P1-4 / P1-5 intake mechanism (G-04). All documents and values here are SYNTHETIC and TEST-ONLY ("[تست]").

Nothing in this module is official data. The official path accepts only the owner's own entries (P1-4 / P1-5),
whose editions are NotObtained in this workspace; the mapped-entry path exists for tests and never for production.
"""

import copy
import dataclasses
import math
import unittest

import codes_fixtures as fx
from structpin.codes import CodeRegistry, ParameterRecord
from structpin.codes.catalogue import IntakeStatus, catalogue_by_id, assess
from structpin.codes.steel_catalogue import (
    CatalogueNotVerified, CatalogueSchemaError, intake_mapped_entry, load_official_catalogue,
    required_properties, optional_properties, value_key,
)
from structpin.quantities import properties_in

TEST_CODE, TEST_EID = "steel.test.code", "steel.test.code.ed1"
OFFICIAL_CODE, OFFICIAL_EID = "internal.sections", "internal.sections.ed"
GRADE_CODE, GRADE_EID = "internal.steel_grades", "internal.steel_grades.ed"
CLAUSE = "[تست] بند"
UNITS = {"A": "mm2", "Ix": "mm4", "Iy": "mm4", "Sx": "mm3", "Sy": "mm3", "Zx": "mm3", "Zy": "mm3",
         "rx": "mm", "ry": "mm", "J": "mm4", "Cw": "mm6", "bf": "mm", "tf": "mm", "h": "mm", "tw": "mm",
         "r_root": "mm", "r_toe": "mm", "Fy": "MPa", "Fu": "MPa", "E": "GPa", "G": "GPa",
         "density": "kg/m3", "nu": "-"}


def _document(kind, *, entry_ids=("TEST-S-001",), drop=None, extra=None, standard="[تست] استاندارد"):
    props = required_properties(kind)
    entries = []
    for eid in entry_ids:
        values = {pid: {"value": 1.0 + index, "unit": UNITS[pid]} for index, pid in enumerate(props)}
        if drop:
            values.pop(drop, None)
        entries.append({"id": eid, "values": values})
    doc = {"catalogue_edition": "TEST-ONLY-EDITION", "catalogue_date": "2030-01-15",
           "standard": standard, "entries": entries}
    if extra:
        doc.update(extra)
    return doc


def _registry(kind, doc, *, code=TEST_CODE, eid=TEST_EID, is_test=False, activate=True, omit=None):
    reg = CodeRegistry()
    fx.ensure_principals(reg)
    reg.add_family(code, "IR", "[تست]", "[تست]")
    reg.add_edition(code, eid, "[تست] ویرایش", "edition", issued_date="2030-02-01",
                    effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=is_test,
                    methods=("[تست] روش",), clauses=(CLAUSE,))
    for entry in doc["entries"]:
        for pid, item in entry["values"].items():
            if omit == (entry["id"], pid):
                continue
            reg.add_parameter(code, eid, ParameterRecord(value_key(entry["id"], pid), CLAUSE,
                                                         item["value"], item["unit"]))
    if activate:
        fx.activate(reg, code, eid)
    return reg


def _mapped(entry_id="P1-4"):
    return dataclasses.replace(catalogue_by_id()[entry_id], expected_code_id=TEST_CODE,
                               expected_edition_id=TEST_EID)


class SchemaDerivationTest(unittest.TestCase):

    def test_required_sets_are_the_registry_required_properties_not_a_second_list(self):
        self.assertEqual(required_properties("sections"), properties_in("section", required_only=True))
        self.assertEqual(required_properties("steel_grades"), properties_in("material", required_only=True))
        self.assertEqual(optional_properties("steel_grades"), ("nu",))
        self.assertEqual(len(required_properties("sections")), 17)
        self.assertEqual(required_properties("steel_grades"), ("Fy", "Fu", "E", "G", "density"))


class SchemaValidationTest(unittest.TestCase):

    def test_positive_control_a_complete_synthetic_document_validates_and_is_not_modified(self):
        from structpin.codes.steel_catalogue import validate_catalogue_document
        doc = _document("sections")
        before = copy.deepcopy(doc)
        canonical = validate_catalogue_document("sections", doc)
        self.assertEqual(doc, before)
        self.assertEqual(canonical[0][0], "TEST-S-001")

    def test_a_missing_required_property_is_refused(self):
        from structpin.codes.steel_catalogue import validate_catalogue_document
        with self.assertRaisesRegex(CatalogueSchemaError, "خواص لازم ناقص"):
            validate_catalogue_document("sections", _document("sections", drop="Cw"))

    def test_an_unknown_property_is_refused(self):
        from structpin.codes.steel_catalogue import validate_catalogue_document
        doc = _document("steel_grades")
        doc["entries"][0]["values"]["Zz"] = {"value": 1.0, "unit": "mm"}
        with self.assertRaisesRegex(CatalogueSchemaError, "خواص ناشناخته"):
            validate_catalogue_document("steel_grades", doc)

    def test_a_unit_of_the_wrong_quantity_is_refused(self):
        from structpin.codes.steel_catalogue import validate_catalogue_document
        doc = _document("sections")
        doc["entries"][0]["values"]["A"]["unit"] = "mm3"
        with self.assertRaises(CatalogueSchemaError):
            validate_catalogue_document("sections", doc)

    def test_non_finite_and_boolean_values_are_refused(self):
        from structpin.codes.steel_catalogue import validate_catalogue_document
        for bad in (float("nan"), float("inf"), True):
            with self.subTest(bad=bad):
                doc = _document("steel_grades")
                doc["entries"][0]["values"]["Fy"]["value"] = bad
                with self.assertRaises(CatalogueSchemaError):
                    validate_catalogue_document("steel_grades", doc)

    def test_unrepresentably_large_integer_is_normalized_to_schema_error(self):
        from structpin.codes.steel_catalogue import validate_catalogue_document
        doc = _document("steel_grades")
        doc["entries"][0]["values"]["Fy"]["value"] = 10**1000
        with self.assertRaises(CatalogueSchemaError):
            validate_catalogue_document("steel_grades", doc)

    def test_duplicate_entry_ids_are_refused(self):
        from structpin.codes.steel_catalogue import validate_catalogue_document
        with self.assertRaisesRegex(CatalogueSchemaError, "تکراری"):
            validate_catalogue_document("sections", _document("sections", entry_ids=("TEST-S-001", "TEST-S-001")))

    def test_bad_date_missing_standard_extra_key_and_empty_entries_are_refused(self):
        from structpin.codes.steel_catalogue import validate_catalogue_document
        cases = [
            _document("sections", extra={"catalogue_date": "2030-13-40"}),
            {k: v for k, v in _document("sections").items() if k != "standard"},
            _document("sections", extra={"note": "x"}),
            dict(_document("sections"), entries=[]),
        ]
        for doc in cases:
            with self.subTest(keys=sorted(doc)):
                with self.assertRaises(CatalogueSchemaError):
                    validate_catalogue_document("sections", doc)

    def test_an_unknown_kind_is_refused(self):
        from structpin.codes.steel_catalogue import validate_catalogue_document
        with self.assertRaises(CatalogueSchemaError):
            validate_catalogue_document("concrete", _document("sections"))


class OfficialPathRefusalTest(unittest.TestCase):
    """The official path never loads synthetic data: its editions are NotObtained, or test-data, or unverified."""

    def test_no_official_edition_means_not_obtained_for_p1_4_and_p1_5(self):
        for kind, entry in (("sections", "P1-4"), ("steel_grades", "P1-5")):
            with self.subTest(kind=kind):
                reg = CodeRegistry()
                fx.ensure_principals(reg)
                self.assertEqual(assess(catalogue_by_id()[entry], reg, fx.STORE).status, IntakeStatus.NOT_OBTAINED)
                with self.assertRaisesRegex(CatalogueNotVerified, "NotObtained"):
                    load_official_catalogue(kind, reg, fx.STORE, _document(kind))

    def test_synthetic_registry_under_other_ids_cannot_reach_the_official_entry(self):
        doc = _document("sections")
        reg = _registry("sections", doc)                       # verified, but under TEST_CODE, not the owner ids
        with self.assertRaises(CatalogueNotVerified):
            load_official_catalogue("sections", reg, fx.STORE, doc)

    def test_an_unverified_official_edition_is_refused(self):
        doc = _document("sections")
        reg = _registry("sections", doc, code=OFFICIAL_CODE, eid=OFFICIAL_EID, activate=False)
        with self.assertRaisesRegex(CatalogueNotVerified, "ObtainedUnverified"):
            load_official_catalogue("sections", reg, fx.STORE, doc)

    def test_test_data_cannot_acquire_trusted_status_even_under_the_owner_identifiers(self):
        doc = _document("sections")
        reg = _registry("sections", doc, code=OFFICIAL_CODE, eid=OFFICIAL_EID, is_test=True, activate=False)
        report = assess(catalogue_by_id()["P1-4"], reg, fx.STORE)
        self.assertEqual(report.status, IntakeStatus.OBTAINED_UNVERIFIED)
        self.assertIn("آزمایشی", " ".join(report.missing))
        with self.assertRaises(CatalogueNotVerified):
            load_official_catalogue("sections", reg, fx.STORE, doc)


class MappedIntakeTest(unittest.TestCase):
    """Test-only mapped entries: positive, missing, mismatched, and test-data cases."""

    def test_positive_control_a_verified_synthetic_edition_loads_through_the_mapped_path(self):
        doc = _document("sections")
        reg = _registry("sections", doc)
        load = intake_mapped_entry("sections", reg, fx.STORE, _mapped("P1-4"), doc)
        self.assertEqual(load.entry_id, "P1-4")
        self.assertEqual(load.entries[0][0], "TEST-S-001")

    def test_a_missing_parameter_for_a_document_value_is_refused(self):
        doc = _document("sections")
        reg = _registry("sections", doc, activate=False, omit=("TEST-S-001", "Cw"))
        fx.activate(reg, TEST_CODE, TEST_EID)
        with self.assertRaisesRegex(CatalogueSchemaError, "وجود ندارد"):
            intake_mapped_entry("sections", reg, fx.STORE, _mapped("P1-4"), doc)

    def test_a_document_value_that_differs_from_the_verified_edition_is_refused(self):
        doc = _document("steel_grades")
        reg = _registry("steel_grades", doc)
        doc["entries"][0]["values"]["Fy"]["value"] = 999.0
        with self.assertRaisesRegex(CatalogueSchemaError, "همخوان نیست"):
            intake_mapped_entry("steel_grades", reg, fx.STORE, _mapped("P1-5"), doc)

    def test_test_data_editions_are_refused_even_through_the_mapped_path(self):
        doc = _document("sections")
        reg = _registry("sections", doc, is_test=True, activate=False)  # activation refuses test data
        with self.assertRaises(CatalogueNotVerified):
            intake_mapped_entry("sections", reg, fx.STORE, _mapped("P1-4"), doc)


if __name__ == "__main__":
    unittest.main()
