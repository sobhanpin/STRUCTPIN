"""S3 tests (G-08 per-parameter verification records; G-10 source authenticity).

All data is synthetic and labelled "[تست]". Nothing here verifies a real code edition or
asserts an engineering value. Files are written only to temporary directories.
"""

import dataclasses
import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

import codes_fixtures as fx
from structpin.codes import (
    CodeRegistry, LifecycleStatus, ParameterRecord, ParameterVerification,
    ProjectCodePolicy, REVIEW_SCOPE_EDITION_BULK, REVIEW_SCOPE_PER_PARAMETER,
    SourceAttestation, SourceIntegrityError, SourceRef, SourceStore, VerificationStatus,
    review_sha256,
)
from structpin.codes.registry import RegistryError
from structpin.codes.states import InvalidTransition

ALLOW = ("[تست] مرجع",)
FILE = b"[synthetic] placeholder for an official text\n"
FILE_SHA = hashlib.sha256(FILE).hexdigest()
FILE2 = b"[synthetic] placeholder revision two\n"
FILE2_SHA = hashlib.sha256(FILE2).hexdigest()


def _source(sha=FILE_SHA, **kwargs):
    fields = dict(authority="[تست] مرجع", title="[تست] سند", authority_kind="official",
                  notification_no="T-1", notification_date="2030-02-01",
                  url="https://example.invalid/t", file_sha256=sha)
    fields.update(kwargs)
    return SourceRef(**fields)


