"""S5 tests: authenticated principals, signed approvals and revocations (G-14), typed
approval-bound overrides (G-22), and the attestation and approver-separation requirements.

HMAC here proves integrity relative to a registered secret key. It does not prove the identity
of a real person, and it is not an official or government signature. The synthetic test keys
live only in tests/codes_fixtures.py. All values are labelled "[تست]".
"""

import dataclasses
import json
import unittest

import codes_fixtures as fx
from structpin.codes import (
    ApprovalError, CodeRegistry, CodeSnapshot, LifecycleStatus, OverrideRecord, ParameterRecord,
    PrincipalRegistry, ProjectCodePolicy, RegistryError, SourceRef, sign_payload,
)
from structpin.codes.approvals import MIN_KEY_BYTES, approval_payload
from structpin.codes.states import InvalidTransition
from structpin.design.steel.interfaces import DesignContext, NotVerified
from structpin.codes.project import unit_pin_subject
from structpin.units import REGISTRY

RV, RB, AP, AB = fx.REVIEWER_ID, fx.REVIEWER_B_ID, fx.APPROVER_ID, fx.APPROVER_B_ID
ALT_KEY = b"z" * 32


def _activated(params=("p1", "p2"), effective="2030-03-01", until="", methods=()):
    reg = CodeRegistry()
    reg.add_family("s5.code", "IR", "[تست]", "[تست]")
    reg.add_edition("s5.code", "s5.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                    effective_from=effective, effective_until=until, source=fx.OFFICIAL,
                    is_test_data=False, methods=methods)
    for pid in params:
        reg.add_parameter("s5.code", "s5.code.ed1", ParameterRecord(pid, f"[تست] بند {pid}", len(pid), "-"))
    fx.activate(reg, "s5.code", "s5.code.ed1")
    return reg


def _ed(reg):
    return reg.get_edition("s5.code", "s5.code.ed1")


def _issued_pending(params=("p1",)):
    """Reviewed and attested, lifecycle Issued, no activation approval yet."""
    reg = CodeRegistry()
    reg.add_family("s5.code", "IR", "[تست]", "[تست]")
    reg.add_edition("s5.code", "s5.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                    effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
    for pid in params:
        reg.add_parameter("s5.code", "s5.code.ed1", ParameterRecord(pid, f"[تست] بند {pid}", 1.0, "-"))
    fx.ensure_principals(reg)
    fx.authoritative_verify(reg, "s5.code", "s5.code.ed1", content=fx.CONTENT, authenticated=True)
    reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.PUBLISHED, actor="t")
    reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.ISSUED, actor="t")
    return reg


def _approve_activation(reg, approver=AP, approved_at=fx.APPROVED_AT, reason="[تست] تأیید", signer=None):
    text = reg.approval_payload_for("s5.code", "s5.code.ed1", scope="activation", approver=approver,
                                    approved_at=approved_at, reason=reason)
    sig = fx.sign(signer or approver, text)
    return reg.approve("s5.code", "s5.code.ed1", scope="activation", approver=approver,
                       signature=sig, approved_at=approved_at, reason=reason)


def _pinned(reg=None, basis="2030-06-01"):
    reg = reg or _activated()
    policy = ProjectCodePolicy("S5P", basis)
    fx.pin(policy, reg, "s5.code", "s5.code.ed1", actor="u")
    return reg, policy


def _revoke(reg, approval_id, approver=AP, revoked_at="2030-07-01T10:00:00+00:00", reason="[تست] لغو"):
    text = reg.revocation_payload_for(approval_id, approver=approver, revoked_at=revoked_at, reason=reason)
    return reg.revoke_approval(approval_id, approver=approver, signature=fx.sign(approver, text),
                               revoked_at=revoked_at, reason=reason)


# ---------- principals and signatures (authentication) ----------

