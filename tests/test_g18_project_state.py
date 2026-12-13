"""G-18 tests: durable checkpoints bound to project and pin state, safe rollback, audit history.

Every test runs the real store against files on disk. Restart is simulated by a new store object on
the same root. Synthetic ("[تست]") fixtures only.
"""

import copy
import dataclasses
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import codes_fixtures as fx
from structpin.codes import CodeRegistry, ParameterRecord, ProjectCodePolicy, RegistryError
from structpin.codes.edition_package import (
    commit_staged, export_edition_package, serialise_package, stage_edition_package,
)
from structpin.codes.persistence import export_document, load_registry
from structpin.codes.project import policy_state, policy_state_digest, policy_from_state, POLICY_FIELDS_V2
from structpin.codes.project_state import ProjectStateError, ProjectStateStore
from structpin.codes.records import sha256_text, strict_json
from structpin.codes.source_store import SourceStore

ROOT_CODES = ("g18.a", "g18.b")
PROJECT = "P18"


def _world(*, project=PROJECT):
    reg = CodeRegistry()
    fx.ensure_principals(reg)
    for code in ROOT_CODES:
        reg.add_family(code, "IR", "[تست]", "[تست]")
        reg.add_edition(code, code + ".ed1", "[تست] ویرایش", "edition", issued_date="2030-02-01",
                        effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                        methods=("[تست] روش",), clauses=("[تست] بند",))
        reg.add_parameter(code, code + ".ed1", ParameterRecord("Fy", "[تست] بند", 2.0, "-"))
        fx.activate(reg, code, code + ".ed1")
    policy = ProjectCodePolicy(project, "2030-06-01")
    for code in ROOT_CODES:
        fx.pin(policy, reg, code, code + ".ed1", actor="u")
    return reg, policy


def _revoke_approval(reg, approval_id, at="2030-07-01T10:00:00+00:00"):
    text = reg.revocation_payload_for(approval_id, approver=fx.APPROVER_ID, revoked_at=at, reason="[تست] لغو")
    reg.revoke_approval(approval_id, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                        revoked_at=at, reason="[تست] لغو")


def _revoke_authority(reg, name=None):
    name = name or fx.TEST_AUTHORITY
    text = reg.authorities.payload_for("revoke", name, approver=fx.APPROVER_ID,
                                       approved_at=fx.APPROVED_AT, reason="[تست] لغو")
    reg.authorities.revoke(name, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                           revoked_at=fx.APPROVED_AT, reason="[تست] لغو")


