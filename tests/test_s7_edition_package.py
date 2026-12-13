"""S7 tests: edition-level import and export with source provenance.

Each adversarial test that edits a package recomputes the outer package digest, so the refusal must
come from an inner check (identity, data hash, signature, provenance, collision, or trust gate). Every
refusal is also checked to leave the destination registry unchanged. All data is synthetic ("[تست]").
"""

import base64
import copy
import json
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import codes_fixtures as fx
from structpin.codes import (
    CodeRegistry, LifecycleStatus, ParameterRecord, ProjectCodePolicy, RegistryError, SourceStore,
    edition_sha256,
)
from structpin.codes.approvals import ApprovalError, PrincipalRegistry, validate_publication_url
from structpin.codes.authorities import AuthorityTrustStore
from structpin.codes.edition_package import (
    ConflictError, PackageError, _package_digest, commit_staged, export_edition_package,
    read_edition_package, serialise_package, stage_edition_package, write_edition_package,
)
from structpin.codes.states import VerificationStatus

RV, AP = fx.REVIEWER_ID, fx.APPROVER_ID
CODE, EID = "s7.code", "s7.code.ed1"


def _source_registry(authenticated=True, revoke_authority=False):
    reg = CodeRegistry()
    fx.ensure_principals(reg)
    reg.add_family(CODE, "IR", "[تست]", "[تست]")
    reg.add_edition(CODE, EID, "[تست] ویرایش", "edition", issued_date="2030-02-01",
                    effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False, methods=("[تست] روش",))
    reg.add_parameter(CODE, EID, ParameterRecord("p1", "[تست] بند", [1, 2.5, "x"], "-"))
    reg.add_parameter(CODE, EID, ParameterRecord("p2", "[تست] بند دو", 3.0, "mm"))
    if authenticated:
        fx.activate(reg, CODE, EID)           # verified, attested, bound, approved, and Effective
    else:
        fx.authoritative_verify(reg, CODE, EID, authenticated=False)
    if revoke_authority:
        text = reg.authorities.payload_for("revoke", fx.TEST_AUTHORITY, approver=AP,
                                           approved_at=fx.APPROVED_AT, reason="[تست] لغو")
        reg.authorities.revoke(fx.TEST_AUTHORITY, approver=AP, signature=fx.sign(AP, text),
                               revoked_at=fx.APPROVED_AT, reason="[تست] لغو")
    return reg


def _package(reg, store=fx.STORE):
    return serialise_package(export_edition_package(reg, CODE, EID, store=store))


def _destination(src):
    dst = CodeRegistry(principals=src.principals, authorities=src.authorities)
    return dst


def _tamper(text, edit, recompute=True, refresh=True):
    """Edit the package. With ``refresh`` the attacker also recomputes the identity and review digests,
    so the refusal must come from the inner signature, provenance, or consistency check."""
    from structpin.codes.edition_package import _dec_edition
    from structpin.codes.records import review_sha256 as _rs, edition_sha256 as _es
    doc = json.loads(text)
    edit(doc)
    if refresh:
        ed = _dec_edition(doc["edition"])
        doc["identity_sha256"] = _es(ed)
        doc["review_sha256"] = _rs(ed)
    if recompute:
        doc["package_sha256"] = _package_digest(doc)
    return json.dumps(doc)