class PrincipalAuthenticationTest(unittest.TestCase):

    def setUp(self):
        self.p = PrincipalRegistry()
        self.p.add("alice", ("approver",), b"k" * 32)

    def test_key_must_be_at_least_one_digest_long_boundary(self):
        self.assertEqual(MIN_KEY_BYTES, 32)
        with self.assertRaises(ApprovalError):
            PrincipalRegistry().add("x", ("approver",), b"k" * 31)
        PrincipalRegistry().add("x", ("approver",), b"k" * 32)

    def test_string_key_is_refused(self):
        with self.assertRaises(ApprovalError):
            PrincipalRegistry().add("x", ("approver",), "k" * 40)

    def test_roles_are_strict(self):
        for roles in ((), ("admin",), ("approver", "approver")):
            with self.subTest(roles=roles):
                with self.assertRaises(ApprovalError):
                    PrincipalRegistry().add("x", roles, b"k" * 32)

    def test_duplicate_and_empty_identities_are_refused(self):
        with self.assertRaises(ApprovalError):
            self.p.add("alice", ("reviewer",), b"k" * 32)
        with self.assertRaises(ApprovalError):
            PrincipalRegistry().add("   ", ("approver",), b"k" * 32)

    def test_valid_signature_verifies(self):
        sig = sign_payload(b"k" * 32, "payload")
        self.assertTrue(self.p.verify("alice", "approver", "payload", sig))

    def test_wrong_key_wrong_role_unknown_principal_tampering_and_empty_signature_fail(self):
        good = sign_payload(b"k" * 32, "payload")
        self.assertFalse(self.p.verify("alice", "approver", "payload", sign_payload(ALT_KEY, "payload")))
        self.assertFalse(self.p.verify("alice", "reviewer", "payload", good))
        self.assertFalse(self.p.verify("mallory", "approver", "payload", good))
        self.assertFalse(self.p.verify("alice", "approver", "payloaD", good))
        self.assertFalse(self.p.verify("alice", "approver", "payload", ""))
        self.assertFalse(self.p.verify("alice", "approver", "payload", None))

    def test_sign_payload_refuses_a_short_key(self):
        with self.assertRaises(ApprovalError):
            sign_payload(b"short", "payload")


# ---------- activation (G-14) ----------