class _Base(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="g18-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "store"
        self.reg, self.policy = _world()
        self.store = ProjectStateStore(self.root)
        self.store.save_live(self.reg, self.policy)
        self.store.create_checkpoint("before", self.reg, self.policy, actor="u", reason="[تست] نقطه")

    def _checkpoint_file(self, name="before"):
        return self.root / "checkpoints" / f"{name}.json"

    def _rewrite_checkpoint(self, mutate, recompute=True):
        path = self._checkpoint_file()
        doc = json.loads(path.read_text(encoding="utf-8"))
        mutate(doc)
        if recompute:
            doc["document_sha256"] = sha256_text(strict_json({k: v for k, v in doc.items()
                                                             if k != "document_sha256"}))
        path.write_text(strict_json(doc), encoding="utf-8")

    def _restart(self):
        return ProjectStateStore(self.root)

    def _change_pin(self):
        fx.pin(self.policy, self.reg, "g18.a", "g18.a.ed1", actor="u", approved_at="2030-08-01T10:00:00+00:00")


# ---------- restart and exact restore ----------

class RestartAndRestoreTest(_Base):

    def test_checkpoint_survives_restart_and_restores(self):
        self._change_pin()
        r, p = self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                           actor="u", reason="[تست] بازگشت")
        self.assertEqual(p.pins, {c: c + ".ed1" for c in ROOT_CODES})

    def test_all_eight_policy_fields_are_restored_exactly(self):
        before = policy_state(self.policy)
        self._change_pin()
        self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                    actor="u", reason="[تست]")
        self.assertEqual(policy_state(self.policy), before)
        # قالب جاری: هشت فیلد پیشین به‌علاوهٔ دو فیلد هویت واحد (Task 8). قالب قدیمی هشت فیلد دارد؛ آزمون جداگانه.
        self.assertEqual(sorted(before), sorted(POLICY_FIELDS_V2))

    def test_registry_state_is_restored_exactly(self):
        digest = self.reg.state_digest()
        self._change_pin()
        self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                    actor="u", reason="[تست]")
        self.assertEqual(self.reg.state_digest(), digest)

    def test_restored_pins_verify_against_the_restored_registry(self):
        self._change_pin()
        self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                    actor="u", reason="[تست]")
        self.assertEqual(self.policy.verify_pins(self.reg), [])

    def test_live_state_round_trips_across_restart(self):
        r, p = self._restart().load_live(principals=self.reg.principals, project_id=PROJECT)
        self.assertEqual(r.state_digest(), self.reg.state_digest())
        self.assertEqual(policy_state(p), policy_state(self.policy))

    def test_live_state_for_another_project_is_refused(self):
        with self.assertRaisesRegex(ProjectStateError, "پروژهٔ دیگری"):
            self._restart().load_live(principals=self.reg.principals, project_id="OTHER")

    def test_restore_is_deterministic_after_restart(self):
        self._change_pin()
        a, pa = self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                            actor="u", reason="[تست]")
        digest_a = (a.state_digest(), policy_state_digest(pa))
        reg2, pol2 = _world()
        self._change_pin_on(reg2, pol2)
        b, pb = self._restart().rollback_to("before", live_registry=reg2, live_policy=pol2,
                                            actor="u", reason="[تست]")
        self.assertEqual(digest_a, (b.state_digest(), policy_state_digest(pb)))

    def _change_pin_on(self, reg, pol):
        fx.pin(pol, reg, "g18.a", "g18.a.ed1", actor="u", approved_at="2030-08-01T10:00:00+00:00")


# ---------- binding: project, pin state, and copies ----------

