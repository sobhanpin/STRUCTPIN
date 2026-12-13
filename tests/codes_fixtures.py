"""Shared fixtures for the code-system tests (not a test module; discovery ignores it).

The authoritative workflow needs real content whose SHA-256 equals the declared source hash,
an attested source, and one per-parameter review for every parameter. From S5 on, activation
and pinning also need authenticated principals and signed approvals. The keys below are
synthetic test keys held only by this fixture module. Every value is labelled "[تست]".
"""

import atexit
import hashlib
import shutil
import tempfile

from structpin.codes import LifecycleStatus, PrincipalRegistry, SourceRef, SourceStore, sign_payload
from structpin.codes.authorities import AuthorityTrustStore
from structpin.codes.project import unit_pin_subject
from structpin.units import REGISTRY

TEST_AUTHORITY = "[تست] مرجع رسمی ساختگی"
TEST_AUTHORITIES = (TEST_AUTHORITY,)
CONTENT = b"[synthetic] fixture official text, revision one\n"
CONTENT_ALT = b"[synthetic] fixture official text, amendment\n"
HASH_SRC = hashlib.sha256(CONTENT).hexdigest()
HASH_ALT = hashlib.sha256(CONTENT_ALT).hexdigest()
CONTENT_BY_HASH = {HASH_SRC: CONTENT, HASH_ALT: CONTENT_ALT}
REVIEW_STAMP = "2030-05-01T10:00:00+00:00"
APPROVED_AT = "2030-06-01T10:00:00+00:00"

REVIEWER_ID = "[تست] بازبین"
REVIEWER_B_ID = "[تست] بازبین دوم"
APPROVER_ID = "[تست] تأییدکننده"
APPROVER_B_ID = "[تست] تأییدکننده دوم"
ACQUIRER_ID = "[تست] دریافت‌کننده"
_KEYS = {
    REVIEWER_ID: b"r" * 32,
    REVIEWER_B_ID: b"s" * 32,
    APPROVER_ID: b"a" * 32,
    APPROVER_B_ID: b"t" * 32,
    ACQUIRER_ID: b"q" * 32,
}
# مرجع‌های ساختگی فقط برای آزمون؛ هیچ نام رسمی واقعی نیست.
TEST_AUTHORITIES_APPROVED = (TEST_AUTHORITY, "[تست] مرجع")

_ROOT = tempfile.mkdtemp(prefix="structpin-codes-tests-")
atexit.register(shutil.rmtree, _ROOT, True)
STORE = SourceStore(tempfile.mkdtemp(prefix="store-", dir=_ROOT))
STORE.put(CONTENT)
STORE.put(CONTENT_ALT)

OFFICIAL = SourceRef(
    authority=TEST_AUTHORITY,
    title="[تست] سند ساختگی",
    authority_kind="official",
    notification_no="T-1",
    notification_date="2030-02-01",  # = تاریخ ابلاغ مشترک فیکسچرها؛ قاعدهٔ G-15 (ابلاغیه = ابلاغ)
    url="https://example.invalid/fixture",
    file_sha256=HASH_SRC,
)


def test_principals():
    """Fresh principal registry with the synthetic test identities."""
    principals = PrincipalRegistry()
    principals.add(REVIEWER_ID, ("reviewer",), _KEYS[REVIEWER_ID])
    principals.add(REVIEWER_B_ID, ("reviewer",), _KEYS[REVIEWER_B_ID])
    principals.add(APPROVER_ID, ("approver",), _KEYS[APPROVER_ID])
    principals.add(APPROVER_B_ID, ("approver",), _KEYS[APPROVER_B_ID])
    principals.add(ACQUIRER_ID, ("acquirer",), _KEYS[ACQUIRER_ID])
    return principals


def test_authorities(principals):
    """Governed authority store with the synthetic test authorities approved by the test approver."""
    store = AuthorityTrustStore(principals)
    for name in TEST_AUTHORITIES_APPROVED:
        text = store.payload_for("add", name, approver=APPROVER_ID, approved_at=APPROVED_AT,
                                 reason="[تست] تأیید مرجع ساختگی")
        store.approve(name, approver=APPROVER_ID, signature=sign(APPROVER_ID, text),
                      approved_at=APPROVED_AT, reason="[تست] تأیید مرجع ساختگی")
    return store


def ensure_principals(reg):
    """Attach test principals and the test authority store when the registry has none."""
    if reg.principals is None:
        reg.principals = test_principals()
    if reg.authorities is None:
        reg.authorities = test_authorities(reg.principals)


def acquire(reg, store, content, url):
    """Store the content and record its signed acquisition provenance once per (hash, url)."""
    digest = store.put(content)
    if store.get_provenance(digest, url) is None:
        acquired_at = REVIEW_STAMP
        payload = reg.acquisition_payload_for(digest, url, acquired_by=ACQUIRER_ID,
                                              method="owner_supplied", acquired_at=acquired_at)
        reg.record_acquisition(store, file_sha256=digest, source_url=url, acquired_by=ACQUIRER_ID,
                               method="owner_supplied", acquired_at=acquired_at,
                               signature=sign(ACQUIRER_ID, payload))
    return digest


