"""Source catalogue and intake status tests.

Status is derived from registry and store evidence. The tests check that no status can be set by hand,
that "TrustedLocally" is never reported without verified local evidence, and that no entry carries a
URL, document, or official claim. Synthetic data ("[تست]") only.
"""

import dataclasses
import re
import unittest

import codes_fixtures as fx
from structpin.codes import CodeRegistry, ParameterRecord, SourceStore
from structpin.codes.catalogue import (
    OWNER_DOCUMENTS, IntakeStatus, LOCAL_ONLY_NOTE, assess, assess_all, catalogue_by_id,
)
from structpin.codes.edition_package import commit_staged, export_edition_package, serialise_package, \
    stage_edition_package
import tempfile
import shutil
from pathlib import Path

CODE, EID = "internal.loads", "internal.loads.ed"


def _entry():
    return catalogue_by_id()["P1-1"]


def _mapped_entry():
    """A catalogue entry that points at our synthetic test edition."""
    return dataclasses.replace(_entry(), expected_code_id=CODE, expected_edition_id=EID)


def _registry(activate=True):
    reg = CodeRegistry()
    fx.ensure_principals(reg)
    reg.add_family(CODE, "IR", "[تست]", "[تست]")
    reg.add_edition(CODE, EID, "[تست] ویرایش", "edition", issued_date="2030-02-01",
                    effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
    reg.add_parameter(CODE, EID, ParameterRecord("p1", "[تست] بند", 1.0, "-"))
    if activate:
        fx.activate(reg, CODE, EID)
    return reg


class CatalogueStructureTest(unittest.TestCase):

    def test_catalogue_covers_all_owner_document_identifiers(self):
        ids = {e.entry_id for e in OWNER_DOCUMENTS}
        self.assertEqual(ids, {f"P{p}-{n}" for p, n in
                               [(1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (2, 1), (2, 2), (2, 3), (2, 4),
                                (2, 5), (3, 1), (3, 2), (3, 3)]})

    def test_entries_carry_no_urls_hashes_or_official_claims(self):
        for e in OWNER_DOCUMENTS:
            text = repr(dataclasses.asdict(e))
            self.assertNotIn("http", text)
            self.assertIsNone(re.search(r"[0-9a-f]{64}", text))

    def test_status_is_not_a_settable_field(self):
        self.assertNotIn("status", {f.name for f in dataclasses.fields(CatalogueEntry_type())})

    def test_every_entry_starts_not_obtained_on_an_empty_registry(self):
        for report in assess_all(CodeRegistry()):
            self.assertEqual(report.status, IntakeStatus.NOT_OBTAINED)
            self.assertTrue(report.missing)


def CatalogueEntry_type():
    from structpin.codes.catalogue import CatalogueEntry
    return CatalogueEntry


class DerivedStatusTest(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cat-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_fully_verified_local_evidence_is_trusted_locally_with_the_limitation_note(self):
        reg = _registry()
        report = assess(_mapped_entry(), reg, fx.STORE)
        self.assertEqual(report.status, IntakeStatus.TRUSTED_LOCALLY)
        self.assertEqual(report.missing, ())
        self.assertEqual(report.note, LOCAL_ONLY_NOTE)
        self.assertIn("اصالت رسمی", report.note)

    def test_missing_source_file_in_the_store_is_reported(self):
        reg = _registry()
        empty = SourceStore(self.tmp / "empty")
        report = assess(_mapped_entry(), reg, empty)
        self.assertEqual(report.status, IntakeStatus.OBTAINED_UNVERIFIED)
        self.assertTrue(any("فایل منبع" in m for m in report.missing))

    def test_unattested_draft_is_obtained_but_unverified(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family(CODE, "IR", "[تست]", "[تست]")
        reg.add_edition(CODE, EID, "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        reg.add_parameter(CODE, EID, ParameterRecord("p1", "[تست]", 1.0, "-"))
        report = assess(_mapped_entry(), reg, fx.STORE)
        self.assertEqual(report.status, IntakeStatus.OBTAINED_UNVERIFIED)
        self.assertTrue(report.missing)

    def test_revoking_the_authority_downgrades_a_trusted_entry(self):
        reg = _registry()
        text = reg.authorities.payload_for("revoke", fx.TEST_AUTHORITY, approver=fx.APPROVER_ID,
                                           approved_at=fx.APPROVED_AT, reason="[تست] لغو")
        reg.authorities.revoke(fx.TEST_AUTHORITY, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                               revoked_at=fx.APPROVED_AT, reason="[تست] لغو")
        report = assess(_mapped_entry(), reg, fx.STORE)
        self.assertEqual(report.status, IntakeStatus.OBTAINED_UNVERIFIED)

    def test_rejected_verification_is_reported_as_rejected(self):
        reg = _registry(activate=False)
        fx.authoritative_verify(reg, CODE, EID, authenticated=True)
        reg.reject(CODE, EID, actor=fx.REVIEWER_ID, reason="[تست] رد بازبین")
        report = assess(_mapped_entry(), reg, fx.STORE)
        self.assertEqual(report.status, IntakeStatus.REJECTED)

    def test_imported_package_counts_as_obtained_but_never_as_trusted_by_itself(self):
        src = CodeRegistry()
        fx.ensure_principals(src)
        src.add_family(CODE, "IR", "[تست]", "[تست]")
        src.add_edition(CODE, EID, "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        src.add_parameter(CODE, EID, ParameterRecord("p1", "[تست]", 1.0, "-"))
        fx.authoritative_verify(src, CODE, EID, authenticated=True)
        text = serialise_package(export_edition_package(src, CODE, EID, store=fx.STORE))
        dst = CodeRegistry(principals=src.principals, authorities=src.authorities)
        staged = stage_edition_package(dst, text, principals=src.principals, authorities=src.authorities,
                                       store=SourceStore(self.tmp / "dst"))
        commit_staged(dst, staged, actor="importer", reason="[تست]", store=SourceStore(self.tmp / "dst"))
        report = assess(_mapped_entry(), dst, SourceStore(self.tmp / "dst"))
        self.assertNotEqual(report.status, IntakeStatus.TRUSTED_LOCALLY)

    def test_other_entries_are_unaffected_by_one_trusted_edition(self):
        reg = _registry()
        reports = {r.entry_id: r for r in assess_all(reg, fx.STORE)}
        self.assertTrue(all(r.status == IntakeStatus.NOT_OBTAINED for k, r in reports.items() if k != "P1-1"))

    def test_catalogue_rejects_duplicate_identifiers(self):
        import structpin.codes.catalogue as cat
        original = cat.OWNER_DOCUMENTS
        try:
            cat.OWNER_DOCUMENTS = original + original[:1]
            with self.assertRaises(ValueError):
                cat.catalogue_by_id()
        finally:
            cat.OWNER_DOCUMENTS = original


if __name__ == "__main__":
    unittest.main()