class ActivationApprovalTest(unittest.TestCase):

    def test_fixture_activation_records_an_approval_with_its_evidence(self):
        reg = _activated()
        aid = reg.activation_approval("s5.code", "s5.code.ed1")
        self.assertIsNotNone(aid)
        rec = reg.get_approval(aid)
        self.assertEqual((rec.scope, rec.approver), ("activation", AP))
        self.assertEqual(rec.identity_sha256, reg.approvals()[0].identity_sha256)
        self.assertEqual(rec.approved_at, fx.APPROVED_AT)

    def test_activation_refused_without_an_approval(self):
        reg = _issued_pending()
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.EFFECTIVE, actor="u")

    def test_missing_dates_are_reported_before_the_approval_rule(self):
        reg = CodeRegistry()
        reg.add_family("s5.code", "IR", "[تست]", "[تست]")
        reg.add_edition("s5.code", "s5.code.ed1", "[تست]", "edition", source=fx.OFFICIAL, is_test_data=False)
        reg.add_parameter("s5.code", "s5.code.ed1", ParameterRecord("p1", "[تست]", 1.0, "-"))
        with self.assertRaises(InvalidTransition) as ctx:
            reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.EFFECTIVE, actor="u")
        self.assertNotIn("G-14", str(ctx.exception))

    def test_activation_refused_with_an_unknown_or_none_approval_id(self):
        reg = _issued_pending()
        for bad in ("nonexistent", ""):
            with self.subTest(approval=bad):
                with self.assertRaises(InvalidTransition):
                    reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.EFFECTIVE,
                                             actor="u", approval_id=bad)

    def test_approver_may_not_be_a_reviewer_of_the_same_edition(self):
        reg = _issued_pending()
        with self.assertRaises(ApprovalError):
            _approve_activation(reg, approver=RV)     # RV holds only the reviewer role, not approver
        # A principal holding both roles cannot approve their own review.
        principals = fx.test_principals()
        principals.add("both", ("reviewer", "approver"), b"b" * 32)
        reg2 = CodeRegistry(principals=principals)
        reg2.authorities = fx.test_authorities(principals)
        reg2.add_family("s5.code", "IR", "[تست]", "[تست]")
        reg2.add_edition("s5.code", "s5.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                         effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        reg2.add_parameter("s5.code", "s5.code.ed1", ParameterRecord("p1", "[تست]", 1.0, "-"))
        fx.acquire(reg2, fx.STORE, fx.CONTENT, fx.OFFICIAL.url)
        text = reg2.attestation_payload_for("s5.code", "s5.code.ed1", fx.OFFICIAL, actor="both")
        reg2.attest_source("s5.code", "s5.code.ed1", store=fx.STORE, source=fx.OFFICIAL, actor="both",
                           credential=("both", sign_payload(b"b" * 32, text)))
        vtext = reg2.review_payload_for("s5.code", "s5.code.ed1", "p1", actor="both",
                                        verified_at=fx.REVIEW_STAMP, source_page="1")
        reg2.verify_parameter("s5.code", "s5.code.ed1", "p1", actor="both", verified_at=fx.REVIEW_STAMP,
                              source_page="1", credential=("both", sign_payload(b"b" * 32, vtext)))
        btext = reg2.metadata_binding_payload_for("s5.code", "s5.code.ed1", actor="both",
                                                  bound_at=fx.REVIEW_STAMP)
        reg2.bind_source_metadata("s5.code", "s5.code.ed1", actor="both",
                                  credential=("both", sign_payload(b"b" * 32, btext)), bound_at=fx.REVIEW_STAMP)
        reg2.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.PUBLISHED, actor="t")
        reg2.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.ISSUED, actor="t")
        with self.assertRaises(ApprovalError):
            aptext = reg2.approval_payload_for("s5.code", "s5.code.ed1", scope="activation", approver="both",
                                               approved_at=fx.APPROVED_AT, reason="[تست]")
            reg2.approve("s5.code", "s5.code.ed1", scope="activation", approver="both",
                         signature=sign_payload(b"b" * 32, aptext), approved_at=fx.APPROVED_AT, reason="[تست]")

    def test_approval_requires_the_approver_role(self):
        reg = _issued_pending()
        with self.assertRaises(ApprovalError):
            _approve_activation(reg, approver=RV, signer=RV)

    def test_bad_approval_signature_is_refused(self):
        reg = _issued_pending()
        text = reg.approval_payload_for("s5.code", "s5.code.ed1", scope="activation", approver=AP,
                                        approved_at=fx.APPROVED_AT, reason="[تست]")
        with self.assertRaises(ApprovalError):
            reg.approve("s5.code", "s5.code.ed1", scope="activation", approver=AP,
                        signature=fx.sign(AB, text), approved_at=fx.APPROVED_AT, reason="[تست]")

    def test_approval_is_refused_when_the_reviews_are_unauthenticated(self):
        reg = CodeRegistry()
        reg.add_family("s5.code", "IR", "[تست]", "[تست]")
        reg.add_edition("s5.code", "s5.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        reg.add_parameter("s5.code", "s5.code.ed1", ParameterRecord("p1", "[تست]", 1.0, "-"))
        fx.ensure_principals(reg)
        fx.authoritative_verify(reg, "s5.code", "s5.code.ed1", content=fx.CONTENT)   # no credentials
        reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.PUBLISHED, actor="t")
        reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.ISSUED, actor="t")
        with self.assertRaises(ApprovalError):
            _approve_activation(reg)

    def test_approval_date_boundary_is_inclusive_of_the_last_evidence_time(self):
        reg = _issued_pending()
        with self.assertRaises(ApprovalError):
            _approve_activation(reg, approved_at="2030-04-30T10:00:00+00:00")   # before the review stamp
        rec = _approve_activation(reg, approved_at=fx.REVIEW_STAMP)           # equal to the review stamp
        self.assertEqual(rec.approved_at, fx.REVIEW_STAMP)

    def test_naive_approval_timestamp_is_refused(self):
        reg = _issued_pending()
        with self.assertRaises(ApprovalError):
            reg.approval_payload_for("s5.code", "s5.code.ed1", scope="activation", approver=AP,
                                     approved_at="2030-06-01T10:00:00", reason="[تست]")

    def test_wrong_scope_approval_cannot_activate(self):
        reg = _issued_pending()
        text = reg.approval_payload_for("s5.code", "s5.code.ed1", scope="pin", approver=AP,
                                        approved_at=fx.APPROVED_AT, reason="[تست]", date_basis="2030-06-01")
        with self.assertRaises(ApprovalError):
            reg.approve("s5.code", "s5.code.ed1", scope="pin", approver=AP, signature=fx.sign(AP, text),
                        approved_at=fx.APPROVED_AT, reason="[تست]", date_basis="2030-06-01")

    def test_approval_refused_when_not_issued(self):
        reg = _issued_pending()
        reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.DEPRECATED, actor="u")
        with self.assertRaises(ApprovalError):
            _approve_activation(reg)

    def test_approval_without_a_key_registry_is_refused(self):
        reg = _issued_pending()
        reg.principals = None
        with self.assertRaises(ApprovalError):
            reg.approve("s5.code", "s5.code.ed1", scope="activation", approver=AP, signature="x",
                        approved_at=fx.APPROVED_AT, reason="[تست]")

    def test_approval_without_a_reason_is_refused(self):
        reg = _issued_pending()
        with self.assertRaises(ApprovalError):
            _approve_activation(reg, reason="   ")

    def test_identical_approval_is_idempotent(self):
        reg = _issued_pending()
        first = _approve_activation(reg)
        second = _approve_activation(reg)
        self.assertEqual(first.approval_id, second.approval_id)
        self.assertEqual(len(reg.approvals()), 1)