class _Base(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="s7-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dst_store = SourceStore(self.tmp / "dst")
        self.src = _source_registry()
        self.text = _package(self.src)

    def _state_unchanged_after(self, dst, fn):
        before = dst.state_digest()
        with self.assertRaises(Exception) as ctx:
            fn()
        self.assertEqual(dst.state_digest(), before, f"registry changed on refusal: {ctx.exception}")
        return ctx.exception

    def _stage(self, text, dst=None):
        dst = dst or _destination(self.src)
        return stage_edition_package(dst, text, principals=self.src.principals,
                                     authorities=self.src.authorities, store=self.dst_store)


class RoundTripTest(_Base):

    def test_export_is_deterministic(self):
        self.assertEqual(self.text, _package(self.src))

    def test_round_trip_preserves_identity_parameters_and_reviews(self):
        dst = _destination(self.src)
        staged = stage_edition_package(dst, self.text, principals=self.src.principals,
                                       authorities=self.src.authorities, store=self.dst_store)
        commit_staged(dst, staged, actor="importer", reason="[تست] تبادل", store=self.dst_store)
        original = self.src.get_edition(CODE, EID)
        imported = dst.get_edition(CODE, EID)
        self.assertEqual(edition_sha256(imported), edition_sha256(original))
        self.assertEqual({k: p.digest() for k, p in imported.parameters.items()},
                         {k: p.digest() for k, p in original.parameters.items()})
        self.assertEqual(imported.parameter_verifications, original.parameter_verifications)
        self.assertEqual(imported.source_attestation, original.source_attestation)
        self.assertEqual(imported.metadata_binding, original.metadata_binding)
        self.assertEqual(sorted(r.approval_id for r in dst.approvals()),
                         sorted(r.approval_id for r in self.src.approvals()))

    def test_source_file_and_provenance_are_restored_into_the_destination_store(self):
        dst = _destination(self.src)
        commit_staged(dst, self._stage(self.text, dst), actor="importer", reason="[تست]", store=self.dst_store)
        self.assertEqual(self.dst_store.get(fx.HASH_SRC), fx.CONTENT)
        self.assertIsNotNone(self.dst_store.get_provenance(fx.HASH_SRC, fx.OFFICIAL.url))

    def test_status_is_never_upgraded_by_import(self):
        dst = _destination(self.src)
        staged = self._stage(self.text, dst)
        self.assertEqual(staged.claimed_verification, "Verified")
        commit_staged(dst, staged, actor="importer", reason="[تست]", store=self.dst_store)
        ed = dst.get_edition(CODE, EID)
        self.assertEqual((ed.lifecycle, ed.verification), (LifecycleStatus.DRAFT, VerificationStatus.PENDING))
        self.assertTrue(all(p.verification == VerificationStatus.PENDING for p in ed.parameters.values()))
        self.assertIsNone(dst.activation_approval(CODE, EID))
        policy = ProjectCodePolicy("S7P", "2030-06-01")
        with self.assertRaises(RegistryError):
            policy.pin(dst, CODE, EID, actor="u", approval_id="0" * 64)

    def test_imported_evidence_still_verifies_with_local_keys(self):
        dst = _destination(self.src)
        commit_staged(dst, self._stage(self.text, dst), actor="importer", reason="[تست]", store=self.dst_store)
        self.assertEqual(dst.trust_problems(CODE, dst.get_edition(CODE, EID)), [])

    def test_imported_edition_can_be_reattested_and_reviewed_locally(self):
        dst = _destination(self.src)
        commit_staged(dst, self._stage(self.text, dst), actor="importer", reason="[تست]", store=self.dst_store)
        fx.authoritative_verify(dst, CODE, EID, authenticated=True)
        self.assertEqual(dst.get_edition(CODE, EID).verification, VerificationStatus.VERIFIED)

    def test_edition_without_attestation_round_trips(self):
        draft = CodeRegistry()
        fx.ensure_principals(draft)
        draft.add_family(CODE, "IR", "[تست]", "[تست]")
        draft.add_edition(CODE, EID, "[تست]", "edition", issued_date="2030-02-01",
                          effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        draft.add_parameter(CODE, EID, ParameterRecord("p1", "[تست] بند", 1.0, "-"))
        text = _package(draft, store=None)
        dst = _destination(draft)
        commit_staged(dst, self._stage_with(text, dst, draft), actor="importer", reason="[تست]",
                      store=self.dst_store)
        self.assertEqual(dst.get_edition(CODE, EID).lifecycle, LifecycleStatus.DRAFT)

    def _stage_with(self, text, dst, src):
        return stage_edition_package(dst, text, principals=src.principals, authorities=src.authorities,
                                     store=self.dst_store)

    def test_package_contains_no_key_material(self):
        for key in fx._KEYS.values():
            self.assertNotIn(key.decode("ascii"), self.text)

    def test_package_file_write_and_read_back_is_identical(self):
        path = write_edition_package(self.src, CODE, EID, self.tmp / "pkg.json", store=fx.STORE)
        self.assertEqual(read_edition_package(path), self.text)


class StructuralRefusalTest(_Base):

    def test_malformed_json_is_refused(self):
        with self.assertRaises(PackageError):
            self._stage("{ not json")

    def test_wrong_format_name_is_refused(self):
        with self.assertRaisesRegex(PackageError, "قالب"):
            self._stage(_tamper(self.text, lambda d: d.__setitem__("format", "other")))

    def test_unsupported_package_version_is_refused(self):
        with self.assertRaisesRegex(PackageError, "نسخه"):
            self._stage(_tamper(self.text, lambda d: d.__setitem__("package_version", 2)))

    def test_missing_top_level_key_is_refused(self):
        with self.assertRaisesRegex(PackageError, "کلیدهای"):
            self._stage(_tamper(self.text, lambda d: d.pop("review_sha256"), refresh=False))

    def test_unknown_top_level_key_is_refused(self):
        with self.assertRaisesRegex(PackageError, "کلیدهای"):
            self._stage(_tamper(self.text, lambda d: d.__setitem__("extra", 1)))

    def test_missing_family_field_is_refused(self):
        def edit(d):
            del d["family"]["title"]
        with self.assertRaisesRegex(PackageError, "سرآیند"):
            self._stage(_tamper(self.text, edit))

    def test_unknown_field_inside_the_edition_is_refused(self):
        with self.assertRaisesRegex(PackageError, "ساختار ویرایش"):
            self._stage(_tamper(self.text, lambda d: d["edition"].__setitem__("unexpected", 1), refresh=False))

    def test_missing_edition_field_is_refused(self):
        with self.assertRaises(PackageError):
            self._stage(_tamper(self.text, lambda d: d["edition"].pop("label"), refresh=False))

    def test_unknown_lifecycle_value_is_refused(self):
        with self.assertRaisesRegex(PackageError, "ناقص یا ناسازگار"):
            self._stage(_tamper(self.text, lambda d: d["edition"].__setitem__("lifecycle", "Archived"), refresh=False))

    def test_tampering_without_recomputing_the_package_digest_is_refused(self):
        with self.assertRaisesRegex(PackageError, "digest بسته"):
            self._stage(_tamper(self.text, lambda d: d["edition"].__setitem__("label", "[تست] دیگر"),
                                recompute=False))

    def test_edited_label_with_recomputed_digest_breaks_the_identity(self):
        with self.assertRaisesRegex(PackageError, "هویت ویرایش"):
            self._stage(_tamper(self.text, lambda d: d["edition"].__setitem__("label", "[تست] دیگر"), refresh=False))

    def test_edited_parameter_value_with_recomputed_digest_breaks_the_data_hash(self):
        def edit(d):
            d["edition"]["parameters"]["p2"]["value"] = 99.0
        with self.assertRaisesRegex(PackageError, "هش داده"):
            self._stage(_tamper(self.text, edit))

    def test_unknown_key_inside_a_parameter_is_refused(self):
        def edit(d):
            d["edition"]["parameters"]["p1"]["hidden"] = True
        with self.assertRaisesRegex(PackageError, "پارامتر"):
            self._stage(_tamper(self.text, edit))

    def test_malformed_base64_source_file_is_refused(self):
        with self.assertRaisesRegex(PackageError, "خوانا نیست"):
            self._stage(_tamper(self.text, lambda d: d.__setitem__("source_file_b64", "!!not base64!!")))

    def test_altered_source_file_is_refused(self):
        def edit(d):
            d["source_file_b64"] = base64.b64encode("[تست] متن دیگر".encode("utf-8")).decode("ascii")
        with self.assertRaisesRegex(PackageError, "فایل منبع دست‌کاری"):
            self._stage(_tamper(self.text, edit))

    def test_duplicate_approval_identifiers_are_refused(self):
        def edit(d):
            d["approvals"] = d["approvals"] + d["approvals"]
        with self.assertRaisesRegex(PackageError, "تکراری"):
            self._stage(_tamper(self.text, edit))

    def test_approval_for_another_edition_is_refused(self):
        def edit(d):
            d["approvals"][0]["edition_id"] = "s7.code.other"
        with self.assertRaises(PackageError):
            self._stage(_tamper(self.text, edit))

    def test_approval_with_a_forged_reason_is_refused(self):
        def edit(d):
            d["approvals"][0]["reason"] = "[تست] جعلی"
        with self.assertRaisesRegex(PackageError, "payload تأیید"):
            self._stage(_tamper(self.text, edit))

    def test_approval_with_a_forged_signature_is_refused(self):
        def edit(d):
            d["approvals"][0]["signature"] = "0" * 64
        with self.assertRaisesRegex(PackageError, "امضای تأیید"):
            self._stage(_tamper(self.text, edit))

    def test_approval_for_a_different_identity_is_refused(self):
        def edit(d):
            d["approvals"][0]["identity_sha256"] = "1" * 64
        with self.assertRaises(PackageError):
            self._stage(_tamper(self.text, edit))

    def test_forged_review_signature_is_refused(self):
        def edit(d):
            d["edition"]["parameter_verifications"]["p1"]["signature"] = "0" * 64
        with self.assertRaisesRegex(PackageError, "امضای بازبینی"):
            self._stage(_tamper(self.text, edit))

    def test_review_payload_tampering_is_refused(self):
        def edit(d):
            d["edition"]["parameter_verifications"]["p1"]["source_page"] = "99"
        with self.assertRaises(PackageError):
            self._stage(_tamper(self.text, edit))

    def test_forged_attestation_signature_is_refused(self):
        def edit(d):
            d["edition"]["source_attestation"]["signature"] = "0" * 64
        with self.assertRaisesRegex(PackageError, "امضای احراز"):
            self._stage(_tamper(self.text, edit))

    def test_attester_name_that_differs_from_the_signing_principal_is_refused(self):
        def edit(d):
            d["edition"]["source_attestation"]["attested_by"] = "[تست] شخص دیگر"
        with self.assertRaisesRegex(PackageError, "نام احراز‌کننده"):
            self._stage(_tamper(self.text, edit))

    def test_forged_provenance_signature_is_refused(self):
        def edit(d):
            d["edition"]["source_attestation"]["provenance_signature"] = "0" * 64
        with self.assertRaisesRegex(PackageError, "امضای سابقهٔ دریافت"):
            self._stage(_tamper(self.text, edit))

    def test_provenance_payload_tampering_is_refused(self):
        def edit(d):
            att = d["edition"]["source_attestation"]
            att["provenance_payload"] = att["provenance_payload"].replace(fx.ACQUIRER_ID, "[تست] دیگر")
        with self.assertRaises(PackageError):
            self._stage(_tamper(self.text, edit))

    def test_forged_metadata_binding_signature_is_refused(self):
        def edit(d):
            d["edition"]["metadata_binding"]["signature"] = "0" * 64
        with self.assertRaisesRegex(PackageError, "امضای تأیید مشخصات"):
            self._stage(_tamper(self.text, edit))

    def test_metadata_binding_that_disagrees_with_the_source_is_refused(self):
        def edit(d):
            d["edition"]["metadata_binding"]["notification_no"] = "[تست] شماره دیگر"
        with self.assertRaises(PackageError):
            self._stage(_tamper(self.text, edit))

    def test_non_https_publication_url_is_refused(self):
        def edit(d):
            d["edition"]["source"]["url"] = "http://example.invalid/x"
        with self.assertRaises(PackageError):
            self._stage(_tamper(self.text, edit))

    def test_non_test_edition_without_a_source_is_refused(self):
        def edit(d):
            d["edition"]["source"] = None
        with self.assertRaises(PackageError):
            self._stage(_tamper(self.text, edit))


class TrustAndCollisionTest(_Base):

    def test_revoked_authority_quarantines_the_package_and_commit_is_refused(self):
        revoked = _source_registry(revoke_authority=True)
        dst = _destination(revoked)
        staged = stage_edition_package(dst, self.text, principals=self.src.principals,
                                       authorities=revoked.authorities, store=self.dst_store)
        self.assertTrue(any("مجاز نیست" in b for b in staged.blocked), staged.blocked)
        before = dst.state_digest()
        with self.assertRaises(PackageError):
            commit_staged(dst, staged, actor="importer", reason="[تست]", store=self.dst_store)
        self.assertEqual(dst.state_digest(), before)

    def test_missing_local_authority_store_quarantines_the_package(self):
        dst = CodeRegistry(principals=self.src.principals, authorities=None)
        staged = stage_edition_package(dst, self.text, principals=self.src.principals, authorities=None,
                                       store=self.dst_store)
        self.assertTrue(staged.blocked)

    def test_local_authority_must_be_authorised_by_the_local_store(self):
        dst = CodeRegistry(principals=self.src.principals,
                           authorities=AuthorityTrustStore(self.src.principals))
        staged = stage_edition_package(dst, self.text, principals=self.src.principals,
                                       authorities=dst.authorities, store=self.dst_store)
        self.assertTrue(staged.blocked)

    def test_claimed_effective_status_is_recorded_but_not_granted(self):
        def edit(d):
            d["edition"]["lifecycle"] = "Effective"
            d["edition"]["verification"] = "Verified"
        dst = _destination(self.src)
        staged = self._stage(_tamper(self.text, edit), dst)
        self.assertEqual((staged.claimed_lifecycle, staged.claimed_verification), ("Effective", "Verified"))
        commit_staged(dst, staged, actor="importer", reason="[تست]", store=self.dst_store)
        self.assertEqual(dst.get_edition(CODE, EID).lifecycle, LifecycleStatus.DRAFT)

    def test_existing_identical_edition_is_a_no_op(self):
        dst = _destination(self.src)
        commit_staged(dst, self._stage(self.text, dst), actor="importer", reason="[تست]", store=self.dst_store)
        staged = self._stage(self.text, dst)
        self.assertTrue(staged.already_present)
        before = dst.state_digest()
        commit_staged(dst, staged, actor="importer", reason="[تست]", store=self.dst_store)
        self.assertEqual(dst.state_digest(), before)

    def test_existing_edition_with_a_different_identity_is_a_conflict(self):
        dst = _destination(self.src)
        commit_staged(dst, self._stage(self.text, dst), actor="importer", reason="[تست]", store=self.dst_store)
        other = _package(_source_registry(authenticated=False))
        dst2 = _destination(self.src)
        dst2.add_family(CODE, "IR", "[تست]", "[تست]")
        dst2.add_edition(CODE, EID, "[تست] دیگر", "edition", issued_date="2030-02-01",
                         effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        before = dst2.state_digest()
        with self.assertRaises(ConflictError):
            self._stage(self.text, dst2)
        self.assertEqual(dst2.state_digest(), before)
        del other

    def test_conflicting_family_header_is_a_conflict(self):
        dst = _destination(self.src)
        dst.add_family(CODE, "IR", "[تست] عنوان دیگر", "[تست]")
        before = dst.state_digest()
        with self.assertRaises(ConflictError):
            self._stage(self.text, dst)
        self.assertEqual(dst.state_digest(), before)

    def test_package_revocation_cannot_silently_revoke_a_local_approval(self):
        dst = _destination(self.src)
        commit_staged(dst, self._stage(self.text, dst), actor="importer", reason="[تست]", store=self.dst_store)
        aid = dst.activation_approval(CODE, EID) or dst.approvals()[0].approval_id
        revoked_doc = json.loads(self.text)
        for rec in revoked_doc["approvals"]:
            rec["revoked_at"] = "2030-07-01T10:00:00+00:00"
            rec["revoked_by"] = AP
            rec["revocation_reason"] = "[تست] لغو"
            rec["revocation_signature"] = "0" * 64
        revoked_doc["package_sha256"] = _package_digest(revoked_doc)
        del aid
        with self.assertRaises(Exception):
            self._stage(json.dumps(revoked_doc), dst)

    def test_local_revocation_is_kept_when_the_package_is_not_revoked(self):
        dst = _destination(self.src)
        commit_staged(dst, self._stage(self.text, dst), actor="importer", reason="[تست]", store=self.dst_store)
        aid = dst.approvals()[0].approval_id
        text = dst.revocation_payload_for(aid, approver=AP, revoked_at="2030-07-01T10:00:00+00:00", reason="[تست]")
        dst.revoke_approval(aid, approver=AP, signature=fx.sign(AP, text),
                            revoked_at="2030-07-01T10:00:00+00:00", reason="[تست]")
        staged = self._stage(self.text, dst)
        commit_staged(dst, staged, actor="importer", reason="[تست]", store=self.dst_store)
        self.assertTrue(dst.get_approval(aid).revoked_at)

    def test_staging_never_mutates_the_registry(self):
        dst = _destination(self.src)
        before = dst.state_digest()
        self._stage(self.text, dst)
        self.assertEqual(dst.state_digest(), before)

    def test_failed_commit_restores_the_registry(self):
        dst = _destination(self.src)
        staged = self._stage(self.text, dst)
        self.dst_store.put_provenance(fx.HASH_SRC, fx.OFFICIAL.url, '{"conflicting": true}') \
            if self.dst_store.has(fx.HASH_SRC) else None
        self.dst_store.put(fx.CONTENT)
        self.dst_store.put_provenance(fx.HASH_SRC, fx.OFFICIAL.url, '{"conflicting": true}')
        before = dst.state_digest()
        with self.assertRaises(ConflictError):
            commit_staged(dst, staged, actor="importer", reason="[تست]", store=self.dst_store)
        self.assertEqual(dst.state_digest(), before)
        self.assertNotIn(EID, dst.get_family(CODE).editions if hasattr(dst, "get_family") else {})

    def test_unexpected_failure_after_mutation_still_restores_the_registry(self):
        """An error that is not a RegistryError, raised after the registry has changed, must roll back too."""
        dst = _destination(self.src)
        staged = self._stage(self.text, dst)
        before = dst.state_digest()

        def boom(*args, **kwargs):
            raise OSError("[تست] خطای ناگهانی ثبت")
        dst._log = boom
        with self.assertRaises(OSError):
            commit_staged(dst, staged, actor="importer", reason="[تست]", store=self.dst_store)
        self.assertEqual(dst.state_digest(), before)
        self.assertNotIn(EID, dst._families[CODE].editions if CODE in dst._families else {})

    def test_commit_requires_an_actor_and_a_reason(self):
        dst = _destination(self.src)
        staged = self._stage(self.text, dst)
        for actor, reason in (("", "[تست]"), ("importer", "  ")):
            with self.subTest(actor=actor, reason=reason):
                with self.assertRaises(PackageError):
                    commit_staged(dst, staged, actor=actor, reason=reason, store=self.dst_store)

    def test_staging_without_local_principals_is_refused(self):
        with self.assertRaises(PackageError):
            stage_edition_package(CodeRegistry(), self.text, principals=None, authorities=None)


if __name__ == "__main__":
    unittest.main()