class BindingTest(_Base):

    def test_foreign_project_checkpoint_is_refused(self):
        other_reg, other_pol = _world(project="OTHER")
        with self.assertRaisesRegex(ProjectStateError, "پروژهٔ دیگری"):
            self._restart().rollback_to("before", live_registry=other_reg, live_policy=other_pol,
                                        actor="u", reason="[تست]")

    def test_checkpoint_copied_into_another_store_is_refused(self):
        other_root = self.tmp / "other"
        other = ProjectStateStore(other_root)
        shutil.copy(self._checkpoint_file(), other.checkpoint_dir / "before.json")
        with self.assertRaisesRegex(ProjectStateError, "ثبت نشده"):
            other.rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                              actor="u", reason="[تست]")

    def test_checkpoint_renamed_to_another_name_is_refused(self):
        shutil.copy(self._checkpoint_file(), self._checkpoint_file("renamed"))
        with self.assertRaisesRegex(ProjectStateError, "نام داخل سند"):
            self._restart().rollback_to("renamed", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")

    def test_checkpoint_name_must_be_a_safe_identifier(self):
        for bad in ("../escape", "has space", "", "x" * 65):
            with self.subTest(name=bad):
                with self.assertRaises(ProjectStateError):
                    self.store.create_checkpoint(bad, self.reg, self.policy, actor="u", reason="[تست]")

    def test_existing_checkpoint_name_is_not_overwritten(self):
        with self.assertRaisesRegex(ProjectStateError, "از پیش وجود دارد"):
            self.store.create_checkpoint("before", self.reg, self.policy, actor="u", reason="[تست]")

    def test_checkpoint_from_another_pin_state_is_not_applied_to_a_different_policy_identity(self):
        other_reg, other_pol = _world()
        other_pol.pins["g18.a"] = "g18.a.ed1"
        other_pol.project_id = "PX"
        with self.assertRaises(ProjectStateError):
            self._restart().rollback_to("before", live_registry=other_reg, live_policy=other_pol,
                                        actor="u", reason="[تست]")


# ---------- revocation and pin validity ----------

class RevocationAndStalePinTest(_Base):

    def test_revocation_after_the_checkpoint_cannot_be_undone_by_rollback(self):
        _revoke_approval(self.reg, self.policy.pin_approvals["g18.b"])
        with self.assertRaisesRegex(ProjectStateError, "لغو"):
            self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")

    def test_refused_rollback_writes_nothing_and_is_audited(self):
        _revoke_approval(self.reg, self.policy.pin_approvals["g18.b"])
        digest = policy_state_digest(self.policy)
        store = self._restart()
        with self.assertRaises(ProjectStateError):
            store.rollback_to("before", live_registry=self.reg, live_policy=self.policy, actor="u", reason="[تست]")
        self.assertEqual(policy_state_digest(self.policy), digest)
        self.assertEqual(store.audit_history()[-1]["kind"], "checkpoint_rejected")

    def test_checkpoint_taken_after_a_revocation_restores_the_revocation(self):
        _revoke_approval(self.reg, self.policy.pin_approvals["g18.b"])
        self.store.create_checkpoint("after_revoke", self.reg, self.policy, actor="u", reason="[تست]")
        with self.assertRaisesRegex(ProjectStateError, "معتبر نیستند"):
            self._restart().rollback_to("after_revoke", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")

    def test_authority_revoked_after_the_checkpoint_refuses_the_restored_pins(self):
        _revoke_authority(self.reg)
        with self.assertRaisesRegex(ProjectStateError, "معتبر نیستند"):
            self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")

    def test_authority_history_is_never_rolled_back(self):
        _revoke_authority(self.reg)
        before = self.reg.authorities.version
        with self.assertRaises(ProjectStateError):
            self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")
        self.assertEqual(self.reg.authorities.version, before)
        self.assertFalse(self.reg.authorities.is_authorized(fx.TEST_AUTHORITY))

    def test_rollback_of_a_pin_created_after_the_checkpoint_removes_it(self):
        reg, pol = self.reg, self.policy
        self.store.create_checkpoint("base", reg, pol, actor="u", reason="[تست]")
        pol.pins.pop("g18.b")
        pol.pin_approvals.pop("g18.b")
        pol.pin_hashes.pop("g18.b")
        pol.pin_edition_hashes.pop("g18.b")
        pol.pin_bases.pop("g18.b")
        self.store.rollback_to("base", live_registry=reg, live_policy=pol, actor="u", reason="[تست]")
        self.assertIn("g18.b", pol.pins)


# ---------- corruption, tampering, and forgery ----------

class CorruptionTest(_Base):

    def test_truncated_checkpoint_is_refused_and_live_state_is_untouched(self):
        self._checkpoint_file().write_text('{"format": "structpin-pro', encoding="utf-8")
        digest = policy_state_digest(self.policy)
        with self.assertRaisesRegex(ProjectStateError, "خوانا نیست"):
            self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")
        self.assertEqual(policy_state_digest(self.policy), digest)

    def test_edited_checkpoint_without_recomputing_the_digest_is_refused(self):
        self._rewrite_checkpoint(lambda d: d["policy_state"].__setitem__("date_basis", "2031-01-01"),
                                 recompute=False)
        with self.assertRaisesRegex(ProjectStateError, "digest سند"):
            self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")

    def test_forged_checkpoint_with_a_recomputed_digest_is_refused_by_the_audit_log(self):
        self._rewrite_checkpoint(lambda d: d["policy_state"]["pins"].__setitem__("g18.a", "g18.b.ed1"))
        with self.assertRaisesRegex(ProjectStateError, "ثبت نشده"):
            self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")

    def test_forged_pin_state_with_a_matching_policy_digest_is_still_refused(self):
        def forge(d):
            d["policy_state"]["pins"]["g18.a"] = "g18.a.ed2"
            d["pin_state_digest"] = sha256_text(strict_json(d["policy_state"]))
        self._rewrite_checkpoint(forge)
        with self.assertRaises(ProjectStateError):
            self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")

    def test_tampered_embedded_registry_is_refused(self):
        def forge(d):
            d["registry_document"]["families"][0]["editions"][0]["label"] = "[تست] دست‌کاری"
            d["registry_document"]["document_sha256"] = sha256_text(strict_json({
                k: v for k, v in d["registry_document"].items() if k != "document_sha256"}))
        self._rewrite_checkpoint(forge)
        with self.assertRaises(RegistryError):
            self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")

    def test_altered_audit_log_breaks_the_chain(self):
        audit = self.root / "audit.json"
        doc = json.loads(audit.read_text(encoding="utf-8"))
        doc["entries"][0]["actor"] = "[تست] دیگر"
        audit.write_text(strict_json(doc), encoding="utf-8")
        with self.assertRaisesRegex(ProjectStateError, "زنجیرهٔ حسابرسی"):
            self._restart().audit_history()


# ---------- interrupted writes and recovery ----------

class InterruptedWriteTest(_Base):

    def test_leftover_temporary_file_is_removed_on_open_and_ignored(self):
        leftover = self.root / ".tmp-crash.json"
        leftover.write_text("partial", encoding="utf-8")
        self._restart()
        self.assertFalse(leftover.exists())

    def test_checkpoint_whose_audit_write_failed_is_not_restorable(self):
        other = ProjectStateStore(self.root)
        with mock.patch.object(ProjectStateStore, "_append_audit", side_effect=OSError("[تست] قطع برق")):
            with self.assertRaises(OSError):
                other.create_checkpoint("crashed", self.reg, self.policy, actor="u", reason="[تست]")
        self.assertTrue(self._checkpoint_file("crashed").exists())
        with self.assertRaisesRegex(ProjectStateError, "ثبت نشده"):
            self._restart().rollback_to("crashed", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")

    def test_missing_checkpoint_is_refused(self):
        with self.assertRaisesRegex(ProjectStateError, "وجود ندارد"):
            self._restart().rollback_to("never", live_registry=self.reg, live_policy=self.policy,
                                        actor="u", reason="[تست]")

    def test_crash_during_live_write_leaves_the_previous_live_state_readable(self):
        self._change_pin()
        store = self._restart()
        with mock.patch("structpin.codes.project_state.ProjectStateStore._atomic_write",
                        side_effect=[None, OSError("[تست] قطع")]):
            with self.assertRaises(OSError):
                store.rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                  actor="u", reason="[تست]")
        self.assertEqual(self._restart().load_live(principals=self.reg.principals,
                                                   project_id=PROJECT)[1].pins["g18.a"], "g18.a.ed1")


# ---------- repeated restore, idempotency, history ----------

class IdempotencyAndHistoryTest(_Base):

    def test_repeated_rollback_is_idempotent_in_state(self):
        self._change_pin()
        store = self._restart()
        store.rollback_to("before", live_registry=self.reg, live_policy=self.policy, actor="u", reason="[تست]")
        first = (self.reg.state_digest(), policy_state_digest(self.policy))
        store.rollback_to("before", live_registry=self.reg, live_policy=self.policy, actor="u", reason="[تست]")
        self.assertEqual(first, (self.reg.state_digest(), policy_state_digest(self.policy)))

    def test_every_action_is_recorded_in_the_audit_history(self):
        self._change_pin()
        store = self._restart()
        store.rollback_to("before", live_registry=self.reg, live_policy=self.policy, actor="u", reason="[تست]")
        kinds = [e["kind"] for e in store.audit_history()]
        self.assertEqual(kinds, ["checkpoint_created", "rollback_started", "rollback_completed"])
        self.assertEqual(store.audit_history()[-1]["actor"], "u")

    def test_refusal_is_recorded_with_its_reason(self):
        _revoke_approval(self.reg, self.policy.pin_approvals["g18.b"])
        store = self._restart()
        with self.assertRaises(ProjectStateError):
            store.rollback_to("before", live_registry=self.reg, live_policy=self.policy, actor="u", reason="[تست]")
        rejected = [e for e in store.audit_history() if e["kind"] == "checkpoint_rejected"]
        self.assertEqual(len(rejected), 1)
        self.assertIn("لغو", rejected[0]["reason"])

    def test_rollback_never_deletes_approval_history(self):
        approvals_before = sorted(r.approval_id for r in self.reg.approvals())
        self._change_pin()
        self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                    actor="u", reason="[تست]")
        self.assertTrue(set(approvals_before) <= {r.approval_id for r in self.reg.approvals()})

    def test_historical_snapshot_digest_is_not_changed_by_rollback(self):
        snapshot = self.policy.authoritative_snapshot(self.reg)
        digest = snapshot.digest()
        self._change_pin()
        self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                    actor="u", reason="[تست]")
        self.assertEqual(snapshot.digest(), digest)