# ---------- tampering, revocation and invalidation ----------

class TamperAndRevocationTest(unittest.TestCase):

    def test_stored_approval_fields_must_match_the_signed_payload(self):
        reg = _activated()
        aid = reg.activation_approval("s5.code", "s5.code.ed1")
        forged = dataclasses.replace(reg.get_approval(aid), approver=RB)   # signature no longer covers this
        reg._approvals[aid] = forged
        problems = reg.check_approval(aid, scope="activation", code_id="s5.code", edition_id="s5.code.ed1")
        self.assertTrue(any("دست‌کاری" in p for p in problems), problems)

    def test_approval_becomes_invalid_when_the_edition_identity_changes(self):
        reg = _activated()
        aid = reg.activation_approval("s5.code", "s5.code.ed1")
        reg.update_edition("s5.code", "s5.code.ed1", actor="u", reason="[تست]", label="[تست] دیگر")
        problems = reg.check_approval(aid, scope="activation", code_id="s5.code", edition_id="s5.code.ed1")
        self.assertTrue(any("هویت ویرایش" in p for p in problems), problems)

    def test_approval_becomes_invalid_when_the_data_changes(self):
        reg = _activated()
        aid = reg.activation_approval("s5.code", "s5.code.ed1")
        reg.add_parameter("s5.code", "s5.code.ed1", ParameterRecord("p9", "[تست]", 9.0, "-"))
        problems = reg.check_approval(aid, scope="activation", code_id="s5.code", edition_id="s5.code.ed1")
        self.assertTrue(problems)

    def test_revoking_the_activation_invalidates_pins_and_snapshots(self):
        reg, policy = _pinned()
        aid = reg.activation_approval("s5.code", "s5.code.ed1")
        _revoke(reg, aid)
        self.assertTrue(any("لغو" in p for p in policy.verify_pins(reg)))
        with self.assertRaises(RegistryError):
            policy.authoritative_snapshot(reg)

    def test_revoking_the_activation_invalidates_design_contexts(self):
        reg, policy = _pinned(_activated(methods=("[تست] روش",)))
        ctx = DesignContext.from_project(policy, reg, "s5.code", "[تست] روش")
        self.assertIs(ctx.require_verified(reg).lifecycle, LifecycleStatus.EFFECTIVE)
        _revoke(reg, reg.activation_approval("s5.code", "s5.code.ed1"))
        with self.assertRaises(NotVerified):
            ctx.require_verified(reg)

    def test_revoking_the_pin_approval_invalidates_the_pin(self):
        reg, policy = _pinned()
        _revoke(reg, policy.pin_approvals["s5.code"])
        self.assertTrue(any("لغو" in p for p in policy.verify_pins(reg)))
        with self.assertRaises(RegistryError):
            policy.authoritative_snapshot(reg)

    def test_repinning_with_a_fresh_approval_restores_validity(self):
        reg, policy = _pinned()
        _revoke(reg, policy.pin_approvals["s5.code"])
        fx.pin(policy, reg, "s5.code", "s5.code.ed1", actor="u", approved_at="2030-08-01T10:00:00+00:00")
        self.assertEqual(policy.verify_pins(reg), [])
        policy.authoritative_snapshot(reg)

    def test_revocation_requires_an_approver_and_a_valid_signature(self):
        reg = _activated()
        aid = reg.activation_approval("s5.code", "s5.code.ed1")
        text = reg.revocation_payload_for(aid, approver=RV, revoked_at="2030-07-01T10:00:00+00:00", reason="[تست]")
        with self.assertRaises(ApprovalError):
            reg.revoke_approval(aid, approver=RV, signature=fx.sign(RV, text),
                                revoked_at="2030-07-01T10:00:00+00:00", reason="[تست]")
        with self.assertRaises(ApprovalError):
            reg.revoke_approval(aid, approver=AP, signature=fx.sign(AB, text),
                                revoked_at="2030-07-01T10:00:00+00:00", reason="[تست]")

    def test_revocation_is_recorded_once_and_needs_a_reason(self):
        reg = _activated()
        aid = reg.activation_approval("s5.code", "s5.code.ed1")
        with self.assertRaises(ApprovalError):
            _revoke(reg, aid, reason="  ")
        _revoke(reg, aid)
        with self.assertRaises(ApprovalError):
            _revoke(reg, aid)
        self.assertTrue(reg.get_approval(aid).revoked_at)

    def test_revoked_approval_cannot_authorise_a_new_activation(self):
        reg = _issued_pending()
        aid = _approve_activation(reg).approval_id
        _revoke(reg, aid)
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.EFFECTIVE, actor="u",
                                     approval_id=aid)

    def test_unknown_approval_id_is_reported(self):
        reg = _activated()
        with self.assertRaises(ApprovalError):
            reg.get_approval("missing")
        self.assertEqual(reg.check_approval("missing", scope="activation", code_id="s5.code",
                                            edition_id="s5.code.ed1"), ["شیء تأیید وجود ندارد"])