def sign(principal_id, text):
    return sign_payload(_KEYS[principal_id], text)


def content_for(file_sha256):
    """Fixture content whose hash is the given declared source hash."""
    if file_sha256 not in CONTENT_BY_HASH:
        raise AssertionError(f"no fixture content for declared hash {file_sha256[:8]}")
    return CONTENT_BY_HASH[file_sha256]


def authoritative_verify(reg, code_id, edition_id, *, actor="tester", content=None,
                         stamp=REVIEW_STAMP, authenticated=False, reviewer=REVIEWER_ID):
    """Acquire with provenance, attest against the governed authority store, then review each parameter.

    ``authenticated=True`` signs the attestation, every review and the metadata binding with the
    synthetic reviewer key. Without it the records are unauthenticated: S3 status VERIFIED, but not
    trusted for pins or activation. ``content`` must hash to the edition's declared source hash.
    """
    ensure_principals(reg)
    ed = reg.get_edition(code_id, edition_id)
    body = content_for(ed.source.file_sha256) if content is None else content
    if hashlib.sha256(body).hexdigest() != ed.source.file_sha256:
        raise AssertionError("fixture content does not match the declared source hash")
    acquire(reg, STORE, body, ed.source.url)
    if authenticated:
        actor = reviewer
        text = reg.attestation_payload_for(code_id, edition_id, ed.source, actor=actor)
        reg.attest_source(code_id, edition_id, store=STORE, source=ed.source, actor=actor,
                          credential=(actor, sign(actor, text)), attested_at=stamp)
        text = reg.metadata_binding_payload_for(code_id, edition_id, actor=actor, bound_at=stamp)
        reg.bind_source_metadata(code_id, edition_id, actor=actor, credential=(actor, sign(actor, text)),
                                 bound_at=stamp)
        for pid in list(ed.parameters):
            text = reg.review_payload_for(code_id, edition_id, pid, actor=actor, verified_at=stamp,
                                          source_page="1")
            reg.verify_parameter(code_id, edition_id, pid, actor=actor, verified_at=stamp,
                                 source_page="1", credential=(actor, sign(actor, text)))
    else:
        reg.attest_source(code_id, edition_id, store=STORE, source=ed.source, actor=actor, attested_at=stamp)
        for pid in list(ed.parameters):
            reg.verify_parameter(code_id, edition_id, pid, actor=actor, verified_at=stamp,
                                 source_page="1")
    return reg.get_edition(code_id, edition_id)


def approve_activation(reg, code_id, edition_id, *, approver=APPROVER_ID, approved_at=APPROVED_AT,
                       reason="[تست] تأیید فعال‌سازی"):
    text = reg.approval_payload_for(code_id, edition_id, scope="activation", approver=approver,
                                    approved_at=approved_at, reason=reason)
    return reg.approve(code_id, edition_id, scope="activation", approver=approver,
                       signature=sign(approver, text), approved_at=approved_at,
                       reason=reason).approval_id


def finish_activation(reg, code_id, edition_id, *, actor="tester", approver=APPROVER_ID):
    """Lifecycle to Issued, signed activation approval, then Effective (edition already reviewed)."""
    for target in (LifecycleStatus.PUBLISHED, LifecycleStatus.ISSUED):
        reg.transition_lifecycle(code_id, edition_id, target, actor=actor)
    approval_id = approve_activation(reg, code_id, edition_id, approver=approver)
    reg.transition_lifecycle(code_id, edition_id, LifecycleStatus.EFFECTIVE, actor=actor,
                             approval_id=approval_id)


def activate(reg, code_id, edition_id, *, actor="tester", content=None, approver=APPROVER_ID):
    """Authenticated verification, lifecycle to Issued, signed activation approval, Effective."""
    ensure_principals(reg)
    authoritative_verify(reg, code_id, edition_id, actor=actor, content=content, authenticated=True)
    finish_activation(reg, code_id, edition_id, actor=actor, approver=approver)


def pin(policy, reg, code_id, edition_id, *, actor="u", user_confirmed=True, approver=APPROVER_ID,
        approved_at=APPROVED_AT, reason="[تست] تأیید pin"):
    """Issue a signed pin approval for the policy's basis, then pin with it."""
    ensure_principals(reg)
    subject = unit_pin_subject(REGISTRY.identity())
    text = reg.approval_payload_for(code_id, edition_id, scope="pin", approver=approver,
                                    approved_at=approved_at, reason=reason,
                                    date_basis=policy.date_basis, subject=subject)
    approval_id = reg.approve(code_id, edition_id, scope="pin", approver=approver,
                              signature=sign(approver, text), approved_at=approved_at, reason=reason,
                              date_basis=policy.date_basis, subject=subject).approval_id
    return policy.pin(reg, code_id, edition_id, actor=actor, user_confirmed=user_confirmed,
                      approval_id=approval_id)