# ---------- G-19 and S7 compatibility; no trust escalation ----------

class CompatibilityAndTrustTest(_Base):

    def test_restored_registry_is_a_valid_g19_document(self):
        self._change_pin()
        self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                    actor="u", reason="[تست]")
        path = self.tmp / "g19.json"
        path.write_text(strict_json(export_document(self.reg)), encoding="utf-8")
        loaded = load_registry(path, principals=self.reg.principals)
        self.assertEqual(loaded.state_digest(), self.reg.state_digest())

    def test_restored_editions_can_still_be_packaged_and_imported_under_s7(self):
        self._change_pin()
        self._restart().rollback_to("before", live_registry=self.reg, live_policy=self.policy,
                                    actor="u", reason="[تست]")
        text = serialise_package(export_edition_package(self.reg, "g18.a", "g18.a.ed1", store=fx.STORE))
        dst = CodeRegistry(principals=self.reg.principals, authorities=self.reg.authorities)
        staged = stage_edition_package(dst, text, principals=self.reg.principals,
                                       authorities=self.reg.authorities, store=SourceStore(self.tmp / "d"))
        commit_staged(dst, staged, actor="importer", reason="[تست]", store=SourceStore(self.tmp / "d"))
        self.assertIsNotNone(dst.get_edition("g18.a", "g18.a.ed1"))

    def test_checkpoint_cannot_escalate_trust_of_an_unattested_edition(self):
        """A checkpoint taken before attestation must not make the edition trusted on restore."""
        reg, pol = _world()
        bare = CodeRegistry()
        fx.ensure_principals(bare)
        bare.add_family("g18.c", "IR", "[تست]", "[تست]")
        bare.add_edition("g18.c", "g18.c.ed1", "[تست]", "edition", issued_date="2030-02-01",
                         effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False,
                         methods=("[تست] روش",), clauses=("[تست] بند",))
        bare.add_parameter("g18.c", "g18.c.ed1", ParameterRecord("Fy", "[تست] بند", 2.0, "-"))
        bare_pol = ProjectCodePolicy("P18B", "2030-06-01")
        store = ProjectStateStore(self.tmp / "b")
        store.save_live(bare, bare_pol)
        store.create_checkpoint("draft", bare, bare_pol, actor="u", reason="[تست]")
        r, p = store.rollback_to("draft", live_registry=bare, live_policy=bare_pol, actor="u", reason="[تست]")
        self.assertNotEqual(r.get_edition("g18.c", "g18.c.ed1").verification.value, "Verified")
        self.assertEqual(p.pins, {})

    def test_policy_pin_state_is_round_trippable_through_the_codec(self):
        restored = policy_from_state(copy.deepcopy(policy_state(self.policy)))
        self.assertEqual(policy_state(restored), policy_state(self.policy))
        self.assertEqual(policy_state_digest(restored), policy_state_digest(self.policy))

    def test_policy_codec_refuses_missing_or_extra_fields(self):
        state = policy_state(self.policy)
        del state["history"]
        with self.assertRaises(RegistryError):
            policy_from_state(state)
        state = policy_state(self.policy)
        state["unexpected"] = 1
        with self.assertRaises(RegistryError):
            policy_from_state(state)