# ---------- forged signatures and identity spoofing (trust evaluation) ----------

class ForgedEvidenceTest(unittest.TestCase):

    def test_forged_review_signature_is_refused_even_with_a_correct_payload(self):
        reg = _activated()
        ed = _ed(reg)
        rec = ed.parameter_verifications["p1"]
        ed.parameter_verifications["p1"] = dataclasses.replace(rec, signature="0" * 64)
        problems = reg.trust_problems("s5.code", ed)
        self.assertIn("p1: امضای بازبینی معتبر نیست", problems)

    def test_forged_attestation_signature_is_refused_even_with_a_correct_payload(self):
        reg = _activated()
        ed = _ed(reg)
        att = ed.source_attestation
        ed.source_attestation = dataclasses.replace(att, signature="0" * 64)
        self.assertIn("امضای احراز منبع معتبر نیست", reg.trust_problems("s5.code", ed))

    def test_pin_is_refused_when_a_review_signature_is_forged(self):
        reg = _activated()
        ed = _ed(reg)
        rec = ed.parameter_verifications["p1"]
        ed.parameter_verifications["p1"] = dataclasses.replace(rec, signature="1" * 64)
        policy = ProjectCodePolicy("S5P", "2030-06-01")
        with self.assertRaises(RegistryError):
            fx.pin(policy, reg, "s5.code", "s5.code.ed1", actor="u")

    def test_reviewer_name_must_equal_the_authenticated_principal(self):
        reg = CodeRegistry()
        reg.add_family("s5.code", "IR", "[تست]", "[تست]")
        reg.add_edition("s5.code", "s5.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        reg.add_parameter("s5.code", "s5.code.ed1", ParameterRecord("p1", "[تست]", 1.0, "-"))
        fx.ensure_principals(reg)
        fx.acquire(reg, fx.STORE, fx.CONTENT, fx.OFFICIAL.url)
        text = reg.attestation_payload_for("s5.code", "s5.code.ed1", fx.OFFICIAL, actor=RV)
        reg.attest_source("s5.code", "s5.code.ed1", store=fx.STORE, source=fx.OFFICIAL, actor=RV,
                          credential=(RV, fx.sign(RV, text)))
        vtext = reg.review_payload_for("s5.code", "s5.code.ed1", "p1", actor=RV,
                                       verified_at=fx.REVIEW_STAMP, source_page="1")
        with self.assertRaises(RegistryError):
            reg.verify_parameter("s5.code", "s5.code.ed1", "p1", actor="[تست] شخص دیگر",
                                 verified_at=fx.REVIEW_STAMP, source_page="1",
                                 credential=(RV, fx.sign(RV, vtext)))


# ---------- pinning (G-14) ----------

class PinApprovalTest(unittest.TestCase):

    def test_pin_refused_without_an_approval(self):
        reg = _activated()
        policy = ProjectCodePolicy("S5P", "2030-06-01")
        with self.assertRaises(RegistryError):
            policy.pin(reg, "s5.code", "s5.code.ed1", actor="u")

    def test_pin_refused_for_an_approval_on_a_different_basis(self):
        reg = _activated()
        policy = ProjectCodePolicy("S5P", "2030-06-01")
        subject = unit_pin_subject(REGISTRY.identity())
        text = reg.approval_payload_for("s5.code", "s5.code.ed1", scope="pin", approver=AP,
                                        approved_at=fx.APPROVED_AT, reason="[تست]", date_basis="2030-07-01",
                                        subject=subject)
        aid = reg.approve("s5.code", "s5.code.ed1", scope="pin", approver=AP, signature=fx.sign(AP, text),
                          approved_at=fx.APPROVED_AT, reason="[تست]", date_basis="2030-07-01",
                          subject=subject).approval_id
        with self.assertRaises(RegistryError):
            policy.pin(reg, "s5.code", "s5.code.ed1", actor="u", approval_id=aid)

    def test_pin_refused_for_an_activation_approval(self):
        reg = _activated()
        policy = ProjectCodePolicy("S5P", "2030-06-01")
        with self.assertRaises(RegistryError):
            policy.pin(reg, "s5.code", "s5.code.ed1", actor="u",
                       approval_id=reg.activation_approval("s5.code", "s5.code.ed1"))

    def test_pin_refused_on_an_unattested_legacy_edition(self):
        reg = CodeRegistry()
        reg.add_family("s5.code", "IR", "[تست]", "[تست]")
        reg.add_edition("s5.code", "s5.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        reg.add_parameter("s5.code", "s5.code.ed1", ParameterRecord("p1", "[تست]", 1.0, "-"))
        reg.verify("s5.code", "s5.code.ed1", source=fx.OFFICIAL, actor="t")   # legacy bulk
        policy = ProjectCodePolicy("S5P", "2030-06-01")
        with self.assertRaises(RegistryError):
            policy.pin(reg, "s5.code", "s5.code.ed1", actor="u", approval_id="x")

    def test_pin_is_accepted_at_the_effective_from_boundary_and_refused_at_until(self):
        reg, policy = _pinned(basis="2030-03-01")
        self.assertEqual(policy.verify_pins(reg), [])
        reg2 = _activated(until="2031-01-01")
        with self.assertRaises(RegistryError):
            fx.pin(ProjectCodePolicy("S5P", "2031-01-01"), reg2, "s5.code", "s5.code.ed1", actor="u")

    def test_pin_records_the_pin_and_activation_approval_in_the_snapshot(self):
        reg, policy = _pinned()
        window = json.loads(policy.authoritative_snapshot(reg).pin_windows[0])
        self.assertEqual(window["pin_approval_id"], policy.pin_approvals["s5.code"])
        self.assertEqual(window["activation_approval_id"], reg.activation_approval("s5.code", "s5.code.ed1"))

    def test_snapshot_identity_changes_with_the_approval(self):
        reg, policy = _pinned()
        first = policy.authoritative_snapshot(reg).digest()
        _revoke(reg, policy.pin_approvals["s5.code"])
        fx.pin(policy, reg, "s5.code", "s5.code.ed1", actor="u", approved_at="2030-08-01T10:00:00+00:00")
        self.assertNotEqual(first, policy.authoritative_snapshot(reg).digest())


# ---------- typed overrides (G-22) ----------

def _override_for(reg, policy, value=2.5, approval_id=None, pid="p1", clause=None, unit="-"):
    param = reg.get_edition("s5.code", "s5.code.ed1").parameters[pid]
    rec = OverrideRecord(code_id="s5.code", edition_id="s5.code.ed1", parameter_id=pid,
                         clause_ref=clause or param.clause_ref, unit=unit, value=value,
                         reason="[تست] نیاز مالک", approval_id=approval_id or "pending")
    return rec


def _approve_override(reg, override, approver=AP, approved_at=fx.APPROVED_AT):
    text = reg.approval_payload_for("s5.code", "s5.code.ed1", scope="override", approver=approver,
                                    approved_at=approved_at, reason=override.reason, subject=override.subject())
    return reg.approve("s5.code", "s5.code.ed1", scope="override", approver=approver,
                       signature=fx.sign(approver, text), approved_at=approved_at, reason=override.reason,
                       subject=override.subject()).approval_id


class TypedOverrideTest(unittest.TestCase):

    def test_typed_override_is_recorded_and_changes_the_snapshot_identity(self):
        reg, policy = _pinned()
        base = policy.authoritative_snapshot(reg).digest()
        probe = _override_for(reg, policy)
        aid = _approve_override(reg, probe)
        override = dataclasses.replace(probe, approval_id=aid)
        snap = policy.authoritative_snapshot(reg, overrides=[override])
        self.assertEqual(len(snap.overrides), 1)
        self.assertEqual(json.loads(snap.overrides[0])["value"], 2.5)
        self.assertNotEqual(snap.digest(), base)

    def test_untyped_overrides_are_refused(self):
        reg, policy = _pinned()
        for bad in ([("p1", 2.5)], [{"p1": 2.5}], ["x"]):
            with self.subTest(override=repr(bad)):
                with self.assertRaises(RegistryError):
                    policy.authoritative_snapshot(reg, overrides=bad)

    def test_legacy_snapshot_refuses_any_override(self):
        reg, policy = _pinned()
        probe = _override_for(reg, policy)
        aid = _approve_override(reg, probe)
        with self.assertRaises(RegistryError):
            policy.snapshot(reg, engine_version="1", overrides=[dataclasses.replace(probe, approval_id=aid)])

    def test_override_requires_an_approval_bound_to_the_exact_subject(self):
        reg, policy = _pinned()
        probe = _override_for(reg, policy, value=2.5)
        aid = _approve_override(reg, probe)
        changed = dataclasses.replace(probe, approval_id=aid, value=9.0)
        with self.assertRaises(RegistryError):
            policy.authoritative_snapshot(reg, overrides=[changed])
        unapproved = dataclasses.replace(probe, approval_id="0" * 64)
        with self.assertRaises(RegistryError):
            policy.authoritative_snapshot(reg, overrides=[unapproved])

    def test_override_must_target_an_existing_parameter_with_matching_clause_and_unit(self):
        reg, policy = _pinned()
        probe = _override_for(reg, policy)
        aid = _approve_override(reg, probe)
        for bad in (dataclasses.replace(probe, approval_id=aid, parameter_id="ghost"),
                    dataclasses.replace(probe, approval_id=aid, clause_ref="[تست] بند دیگر"),
                    dataclasses.replace(probe, approval_id=aid, unit="mm")):
            with self.subTest(override=bad.parameter_id):
                with self.assertRaises(RegistryError):
                    policy.authoritative_snapshot(reg, overrides=[bad])

    def test_override_for_a_non_pinned_edition_is_refused(self):
        reg, policy = _pinned()
        probe = _override_for(reg, policy)
        aid = _approve_override(reg, probe)
        other = dataclasses.replace(probe, approval_id=aid, edition_id="s5.code.other")
        with self.assertRaises(RegistryError):
            policy.authoritative_snapshot(reg, overrides=[other])

    def test_revoked_override_approval_refuses_the_snapshot(self):
        reg, policy = _pinned()
        probe = _override_for(reg, policy)
        aid = _approve_override(reg, probe)
        _revoke(reg, aid)
        with self.assertRaises(RegistryError):
            policy.authoritative_snapshot(reg, overrides=[dataclasses.replace(probe, approval_id=aid)])

    def test_override_value_must_be_json_native_and_finite(self):
        for bad in (float("nan"), float("inf"), object(), {1: "non-string key"}, {"s": {1, 2}}):
            with self.subTest(value=repr(bad)[:30]):
                with self.assertRaises(ApprovalError):
                    OverrideRecord("c", "e", "p", "cl", "u", bad, "r", "a")

    def test_override_identity_fields_must_be_non_empty(self):
        with self.assertRaises(ApprovalError):
            OverrideRecord("", "e", "p", "cl", "u", 1, "r", "a")

    def test_snapshot_with_overrides_round_trips_and_keeps_its_identity(self):
        reg, policy = _pinned()
        probe = _override_for(reg, policy, value=[1, 2.5, "x"])
        aid = _approve_override(reg, probe)
        snap = policy.authoritative_snapshot(reg, overrides=[dataclasses.replace(probe, approval_id=aid)])
        restored = CodeSnapshot.from_dict(snap.as_dict())
        self.assertEqual(restored.digest(), snap.digest())
        self.assertEqual(restored.overrides, snap.overrides)

    def test_malformed_override_blocks_are_refused_on_load(self):
        reg, policy = _pinned()
        data = policy.authoritative_snapshot(reg).as_dict()
        data["overrides"] = [{"code_id": "c"}]
        with self.assertRaises(RegistryError):
            CodeSnapshot.from_dict(data)
        data["overrides"] = [("p1", 2.5)]
        with self.assertRaises(RegistryError):
            CodeSnapshot.from_dict(data)


# ---------- legacy records cannot bypass S5 ----------

class LegacyCannotBypassTest(unittest.TestCase):

    def test_legacy_bulk_declaration_cannot_activate_or_pin(self):
        reg = CodeRegistry()
        reg.add_family("s5.code", "IR", "[تست]", "[تست]")
        reg.add_edition("s5.code", "s5.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        reg.add_parameter("s5.code", "s5.code.ed1", ParameterRecord("p1", "[تست]", 1.0, "-"))
        reg.verify("s5.code", "s5.code.ed1", source=fx.OFFICIAL, actor="t")
        reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.PUBLISHED, actor="t")
        reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.ISSUED, actor="t")
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.EFFECTIVE, actor="t",
                                     approval_id="x")

    def test_verified_but_unauthenticated_edition_cannot_be_activated(self):
        reg = CodeRegistry()
        reg.add_family("s5.code", "IR", "[تست]", "[تست]")
        reg.add_edition("s5.code", "s5.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        reg.add_parameter("s5.code", "s5.code.ed1", ParameterRecord("p1", "[تست]", 1.0, "-"))
        fx.ensure_principals(reg)
        fx.authoritative_verify(reg, "s5.code", "s5.code.ed1", content=fx.CONTENT)   # S3 VERIFIED, no signatures
        self.assertEqual(reg.get_edition("s5.code", "s5.code.ed1").verification.value, "Verified")
        reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.PUBLISHED, actor="t")
        reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.ISSUED, actor="t")
        with self.assertRaises(ApprovalError):
            _approve_activation(reg)
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.EFFECTIVE, actor="t",
                                     approval_id="0" * 64)

    def test_registry_without_principals_cannot_attest_or_activate(self):
        reg = CodeRegistry()
        reg.add_family("s5.code", "IR", "[تست]", "[تست]")
        reg.add_edition("s5.code", "s5.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False)
        reg.add_parameter("s5.code", "s5.code.ed1", ParameterRecord("p1", "[تست]", 1.0, "-"))
        with self.assertRaises(RegistryError):
            reg.attest_source("s5.code", "s5.code.ed1", store=fx.STORE, source=fx.OFFICIAL, actor="t")
        with self.assertRaises(InvalidTransition):
            reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.EFFECTIVE, actor="t",
                                     approval_id="0" * 64)


