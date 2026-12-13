"""G-10 tests: attester identity, HTTPS publication URLs, signed acquisition provenance bound to the
stored file hash and URL, the governed versioned authority trust store, and explicit signed human
metadata binding.

What these tests establish: relative consistency of signed records and governance decisions.
What they do NOT establish: that any file is a genuine official publication, or that any authority
is genuinely official. Authorities, keys and sources here are synthetic ("[تست]") test fixtures.
Publisher-origin (certificate or signature) verification is not implemented and is not tested.
"""

import dataclasses
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import codes_fixtures as fx
from structpin.codes import (
    CodeRegistry, LifecycleStatus, ParameterRecord, ProjectCodePolicy, RegistryError, SourceStore,
)
from structpin.codes.approvals import ApprovalError, ProvenanceRecord, validate_publication_url
from structpin.codes.authorities import AuthorityTrustStore
from structpin.codes.source_store import SourceIntegrityError

RV, AP, AQ = fx.REVIEWER_ID, fx.APPROVER_ID, fx.ACQUIRER_ID
URL = fx.OFFICIAL.url


class _Base(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="g10-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = SourceStore(self.tmp / "store")

    def _registry(self, params=("p1",)):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        reg.add_family("g10.code", "IR", "[تست]", "[تست]")
        reg.add_edition("g10.code", "g10.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        for pid in params:
            reg.add_parameter("g10.code", "g10.code.ed1", ParameterRecord(pid, f"[تست] بند {pid}", 1.0, "-"))
        return reg

    def _ed(self, reg):
        return reg.get_edition("g10.code", "g10.code.ed1")

    def _acquire(self, reg, content=fx.CONTENT, url=URL):
        return fx.acquire(reg, self.store, content, url)

    def _attest(self, reg, actor=RV, signer=RV, url=URL, source=None):
        src = source or fx.OFFICIAL
        text = reg.attestation_payload_for("g10.code", "g10.code.ed1", src, actor=actor)
        return reg.attest_source("g10.code", "g10.code.ed1", store=self.store, source=src, actor=actor,
                                 credential=(signer, fx.sign(signer, text)))


class IdentityMatchingTest(_Base):

    def test_attester_name_must_equal_the_signing_principal(self):
        """The signature is VALID for RV. Only the name-matching rule can refuse this."""
        reg = self._registry()
        self._acquire(reg)
        payload = reg.attestation_payload_for("g10.code", "g10.code.ed1", fx.OFFICIAL, actor=RV)
        with self.assertRaisesRegex(RegistryError, "نام احراز‌کننده"):
            reg.attest_source("g10.code", "g10.code.ed1", store=self.store, source=fx.OFFICIAL,
                              actor="[تست] شخص دیگر", credential=(RV, fx.sign(RV, payload)))

    def test_matching_attester_is_accepted(self):
        reg = self._registry()
        self._acquire(reg)
        att = self._attest(reg, actor=RV, signer=RV)
        self.assertEqual((att.attested_by, att.attested_by_principal), (RV, RV))

    def test_spoofed_attester_name_on_a_stored_attestation_is_a_trust_problem(self):
        reg = self._registry()
        self._acquire(reg)
        att = self._attest(reg)
        ed = self._ed(reg)
        ed.source_attestation = dataclasses.replace(att, attested_by="[تست] شخص دیگر")
        self.assertTrue(any("نام احراز‌کننده" in p for p in reg.trust_problems("g10.code", ed)))

    def test_attestation_without_a_credential_is_not_trusted(self):
        reg = self._registry()
        self._acquire(reg)
        reg.attest_source("g10.code", "g10.code.ed1", store=self.store, source=fx.OFFICIAL, actor=RV)
        self.assertTrue(any("هویت امضاشده" in p for p in reg.trust_problems("g10.code", self._ed(reg))))


class PublicationUrlTest(_Base):

    VALID = ("https://example.invalid/a", "https://www.example.ir/path/x.pdf?y=1", "https://sub.example.com")
    INVALID = ("http://example.com/x", "https://192.168.0.1/x", "https://[::1]/x", "https://user@example.com",
               "https://user:pw@example.com", "https://example.com:8443/x", "https://example.com/#frag",
               "https://localhost", "https://exa mple.com", "https://example.com/\nx", "", "https://",
               "ftp://example.com/x", "https://example..com", "https://-bad.example.com")

    def test_valid_https_urls_are_accepted(self):
        for url in self.VALID:
            with self.subTest(url=url):
                self.assertEqual(validate_publication_url(url), url)

    def test_invalid_urls_are_refused(self):
        for url in self.INVALID:
            with self.subTest(url=url):
                with self.assertRaises(ApprovalError):
                    validate_publication_url(url)

    def test_non_string_url_is_refused(self):
        for bad in (None, 5, b"https://example.com"):
            with self.subTest(url=repr(bad)):
                with self.assertRaises(ApprovalError):
                    validate_publication_url(bad)

    def test_edition_source_with_invalid_url_is_refused(self):
        reg = CodeRegistry()
        with self.assertRaises(RegistryError):
            reg.add_edition("g10.code", "g10.code.bad", "[تست]", "edition", source=dataclasses.replace(
                fx.OFFICIAL, url="http://example.invalid/x"), is_test_data=False)

    def test_attestation_with_invalid_url_is_refused_before_anything_else(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            reg.attest_source("g10.code", "g10.code.ed1", store=self.store,
                              source=dataclasses.replace(fx.OFFICIAL, url="http://example.invalid/x"), actor=RV)


class ProvenanceTest(_Base):

    def test_missing_provenance_refuses_attestation(self):
        reg = self._registry()
        self.store.put(fx.CONTENT)                       # file present, no acquisition record
        with self.assertRaises(RegistryError):
            reg.attest_source("g10.code", "g10.code.ed1", store=self.store, source=fx.OFFICIAL, actor=RV)

    def test_provenance_for_another_url_does_not_authorise_this_source(self):
        reg = self._registry()
        self._acquire(reg, url="https://example.invalid/other")
        with self.assertRaises(RegistryError):
            reg.attest_source("g10.code", "g10.code.ed1", store=self.store, source=fx.OFFICIAL, actor=RV)

    def test_provenance_filed_under_another_file_hash_is_a_hash_mismatch(self):
        reg = self._registry()
        self._acquire(reg)                                # provenance for CONTENT
        other = self.store.put(fx.CONTENT_ALT)           # a different stored file
        text = self.store.get_provenance(fx.HASH_SRC, URL)
        self.store.put_provenance(other, URL, text)      # copied under the wrong hash
        alt_source = dataclasses.replace(fx.OFFICIAL, file_sha256=other)
        with self.assertRaises(RegistryError):
            reg.attest_source("g10.code", "g10.code.ed1", store=self.store, source=alt_source, actor=RV)

    def test_tampered_stored_provenance_is_refused(self):
        reg = self._registry()
        self._acquire(reg)
        data = json.loads(self.store.get_provenance(fx.HASH_SRC, URL))
        data["acquired_by"] = "[تست] شخص دیگر"        # change a field; the signed payload is untouched
        self.store._provenance_path(fx.HASH_SRC, URL).write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(RegistryError):
            self._attest(reg)

    def test_tampered_signed_payload_is_refused_even_with_consistent_fields(self):
        reg = self._registry()
        self._acquire(reg)
        data = json.loads(self.store.get_provenance(fx.HASH_SRC, URL))
        data["signed_payload"] = data["signed_payload"].replace(fx.ACQUIRER_ID, "[تست] دیگر")
        self.store._provenance_path(fx.HASH_SRC, URL).write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(RegistryError):
            self._attest(reg)

    def test_provenance_survives_a_registry_rollback(self):
        reg = self._registry()
        reg.checkpoint("before")
        self._acquire(reg)
        reg.rollback("before", actor="u", reason="[تست]")
        self.assertIsNotNone(self.store.get_provenance(fx.HASH_SRC, URL))

    def test_provenance_is_write_once(self):
        reg = self._registry()
        self._acquire(reg)
        with self.assertRaises(SourceIntegrityError):
            self.store.put_provenance(fx.HASH_SRC, URL, self.store.get_provenance(fx.HASH_SRC, URL))

    def test_provenance_requires_the_file_in_the_store(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            fx.acquire(reg, self.store, fx.CONTENT_ALT, URL) if False else reg.record_acquisition(
                self.store, file_sha256=fx.HASH_ALT, source_url=URL, acquired_by=AQ, method="owner_supplied",
                acquired_at=fx.REVIEW_STAMP, signature=fx.sign(AQ, reg.acquisition_payload_for(
                    fx.HASH_ALT, URL, acquired_by=AQ, method="owner_supplied", acquired_at=fx.REVIEW_STAMP)))

    def test_provenance_must_be_signed_by_an_acquirer(self):
        reg = self._registry()
        self.store.put(fx.CONTENT)
        payload = reg.acquisition_payload_for(fx.HASH_SRC, URL, acquired_by=RV, method="owner_supplied",
                                              acquired_at=fx.REVIEW_STAMP)
        with self.assertRaises(RegistryError):
            reg.record_acquisition(self.store, file_sha256=fx.HASH_SRC, source_url=URL, acquired_by=RV,
                                   method="owner_supplied", acquired_at=fx.REVIEW_STAMP,
                                   signature=fx.sign(RV, payload))

    def test_unknown_acquisition_method_is_refused(self):
        reg = self._registry()
        self.store.put(fx.CONTENT)
        with self.assertRaises(RegistryError):
            reg.record_acquisition(self.store, file_sha256=fx.HASH_SRC, source_url=URL, acquired_by=AQ,
                                   method="magic", acquired_at=fx.REVIEW_STAMP,
                                   signature=fx.sign(AQ, reg.acquisition_payload_for(
                                       fx.HASH_SRC, URL, acquired_by=AQ, method="magic",
                                       acquired_at=fx.REVIEW_STAMP)))

    def test_forged_provenance_signature_in_the_attestation_is_a_trust_problem(self):
        reg = self._registry()
        self._acquire(reg)
        att = self._attest(reg)
        ed = self._ed(reg)
        ed.source_attestation = dataclasses.replace(att, provenance_signature="0" * 64)
        self.assertTrue(any("سابقهٔ دریافت" in p for p in reg.trust_problems("g10.code", ed)))

    def test_forged_provenance_signature_is_refused_at_attestation(self):
        """Correct payload and fields, but a signature that does not verify: refused when attesting."""
        reg = self._registry()
        self._acquire(reg)
        data = json.loads(self.store.get_provenance(fx.HASH_SRC, URL))
        data["signature"] = "0" * 64
        self.store._provenance_path(fx.HASH_SRC, URL).write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(RegistryError, "امضای سابقهٔ دریافت"):
            self._attest(reg)

    def test_provenance_record_serialises_and_parses_back(self):
        reg = self._registry()
        self._acquire(reg)
        rec = ProvenanceRecord.from_serialised(self.store.get_provenance(fx.HASH_SRC, URL))
        self.assertIsInstance(rec, ProvenanceRecord)
        self.assertEqual(ProvenanceRecord.from_serialised(rec.serialised()), rec)


class AuthorityTrustStoreTest(_Base):

    def _store(self):
        return AuthorityTrustStore(fx.test_principals())

    def _approve(self, store, name, approver=AP, signer=AP, reason="[تست]"):
        text = store.payload_for("add", name, approver=approver, approved_at=fx.APPROVED_AT, reason=reason)
        return store.approve(name, approver=approver, signature=fx.sign(signer, text),
                             approved_at=fx.APPROVED_AT, reason=reason)

    def _revoke(self, store, name, approver=AP, signer=AP):
        text = store.payload_for("revoke", name, approver=approver, approved_at=fx.APPROVED_AT, reason="[تست] لغو")
        return store.revoke(name, approver=approver, signature=fx.sign(signer, text),
                            revoked_at=fx.APPROVED_AT, reason="[تست] لغو")

    def test_approval_increments_the_version_and_changes_the_digest(self):
        store = self._store()
        before = store.digest()
        self._approve(store, "[تست] مرجع الف")
        self.assertEqual(store.version, 1)
        self.assertTrue(store.is_authorized("[تست] مرجع الف"))
        self.assertNotEqual(store.digest(), before)

    def test_approval_requires_the_approver_role(self):
        store = self._store()
        with self.assertRaises(ApprovalError):
            self._approve(store, "[تست] مرجع الف", approver=RV, signer=RV)

    def test_approval_with_a_wrong_signature_is_refused(self):
        store = self._store()
        with self.assertRaises(ApprovalError):
            self._approve(store, "[تست] مرجع الف", signer=fx.APPROVER_B_ID)

    def test_duplicate_and_malformed_names_are_refused(self):
        store = self._store()
        self._approve(store, "[تست] مرجع الف")
        with self.assertRaises(ApprovalError):
            self._approve(store, "[تست] مرجع الف")
        for bad in ("", "  [تست]  ", None):
            with self.subTest(name=repr(bad)):
                with self.assertRaises(ApprovalError):
                    self._approve(store, bad)

    def test_revocation_removes_authorisation_and_is_versioned(self):
        store = self._store()
        self._approve(store, "[تست] مرجع الف")
        self._revoke(store, "[تست] مرجع الف")
        self.assertFalse(store.is_authorized("[تست] مرجع الف"))
        self.assertEqual(store.version, 2)

    def test_revocation_requires_an_approver_and_an_active_entry(self):
        store = self._store()
        self._approve(store, "[تست] مرجع الف")
        with self.assertRaises(ApprovalError):
            self._revoke(store, "[تست] مرجع الف", approver=RV, signer=RV)
        with self.assertRaises(ApprovalError):
            self._revoke(store, "[تست] مرجع ناموجود")

    def test_reapproval_after_revocation_is_a_new_versioned_entry(self):
        store = self._store()
        self._approve(store, "[تست] مرجع الف")
        self._revoke(store, "[تست] مرجع الف")
        self._approve(store, "[تست] مرجع الف")
        self.assertTrue(store.is_authorized("[تست] مرجع الف"))
        self.assertEqual(store.version, 3)
        self.assertEqual([e.action for e in store.history()], ["add", "revoke", "add"])

    def test_history_is_append_only(self):
        store = self._store()
        self._approve(store, "[تست] مرجع الف")
        snapshot = store.history()
        self._revoke(store, "[تست] مرجع الف")
        self.assertEqual(store.history()[:1], snapshot)

    def test_unauthorised_authority_refuses_attestation(self):
        reg = self._registry()
        self._acquire(reg)
        reg.authorities = AuthorityTrustStore(reg.principals)
        with self.assertRaises(RegistryError):
            self._attest(reg)

    def test_revoked_authority_refuses_new_attestation(self):
        reg = self._registry()
        self._acquire(reg)
        self._revoke(reg.authorities, fx.TEST_AUTHORITY)
        with self.assertRaises(RegistryError):
            self._attest(reg)

    def test_attestation_records_the_authority_version_and_digest(self):
        reg = self._registry()
        self._acquire(reg)
        att = self._attest(reg)
        self.assertEqual(att.authority_version, reg.authorities.version)
        self.assertEqual(att.authority_trust_digest, reg.authorities.digest())

    def test_revoked_authority_invalidates_an_existing_attestation_and_its_pins(self):
        reg = self._registry()
        fx.authoritative_verify(reg, "g10.code", "g10.code.ed1", authenticated=True, reviewer=RV,
                                actor=RV)
        fx.finish_activation(reg, "g10.code", "g10.code.ed1", actor="u")
        policy = ProjectCodePolicy("G10P", "2030-06-01")
        fx.pin(policy, reg, "g10.code", "g10.code.ed1", actor="u")
        self.assertEqual(policy.verify_pins(reg), [])
        self._revoke(reg.authorities, fx.TEST_AUTHORITY)
        self.assertTrue(any("مرجع" in p for p in policy.verify_pins(reg)), policy.verify_pins(reg))
        with self.assertRaises(RegistryError):
            policy.authoritative_snapshot(reg)


class MetadataBindingTest(_Base):

    def _attested(self):
        reg = self._registry()
        self._acquire(reg)
        self._attest(reg)
        return reg

    def _bind(self, reg, actor=RV, signer=RV, at=fx.REVIEW_STAMP):
        text = reg.metadata_binding_payload_for("g10.code", "g10.code.ed1", actor=actor, bound_at=at)
        return reg.bind_source_metadata("g10.code", "g10.code.ed1", actor=actor,
                                        credential=(signer, fx.sign(signer, text)), bound_at=at)

    def test_binding_records_the_exact_source_fields_and_the_human_statement(self):
        reg = self._attested()
        binding = self._bind(reg)
        self.assertEqual((binding.file_sha256, binding.notification_no, binding.notification_date),
                         (fx.HASH_SRC, fx.OFFICIAL.notification_no, fx.OFFICIAL.notification_date))
        self.assertIn("بررسی انسانی", binding.signed_payload)

    def test_binding_requires_an_attested_source_first(self):
        reg = self._registry()
        with self.assertRaises(RegistryError):
            self._bind(reg)

    def test_unsigned_binding_is_refused(self):
        reg = self._attested()
        with self.assertRaises(RegistryError):
            reg.bind_source_metadata("g10.code", "g10.code.ed1", actor=RV, credential=None,
                                     bound_at=fx.REVIEW_STAMP)

    def test_binding_name_must_match_the_signing_principal(self):
        reg = self._attested()
        with self.assertRaises(RegistryError):
            self._bind(reg, actor="[تست] شخص دیگر", signer=RV)

    def test_missing_binding_is_a_trust_problem(self):
        reg = self._attested()
        self.assertTrue(any("تأیید انسانی" in p for p in reg.trust_problems("g10.code", self._ed(reg))))

    def test_tampered_binding_fields_are_refused(self):
        reg = self._attested()
        binding = self._bind(reg)
        ed = self._ed(reg)
        ed.metadata_binding = dataclasses.replace(binding, notification_no="[تست] شماره دیگر")
        problems = reg.trust_problems("g10.code", ed)
        self.assertTrue(any("همخوان نیست" in p for p in problems), problems)

    def test_binding_with_a_forged_signature_is_refused(self):
        reg = self._attested()
        binding = self._bind(reg)
        ed = self._ed(reg)
        ed.metadata_binding = dataclasses.replace(binding, signature="0" * 64)
        self.assertTrue(any("امضای تأیید مشخصات" in p for p in reg.trust_problems("g10.code", ed)))

    def test_source_change_clears_the_binding(self):
        reg = self._attested()
        self._bind(reg)
        new_source = dataclasses.replace(fx.OFFICIAL, title="[تست] عنوان دیگر")
        ed0 = self._ed(reg)
        reg.update_edition(ed0.code_id, ed0.edition_id, actor="u", reason="[تست] تغییر منبع", source=new_source)
        self._attest(reg, source=new_source)
        self.assertIsNone(self._ed(reg).metadata_binding)

    def test_binding_that_no_longer_matches_the_live_source_is_refused(self):
        reg = self._attested()
        self._bind(reg)
        ed = self._ed(reg)
        ed.source = dataclasses.replace(ed.source, notification_date="2031-01-01")   # bypasses the update path
        problems = reg.trust_problems("g10.code", ed)
        self.assertTrue(any("همخوان نیست" in p for p in problems), problems)

    def test_binding_is_part_of_the_reviewed_state_digest(self):
        reg = self._attested()
        self._bind(reg)
        from structpin.codes import review_sha256
        with_binding = review_sha256(self._ed(reg))
        self._ed(reg).metadata_binding = None
        self.assertNotEqual(review_sha256(self._ed(reg)), with_binding)


class RegisteredSyntheticAuthorityTest(unittest.TestCase):

    def test_the_test_authority_store_contains_only_synthetic_names(self):
        store = fx.test_authorities(fx.test_principals())
        for entry in store.history():
            self.assertTrue(entry.authority.startswith("[تست]"), entry.authority)


if __name__ == "__main__":
    unittest.main()