class _Base(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = SourceStore(self.tmp / "store")
        self.store.put(FILE)

    def _registry(self, params=("p1", "p2"), source=None, test_data=False):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family("s3.code", "IR", "[تست] خانواده", "[تست] نهاد")
        reg.add_edition("s3.code", "s3.code.ed1", "[تست] ویرایش", "edition",
                        published_date="2030-01-15", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=source or _source(),
                        is_test_data=test_data)
        for pid in params:
            reg.add_parameter("s3.code", "s3.code.ed1", ParameterRecord(
                param_id=pid, clause_ref=f"[تست] بند {pid}", value=len(pid), unit="-"))
        return reg

    def _ed(self, reg):
        return reg.get_edition("s3.code", "s3.code.ed1")

    def _attest(self, reg, source=None, actor="احراز‌کننده"):
        src = source or _source()
        content = {FILE_SHA: FILE, FILE2_SHA: FILE2}.get(src.file_sha256)
        if content is not None:
            fx.acquire(reg, self.store, content, src.url)      # سابقهٔ دریافت امضاشده برای این فایل و نشانی
        return reg.attest_source("s3.code", "s3.code.ed1", store=self.store, source=src, actor=actor)

    def _review(self, reg, pid, actor="بازبین", stamp="2030-05-01T10:00:00+00:00", page="12"):
        return reg.verify_parameter("s3.code", "s3.code.ed1", pid, actor=actor,
                                    verified_at=stamp, source_page=page)

    def _review_all(self, reg, actor="بازبین"):
        for pid in list(self._ed(reg).parameters):
            self._review(reg, pid, actor=actor)


class StoredSourceTest(_Base):
    """G-10: the source is authenticated against the governed authority store, a signed provenance
    record for the exact file hash and URL, and the recomputed file hash."""

    def test_store_hash_is_recomputed_independently(self):
        self.assertEqual(self.store.put(FILE), FILE_SHA)
        self.assertEqual(self.store.get(FILE_SHA), FILE)

    def test_attestation_is_recomputed_from_the_stored_file(self):
        reg = self._registry()
        att = self._attest(reg)
        self.assertIsInstance(att, SourceAttestation)
        self.assertEqual(att.file_sha256, FILE_SHA)
        self.assertEqual(att.store_ref, f"sha256:{FILE_SHA}")
        self.assertEqual(att.authority, "[تست] مرجع")
        self.assertEqual(self._ed(reg).verification, VerificationStatus.PENDING)

    def test_declared_hash_absent_from_store_is_refused(self):
        other = hashlib.sha256(b"never stored").hexdigest()
        reg = self._registry(source=_source(sha=other))
        with self.assertRaises(RegistryError):
            reg.attest_source("s3.code", "s3.code.ed1", store=self.store, source=_source(sha=other), actor="a")

    def test_tampered_stored_file_is_refused(self):
        reg = self._registry()
        fx.acquire(reg, self.store, FILE, _source().url)     # provenance recorded before tampering
        self.store._path(FILE_SHA).write_bytes(b"tampered")
        with self.assertRaises(RegistryError):
            reg.attest_source("s3.code", "s3.code.ed1", store=self.store, source=_source(), actor="a")

    def test_unapproved_authority_is_refused(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            self._attest(reg, source=_source(authority="[تست] دیگر"))

    def test_registry_without_an_authority_store_refuses_every_attestation(self):
        reg = self._registry()
        reg.authorities = None
        with self.assertRaises(RegistryError):
            reg.attest_source("s3.code", "s3.code.ed1", store=self.store, source=_source(), actor="a")

    def test_empty_authority_store_refuses_every_attestation(self):
        reg = self._registry()
        reg.authorities = fx.AuthorityTrustStore(reg.principals)
        with self.assertRaises(RegistryError):
            self._attest(reg)

    def test_authority_name_must_match_exactly(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            self._attest(reg, source=_source(authority="[تست] مرجع "))

    def test_lead_source_cannot_be_attested(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            self._attest(reg, source=_source(authority_kind="lead"))

    def test_publication_reference_is_required(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            self._attest(reg, source=_source(url="  "))

    def test_malformed_declared_hash_is_refused(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            self._attest(reg, source=_source(sha="not-a-digest"))

    def test_non_store_object_is_refused(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            reg.attest_source("s3.code", "s3.code.ed1", store=object(), source=_source(), actor="a")

    def test_test_data_edition_cannot_be_attested(self):
        reg = self._registry(test_data=True)
        with self.assertRaises(RegistryError):
            self._attest(reg)

    def test_attester_name_is_required(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            self._attest(reg, actor="   ")

    def test_source_change_clears_attestation_and_reviews(self):
        reg = self._registry()
        self._attest(reg)
        self._review(reg, "p1")
        self.assertIn("p1", self._ed(reg).parameter_verifications)
        new_source = _source(title="[تست] عنوان دیگر")
        ed0 = self._ed(reg)
        reg.update_edition(ed0.code_id, ed0.edition_id, actor="u", reason="[تست] تغییر منبع", source=new_source)
        self._attest(reg, source=new_source)
        self.assertEqual(self._ed(reg).parameter_verifications, {})

    def test_changed_file_on_verified_edition_resets_to_pending(self):
        self.store.put(FILE2)
        reg = self._registry()
        self._attest(reg)
        self._review_all(reg)
        self.assertEqual(self._ed(reg).verification, VerificationStatus.VERIFIED)
        new_source = _source(sha=FILE2_SHA)
        ed0 = self._ed(reg)
        reg.update_edition(ed0.code_id, ed0.edition_id, actor="u", reason="[تست] تغییر فایل", source=new_source)
        self._attest(reg, source=new_source)
        ed = self._ed(reg)
        self.assertEqual(ed.verification, VerificationStatus.PENDING)
        self.assertEqual(ed.parameter_verifications, {})
        self.assertEqual(ed.source_attestation.file_sha256, FILE2_SHA)

    def test_update_of_source_clears_attestation(self):
        reg = self._registry()
        self._attest(reg)
        reg.update_edition("s3.code", "s3.code.ed1", actor="u", reason="[تست] اصلاح منبع",
                           source=_source(title="[تست] عنوان جدید"))
        self.assertIsNone(self._ed(reg).source_attestation)

    def test_attestation_is_logged(self):
        reg = self._registry()
        self._attest(reg, actor="احراز")
        events = [e for e in reg.events() if e["event"] == "source_attestation"]
        self.assertEqual(events[-1]["actor"], "احراز")
        self.assertEqual(events[-1]["file_sha256"], FILE_SHA)


class StoreMechanismTest(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = SourceStore(self.tmp / "store")

    def test_put_is_idempotent(self):
        self.assertEqual(self.store.put(FILE), self.store.put(FILE))
        self.assertTrue(self.store.has(FILE_SHA))

    def test_put_leaves_no_temporary_files(self):
        self.store.put(FILE)
        leftovers = [p.name for p in self.store.root.rglob("*") if p.name.startswith(".tmp-")]
        self.assertEqual(leftovers, [])

    def test_traversal_and_non_hex_addresses_are_refused(self):
        for bad in ("../../etc/passwd", "ABCDEF", "a" * 63, "g" * 64, None, 12):
            with self.subTest(address=bad):
                with self.assertRaises(SourceIntegrityError):
                    self.store.get(bad)

    def test_non_bytes_content_is_refused(self):
        with self.assertRaises(SourceIntegrityError):
            self.store.put("text, not bytes")

    def test_missing_file_is_reported(self):
        with self.assertRaises(SourceIntegrityError):
            self.store.get(FILE_SHA)

    def test_corrupted_existing_file_is_detected_on_put(self):
        self.store.put(FILE)
        self.store._path(FILE_SHA).write_bytes(b"corrupted")
        with self.assertRaises(SourceIntegrityError):
            self.store.put(FILE)

    def test_get_recomputes_the_hash(self):
        self.store.put(FILE)
        self.store._path(FILE_SHA).write_bytes(b"corrupted")
        with self.assertRaises(SourceIntegrityError):
            self.store.get(FILE_SHA)


class PerParameterReviewTest(_Base):
    """G-08: every parameter has its own verification record; the edition needs all of them."""

    def test_review_requires_an_attested_source(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            self._review(reg, "p1")

    def test_each_parameter_gets_its_own_traceable_record(self):
        reg = self._registry()
        self._attest(reg)
        rec = self._review(reg, "p1", actor="  بازبین  ", stamp="2030-05-01T13:30:00+03:30", page=" 12 ")
        self.assertIsInstance(rec, ParameterVerification)
        self.assertEqual(rec.param_id, "p1")
        self.assertEqual(rec.clause_ref, "[تست] بند p1")
        self.assertEqual(rec.source_page, "12")
        self.assertEqual(rec.source_sha256, FILE_SHA)
        self.assertEqual(rec.param_digest, self._ed(reg).parameters["p1"].digest())
        self.assertEqual(rec.verified_by, "بازبین")
        self.assertEqual(rec.verified_at, "2030-05-01T10:00:00+00:00")
        self.assertEqual(rec.review_scope, REVIEW_SCOPE_PER_PARAMETER)
        self.assertEqual(self._ed(reg).parameters["p1"].verification, VerificationStatus.VERIFIED)
        self.assertEqual(self._ed(reg).parameters["p2"].verification, VerificationStatus.PENDING)

    def test_one_unreviewed_parameter_keeps_the_edition_pending(self):
        reg = self._registry()
        self._attest(reg)
        self._review(reg, "p1")
        self.assertEqual(self._ed(reg).verification, VerificationStatus.PENDING)
        self.assertFalse(self._ed(reg).is_calculation_ready())
        self._review(reg, "p2")
        self.assertEqual(self._ed(reg).verification, VerificationStatus.VERIFIED)
        self.assertTrue(self._ed(reg).is_calculation_ready())

    def test_verified_at_requires_timezone_and_is_normalised_to_utc(self):
        reg = self._registry()
        self._attest(reg)
        for bad in ("2030-05-01T10:00:00", "not-a-time", 1717200000):
            with self.subTest(stamp=bad):
                with self.assertRaises(RegistryError):
                    self._review(reg, "p1", stamp=bad)
        rec = self._review(reg, "p1", stamp="2030-05-01T13:30:00+03:30")
        self.assertEqual(rec.verified_at, "2030-05-01T10:00:00+00:00")

    def test_verifier_and_page_are_required(self):
        reg = self._registry()
        self._attest(reg)
        with self.assertRaises(RegistryError):
            self._review(reg, "p1", actor="   ")
        with self.assertRaises(RegistryError):
            self._review(reg, "p1", page="  ")

    def test_parameter_without_clause_reference_cannot_be_reviewed(self):
        reg = self._registry(params=())
        reg.add_parameter("s3.code", "s3.code.ed1", ParameterRecord("p9", "", 1, "-"))
        self._attest(reg)
        with self.assertRaises(RegistryError):
            self._review(reg, "p9")

    def test_test_data_parameter_cannot_be_reviewed(self):
        reg = self._registry(params=())
        reg.add_parameter("s3.code", "s3.code.ed1",
                          ParameterRecord("p9", "[تست] بند", 1, "-", is_test_data=True))
        self._attest(reg)
        with self.assertRaises(RegistryError):
            self._review(reg, "p9")

    def test_unknown_parameter_is_refused(self):
        reg = self._registry()
        self._attest(reg)
        with self.assertRaises(RegistryError):
            self._review(reg, "nope")

    def test_re_review_replaces_the_record_and_is_logged(self):
        reg = self._registry()
        self._attest(reg)
        self._review(reg, "p1", actor="اول")
        self._review(reg, "p1", actor="دوم")
        self.assertEqual(self._ed(reg).parameter_verifications["p1"].verified_by, "دوم")
        events = [e for e in reg.events() if e["event"] == "parameter_review" and e["param_id"] == "p1"]
        self.assertEqual([e["actor"] for e in events], ["اول", "دوم"])

    def test_adding_a_parameter_invalidates_every_review(self):
        reg = self._registry()
        self._attest(reg)
        self._review_all(reg)
        self.assertEqual(self._ed(reg).verification, VerificationStatus.VERIFIED)
        reg.add_parameter("s3.code", "s3.code.ed1", ParameterRecord("p3", "[تست] بند p3", 3, "-"))
        ed = self._ed(reg)
        self.assertEqual(ed.verification, VerificationStatus.PENDING)
        self.assertEqual(ed.parameter_verifications, {})
        self.assertTrue(all(p.verification == VerificationStatus.PENDING for p in ed.parameters.values()))

    def test_data_change_clears_partial_reviews_on_a_pending_edition(self):
        reg = self._registry()
        self._attest(reg)
        self._review(reg, "p1")
        self.assertEqual(self._ed(reg).verification, VerificationStatus.PENDING)
        reg.add_parameter("s3.code", "s3.code.ed1", ParameterRecord("p3", "[تست] بند p3", 3, "-"))
        self.assertEqual(self._ed(reg).parameter_verifications, {})

    def test_metadata_change_clears_partial_reviews(self):
        reg = self._registry()
        self._attest(reg)
        self._review(reg, "p1")
        reg.update_edition("s3.code", "s3.code.ed1", actor="u", reason="[تست]", label="[تست] دیگر")
        self.assertEqual(self._ed(reg).parameter_verifications, {})

    def test_status_changes_are_logged_with_old_and_new(self):
        reg = self._registry()
        self._attest(reg)
        self._review(reg, "p1")
        status = [e for e in reg.events() if e["event"] == "parameter_status" and e["param_id"] == "p1"]
        self.assertEqual((status[-1]["old"], status[-1]["new"]), ("Pending", "Verified"))

    def test_review_records_are_immutable(self):
        reg = self._registry()
        self._attest(reg)
        rec = self._review(reg, "p1")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            rec.verified_by = "forged"

    def test_rollback_restores_the_pre_review_state(self):
        reg = self._registry()
        self._attest(reg)
        reg.checkpoint("before")
        before = reg.state_digest()
        self._review_all(reg)
        self.assertEqual(self._ed(reg).verification, VerificationStatus.VERIFIED)
        reg.rollback("before", actor="u", reason="[تست]")
        ed = self._ed(reg)
        self.assertEqual(ed.verification, VerificationStatus.PENDING)
        self.assertEqual(ed.parameter_verifications, {})
        self.assertEqual(reg.state_digest(), before)


class BulkLegacyPathTest(_Base):
    """D-S3-1: the single-call verify() keeps its signature but is never authoritative.

    Acceptance criteria (all tested here):
    1. the public signature is unchanged;
    2. the call never makes the edition or any parameter Verified, and never changes the source;
    3. its records live in ``legacy_bulk_reviews`` with ``review_scope='edition_bulk'``, apart
       from the individually reviewed ``parameter_verifications``;
    4. it cannot activate the edition, cannot pin it, and cannot satisfy per-parameter finalisation;
    5. its refusal behaviour for invalid input is unchanged.
    """

    def test_signature_is_unchanged(self):
        import inspect
        params = list(inspect.signature(CodeRegistry.verify).parameters.values())
        self.assertEqual([p.name for p in params], ["self", "code_id", "edition_id", "source", "actor"])
        self.assertEqual(params[3].kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertEqual(params[4].kind, inspect.Parameter.KEYWORD_ONLY)

    def test_legacy_call_does_not_make_the_edition_or_parameters_verified(self):
        reg = self._registry()
        original_source = self._ed(reg).source
        reg.verify("s3.code", "s3.code.ed1", source=_source(), actor="بازبین")
        ed = self._ed(reg)
        self.assertEqual(ed.verification, VerificationStatus.PENDING)
        self.assertTrue(all(p.verification == VerificationStatus.PENDING for p in ed.parameters.values()))
        self.assertEqual(ed.source, original_source)
        self.assertIsNone(ed.source_attestation)
        self.assertFalse(ed.is_calculation_ready())

    def test_legacy_records_are_edition_bulk_and_kept_apart(self):
        reg = self._registry()
        reg.verify("s3.code", "s3.code.ed1", source=_source(), actor="بازبین")
        ed = self._ed(reg)
        self.assertEqual(ed.parameter_verifications, {})
        self.assertEqual(set(ed.legacy_bulk_reviews), {"p1", "p2"})
        for pid, rec in ed.legacy_bulk_reviews.items():
            with self.subTest(param=pid):
                self.assertEqual(rec.review_scope, REVIEW_SCOPE_EDITION_BULK)
                self.assertEqual(rec.verified_by, "بازبین")
                self.assertEqual(rec.source_sha256, FILE_SHA)

    def test_legacy_declaration_does_not_rebind_a_different_source(self):
        reg = self._registry()
        bound = self._ed(reg).source
        reg.verify("s3.code", "s3.code.ed1", source=_source(title="[تست] عنوان دیگر"), actor="بازبین")
        ed = self._ed(reg)
        self.assertEqual(ed.source, bound)
        self.assertNotEqual(ed.source.title, "[تست] عنوان دیگر")
        self.assertIsNone(ed.source_attestation)

    def test_legacy_declaration_cannot_authorise_activation(self):
        reg = self._registry()
        reg.verify("s3.code", "s3.code.ed1", source=_source(), actor="بازبین")
        reg.transition_lifecycle("s3.code", "s3.code.ed1", LifecycleStatus.PUBLISHED, actor="u")
        reg.transition_lifecycle("s3.code", "s3.code.ed1", LifecycleStatus.ISSUED, actor="u")
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("s3.code", "s3.code.ed1", LifecycleStatus.EFFECTIVE, actor="u")

    def test_legacy_declaration_cannot_authorise_pinning(self):
        reg = self._registry()
        reg.verify("s3.code", "s3.code.ed1", source=_source(), actor="بازبین")
        policy = ProjectCodePolicy("S3L", "2030-06-01")
        with self.assertRaises(RegistryError):
            fx.pin(policy, reg, "s3.code", "s3.code.ed1", actor="u")

    def test_legacy_declaration_does_not_count_toward_per_parameter_finalisation(self):
        reg = self._registry()
        reg.verify("s3.code", "s3.code.ed1", source=_source(), actor="بازبین")
        self._attest(reg)
        self._review(reg, "p1")
        self.assertEqual(self._ed(reg).verification, VerificationStatus.PENDING)
        self._review(reg, "p2")
        self.assertEqual(self._ed(reg).verification, VerificationStatus.VERIFIED)
        self.assertEqual({r.review_scope for r in self._ed(reg).parameter_verifications.values()},
                         {REVIEW_SCOPE_PER_PARAMETER})

    def test_legacy_declaration_is_refused_once_individually_verified(self):
        """Unchanged behaviour: a Verified edition cannot be re-declared (VERIFIED -> VERIFIED)."""
        reg = self._registry()
        self._attest(reg)
        self._review_all(reg)
        with self.assertRaises(InvalidTransition):
            reg.verify("s3.code", "s3.code.ed1", source=_source(), actor="بازبین")

    def test_legacy_refusals_are_unchanged(self):
        with self.assertRaises(RegistryError):
            self._registry(test_data=True).verify("s3.code", "s3.code.ed1", source=_source(), actor="a")
        with self.assertRaises(RegistryError):
            self._registry().verify("s3.code", "s3.code.ed1", source=_source(authority_kind="lead"), actor="a")
        with self.assertRaises(RegistryError):
            self._registry(params=()).verify("s3.code", "s3.code.ed1", source=_source(), actor="a")

    def test_legacy_declaration_is_logged_as_non_authoritative(self):
        reg = self._registry()
        reg.verify("s3.code", "s3.code.ed1", source=_source(), actor="بازبین")
        events = [e for e in reg.events() if e["event"] == "legacy_bulk_declaration"]
        self.assertEqual(len(events), 1)
        self.assertIs(events[0]["authoritative"], False)
        self.assertEqual(events[0]["actor"], "بازبین")

    def test_legacy_declarations_change_the_review_digest_but_not_the_identity(self):
        from structpin.codes import edition_sha256
        reg = self._registry()
        before_identity = edition_sha256(self._ed(reg))
        before_review = review_sha256(self._ed(reg))
        reg.verify("s3.code", "s3.code.ed1", source=_source(), actor="بازبین")
        self.assertNotEqual(review_sha256(self._ed(reg)), before_review)
        self.assertEqual(edition_sha256(self._ed(reg)), before_identity)

    def test_data_change_invalidates_legacy_records(self):
        reg = self._registry()
        reg.verify("s3.code", "s3.code.ed1", source=_source(), actor="بازبین")
        reg.add_parameter("s3.code", "s3.code.ed1", ParameterRecord("p3", "[تست] بند p3", 3, "-"))
        self.assertEqual(self._ed(reg).legacy_bulk_reviews, {})

    def test_legacy_and_per_parameter_reviews_have_different_digests(self):
        bulk = self._registry()
        bulk.verify("s3.code", "s3.code.ed1", source=_source(), actor="بازبین")
        single = self._registry()
        self._attest(single)
        self._review_all(single)
        self.assertNotEqual(review_sha256(self._ed(bulk)), review_sha256(self._ed(single)))
        self.assertNotEqual(bulk.state_digest(), single.state_digest())


class IdentityAndSnapshotInvariantsTest(_Base):

    def test_reviews_do_not_change_the_edition_identity(self):
        from structpin.codes import edition_sha256
        reg = self._registry()
        before = edition_sha256(self._ed(reg))
        self._attest(reg)
        self._review_all(reg)
        self.assertEqual(edition_sha256(self._ed(reg)), before)

    def test_reviews_do_not_change_the_parameter_data_hash(self):
        reg = self._registry()
        before = self._ed(reg).data_sha256
        self._attest(reg)
        self._review_all(reg)
        self.assertEqual(self._ed(reg).data_sha256, before)

    def test_review_digest_binds_each_records_parameter_digest(self):
        from structpin.codes.records import review_dict
        reg = self._registry()
        self._attest(reg)
        self._review_all(reg)
        ed = self._ed(reg)
        view = review_dict(ed)["parameters"]
        for pid, param in ed.parameters.items():
            self.assertEqual(view[pid]["param_digest"], param.digest())
            self.assertEqual(view[pid]["source_sha256"], FILE_SHA)
            self.assertEqual(view[pid]["review_scope"], REVIEW_SCOPE_PER_PARAMETER)

    def _authenticated_pinned(self, reviewer):
        """Registry with an edition reviewed and attested by a signed principal, activated and pinned."""
        reg = self._registry()
        fx.authoritative_verify(reg, "s3.code", "s3.code.ed1", content=FILE, actor=reviewer,
                                authenticated=True, reviewer=reviewer)
        fx.finish_activation(reg, "s3.code", "s3.code.ed1", actor="u")
        policy = ProjectCodePolicy("S3P", "2030-06-01")
        fx.pin(policy, reg, "s3.code", "s3.code.ed1", actor="u")
        return reg, policy

    def test_pin_window_records_the_review_digest(self):
        import json
        reg, policy = self._authenticated_pinned(fx.REVIEWER_ID)
        window = json.loads(policy.authoritative_snapshot(reg).pin_windows[0])
        self.assertEqual(window["review_sha256"], review_sha256(self._ed(reg)))

    def test_different_reviewers_give_different_snapshot_identities(self):
        digests = []
        for reviewer in (fx.REVIEWER_ID, fx.REVIEWER_B_ID):
            reg, policy = self._authenticated_pinned(reviewer)
            digests.append(policy.authoritative_snapshot(reg).digest())
        self.assertNotEqual(digests[0], digests[1])


if __name__ == "__main__":
    unittest.main()