# ---------- audit history and rollback ----------

class AuditHistoryTest(unittest.TestCase):

    def test_approval_revocation_and_activation_are_logged_with_evidence(self):
        reg = _activated()
        aid = reg.activation_approval("s5.code", "s5.code.ed1")
        kinds = [e["event"] for e in reg.events()]
        self.assertIn("approval", kinds)
        self.assertIn("lifecycle", kinds)
        approval_event = [e for e in reg.events() if e["event"] == "approval"][-1]
        self.assertEqual((approval_event["approver"], approval_event["approval_id"]), (AP, aid))
        _revoke(reg, aid)
        self.assertIn("revocation", [e["event"] for e in reg.events()])

    def test_rollback_restores_activation_state_but_keeps_approval_history(self):
        reg = _issued_pending()
        reg.checkpoint("before")
        aid = _approve_activation(reg).approval_id
        reg.transition_lifecycle("s5.code", "s5.code.ed1", LifecycleStatus.EFFECTIVE, actor="u",
                                 approval_id=aid)
        self.assertEqual(reg.activation_approval("s5.code", "s5.code.ed1"), aid)
        reg.rollback("before", actor="u", reason="[تست]")
        self.assertIsNone(reg.activation_approval("s5.code", "s5.code.ed1"))
        self.assertIn(aid, [r.approval_id for r in reg.approvals()])


if __name__ == "__main__":
    unittest.main()