# ---------- the registry-level coupling (in-memory, same process) ----------

class RegistryCouplingTest(unittest.TestCase):

    def setUp(self):
        self.reg, self.policy = _world()

    def test_registry_rollback_with_a_pinned_checkpoint_needs_the_policy(self):
        self.reg.checkpoint("p", policy=self.policy)
        with self.assertRaisesRegex(RegistryError, "policy"):
            self.reg.rollback("p", actor="u", reason="[تست]")

    def test_registry_rollback_restores_the_coupled_pin_state(self):
        self.reg.checkpoint("p", policy=self.policy)
        before = policy_state(self.policy)
        fx.pin(self.policy, self.reg, "g18.a", "g18.a.ed1", actor="u", approved_at="2030-08-01T10:00:00+00:00")
        self.reg.rollback("p", actor="u", reason="[تست]", policy=self.policy)
        self.assertEqual(policy_state(self.policy), before)

    def test_registry_rollback_refuses_a_foreign_project_policy(self):
        self.reg.checkpoint("p", policy=self.policy)
        other = ProjectCodePolicy("OTHER", "2030-06-01")
        with self.assertRaisesRegex(RegistryError, "پروژهٔ دیگری"):
            self.reg.rollback("p", actor="u", reason="[تست]", policy=other)

    def test_registry_rollback_refuses_restored_pins_that_are_no_longer_valid(self):
        self.reg.checkpoint("p", policy=self.policy)
        text = self.reg.authorities.payload_for("revoke", fx.TEST_AUTHORITY, approver=fx.APPROVER_ID,
                                                approved_at=fx.APPROVED_AT, reason="[تست] لغو")
        self.reg.authorities.revoke(fx.TEST_AUTHORITY, approver=fx.APPROVER_ID,
                                    signature=fx.sign(fx.APPROVER_ID, text),
                                    revoked_at=fx.APPROVED_AT, reason="[تست] لغو")
        families_before = self.reg.state_digest()
        policy_before = policy_state(self.policy)
        with self.assertRaisesRegex(RegistryError, "معتبر نیستند"):
            self.reg.rollback("p", actor="u", reason="[تست]", policy=self.policy)
        self.assertEqual(self.reg.state_digest(), families_before)
        self.assertEqual(policy_state(self.policy), policy_before)

    def test_registry_rollback_never_restores_a_revoked_approval(self):
        self.reg.checkpoint("p", policy=self.policy)
        aid = self.policy.pin_approvals["g18.b"]
        text = self.reg.revocation_payload_for(aid, approver=fx.APPROVER_ID,
                                               revoked_at="2030-07-01T10:00:00+00:00", reason="[تست] لغو")
        self.reg.revoke_approval(aid, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                                 revoked_at="2030-07-01T10:00:00+00:00", reason="[تست] لغو")
        with self.assertRaisesRegex(RegistryError, "لغو"):
            self.reg.rollback("p", actor="u", reason="[تست]", policy=self.policy)
        with self.assertRaisesRegex(RegistryError, "لغو"):
            self.reg.rollback("p", actor="u", reason="[تست]")
        self.assertTrue(self.reg.get_approval(aid).revoked_at)

    def test_checkpoint_names_are_never_overwritten_in_memory(self):
        self.reg.checkpoint("p")
        with self.assertRaisesRegex(RegistryError, "از پیش وجود دارد"):
            self.reg.checkpoint("p")

    def test_unpinned_checkpoint_cannot_be_applied_with_a_policy(self):
        self.reg.checkpoint("bare")
        with self.assertRaisesRegex(RegistryError, "بدون pin"):
            self.reg.rollback("bare", actor="u", reason="[تست]", policy=self.policy)


if __name__ == "__main__":
    unittest.main()
