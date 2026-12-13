"""G-19 tests: durable, verified storage of the code registry.

Tamper tests recompute the outer document digest after every edit, so each one proves that an
inner check (event chain, signature, state digest, or history replay) is what refuses the document.
All data is synthetic ("[تست]"). Keys exist only in the synthetic fixtures.
"""

import copy
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import codes_fixtures as fx
from structpin.codes import CodeRegistry, ParameterRecord, ProjectCodePolicy
from structpin.codes.approvals import ApprovalError, PrincipalRegistry
from structpin.codes.authorities import AuthorityTrustStore
from structpin.codes.errors import RegistryError
from structpin.codes.persistence import (
    FORMAT_VERSION, _document_digest, export_document, load_registry, save_registry,
)
from structpin.codes.records import sha256_text, strict_json

METHOD = "[تست] روش"


def _activated_registry(with_binding=True):
    reg = CodeRegistry()
    fx.ensure_principals(reg)
    reg.add_family("s6.code", "IR", "[تست]", "[تست]")
    reg.add_edition("s6.code", "s6.code.ed1", "[تست]", "edition", issued_date="2030-02-01",
                    effective_from="2030-03-01", source=fx.OFFICIAL, is_test_data=False, methods=(METHOD,))
    reg.add_parameter("s6.code", "s6.code.ed1", ParameterRecord("p1", "[تست] بند", [1, 2.5, "x"], "-"))
    reg.add_parameter("s6.code", "s6.code.ed1", ParameterRecord("p2", "[تست] بند دو", 3.0, "mm"))
    fx.activate(reg, "s6.code", "s6.code.ed1")
    return reg


class _Base(unittest.TestCase):

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="g19-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = self.dir / "registry.json"

    def _doc(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write_recomputed(self, doc):
        """Write a document whose OUTER digest is valid again, so only inner checks can refuse it."""
        doc["document_sha256"] = _document_digest(doc)
        self.path.write_text(strict_json(doc), encoding="utf-8")


class RoundTripTest(_Base):

    def test_round_trip_reproduces_the_state_digest_exactly(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        loaded = load_registry(self.path, principals=reg.principals)
        self.assertEqual(loaded.state_digest(), reg.state_digest())

    def test_round_trip_preserves_events_in_order(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        self.assertEqual(load_registry(self.path, principals=reg.principals).events(), reg.events())

    def test_round_trip_preserves_authority_history_and_approvals(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        loaded = load_registry(self.path, principals=reg.principals)
        self.assertEqual(loaded.authorities.history(), reg.authorities.history())
        self.assertEqual(sorted(a.approval_id for a in loaded.approvals()),
                         sorted(a.approval_id for a in reg.approvals()))

    def test_loaded_edition_is_still_trusted_and_pinnable(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        loaded = load_registry(self.path, principals=reg.principals)
        ed = loaded.get_edition("s6.code", "s6.code.ed1")
        self.assertEqual(loaded.trust_problems("s6.code", ed), [])
        self.assertEqual(loaded.check_approval(loaded.activation_approval("s6.code", "s6.code.ed1"),
                                               scope="activation", code_id="s6.code",
                                               edition_id="s6.code.ed1"), [])
        policy = ProjectCodePolicy("S6P", "2030-06-01")
        policy.pin(loaded, "s6.code", "s6.code.ed1", actor="u",
                   approval_id=fx.approve_pin_for(policy, loaded, "s6.code", "s6.code.ed1")) \
            if hasattr(fx, "approve_pin_for") else None
        self.assertEqual(ed.parameters["p1"].value, [1, 2.5, "x"])

    def test_revocation_survives_the_round_trip(self):
        reg = _activated_registry()
        aid = reg.activation_approval("s6.code", "s6.code.ed1")
        text = reg.revocation_payload_for(aid, approver=fx.APPROVER_ID, revoked_at="2030-07-01T10:00:00+00:00",
                                          reason="[تست] لغو")
        reg.revoke_approval(aid, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                            revoked_at="2030-07-01T10:00:00+00:00", reason="[تست] لغو")
        save_registry(reg, self.path)
        loaded = load_registry(self.path, principals=reg.principals)
        self.assertTrue(loaded.get_approval(aid).revoked_at)
        self.assertTrue(loaded.check_approval(aid, scope="activation", code_id="s6.code",
                                              edition_id="s6.code.ed1"))
        self.assertEqual(loaded.state_digest(), reg.state_digest())

    def test_empty_registry_round_trips(self):
        reg = CodeRegistry()
        fx.ensure_principals(reg)
        save_registry(reg, self.path)
        self.assertEqual(load_registry(self.path, principals=reg.principals).state_digest(), reg.state_digest())

    def test_checkpoints_are_not_persisted(self):
        reg = _activated_registry()
        reg.checkpoint("ckpt-unique-name-7f3a")
        save_registry(reg, self.path)
        loaded = load_registry(self.path, principals=reg.principals)
        # The checkpoint's creation stays in the audit log; its restorable state does not persist.
        self.assertIn("checkpoint", [e["event"] for e in loaded.events()])
        with self.assertRaises(RegistryError):
            loaded.rollback("ckpt-unique-name-7f3a", actor="u", reason="[تست]")

    def test_save_is_atomic_and_overwrites_cleanly(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        save_registry(reg, self.path)
        self.assertEqual([f for f in os.listdir(self.dir) if f.startswith(".tmp")], [])
        self.assertEqual(load_registry(self.path, principals=reg.principals).state_digest(), reg.state_digest())

    def test_export_document_is_deterministic(self):
        reg = _activated_registry()
        self.assertEqual(strict_json(export_document(reg)), strict_json(export_document(reg)))


class LoadRefusalTest(_Base):

    def test_load_requires_principals(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        with self.assertRaises(RegistryError):
            load_registry(self.path, principals=None)

    def test_wrong_keys_refuse_the_load(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        other = PrincipalRegistry()
        other.add(fx.APPROVER_ID, ("approver",), b"x" * 32)
        other.add(fx.REVIEWER_ID, ("reviewer",), b"y" * 32)
        other.add(fx.ACQUIRER_ID, ("acquirer",), b"z" * 32)
        with self.assertRaises((ApprovalError, RegistryError)):
            load_registry(self.path, principals=other)

    def test_unreadable_or_non_json_document_is_refused(self):
        self.path.write_text("{ not json", encoding="utf-8")
        with self.assertRaises(RegistryError):
            load_registry(self.path, principals=fx.test_principals())

    def test_wrong_format_name_is_refused(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        doc = self._doc()
        doc["format"] = "something-else"
        self._write_recomputed(doc)
        with self.assertRaises(RegistryError):
            load_registry(self.path, principals=reg.principals)

    def test_future_format_version_is_refused(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        doc = self._doc()
        doc["format_version"] = FORMAT_VERSION + 1
        self._write_recomputed(doc)
        with self.assertRaises(RegistryError):
            load_registry(self.path, principals=reg.principals)


class TamperingTest(_Base):
    """Every test edits the document and recomputes only the OUTER digest."""

    def _saved(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        return reg, self._doc()

    def test_raw_edit_without_recomputing_the_outer_digest_is_detected(self):
        reg, doc = self._saved()
        doc["families"][0]["title"] = "[تست] دیگر"
        self.path.write_text(strict_json(doc), encoding="utf-8")
        with self.assertRaisesRegex(RegistryError, "digest سند"):
            load_registry(self.path, principals=reg.principals)

    def test_edited_parameter_value_is_detected_by_the_state_digest(self):
        reg, doc = self._saved()
        doc["families"][0]["editions"][0]["parameters"]["p2"]["value"] = 99.0
        self._write_recomputed(doc)
        with self.assertRaisesRegex(RegistryError, "هش داده"):
            load_registry(self.path, principals=reg.principals)

    def test_tampered_event_is_detected_by_the_chain(self):
        reg, doc = self._saved()
        doc["events"][3]["actor"] = "[تست] شخص دیگر"
        self._write_recomputed(doc)
        with self.assertRaisesRegex(RegistryError, "زنجیرهٔ رویدادها"):
            load_registry(self.path, principals=reg.principals)

    def test_removed_event_is_detected_by_the_chain(self):
        reg, doc = self._saved()
        del doc["events"][2]
        self._write_recomputed(doc)
        with self.assertRaisesRegex(RegistryError, "زنجیرهٔ رویدادها"):
            load_registry(self.path, principals=reg.principals)

    def test_reordered_events_are_detected_by_the_chain(self):
        reg, doc = self._saved()
        doc["events"][2], doc["events"][3] = doc["events"][3], doc["events"][2]
        self._write_recomputed(doc)
        with self.assertRaises(RegistryError):
            load_registry(self.path, principals=reg.principals)

    def test_forged_approval_reason_is_detected_by_its_signature(self):
        reg, doc = self._saved()
        doc["approvals"][0]["reason"] = "[تست] تأیید جعلی"
        self._write_recomputed(doc)
        with self.assertRaisesRegex(ApprovalError, "payload تأیید"):
            load_registry(self.path, principals=reg.principals)

    def test_forged_approval_signature_is_detected(self):
        reg, doc = self._saved()
        doc["approvals"][0]["signature"] = "0" * 64
        self._write_recomputed(doc)
        with self.assertRaisesRegex(ApprovalError, "امضای تأیید"):
            load_registry(self.path, principals=reg.principals)

    def test_forged_revocation_is_detected(self):
        reg = _activated_registry()
        aid = reg.activation_approval("s6.code", "s6.code.ed1")
        text = reg.revocation_payload_for(aid, approver=fx.APPROVER_ID, revoked_at="2030-07-01T10:00:00+00:00",
                                          reason="[تست] لغو")
        reg.revoke_approval(aid, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                            revoked_at="2030-07-01T10:00:00+00:00", reason="[تست] لغو")
        save_registry(reg, self.path)
        doc = self._doc()
        doc["approvals"][0]["revocation_reason"] = "[تست] لغو دیگر"
        self._write_recomputed(doc)
        with self.assertRaisesRegex(ApprovalError, "امضای لغو"):
            load_registry(self.path, principals=reg.principals)

    def test_tampered_authority_history_is_detected_by_replay(self):
        reg, doc = self._saved()
        doc["authorities"][0]["reason"] = "[تست] دلیل دیگر"
        self._write_recomputed(doc)
        with self.assertRaises(ApprovalError):
            load_registry(self.path, principals=reg.principals)

    def test_authority_entry_with_a_consistent_payload_but_forged_signature_is_detected(self):
        """An attacker who rewrites the payload to match the edit still cannot forge the signature."""
        from structpin.codes.approvals import authority_payload
        reg, doc = self._saved()
        entry = doc["authorities"][0]
        entry["reason"] = "[تست] دلیل دیگر"
        entry["signed_payload"] = authority_payload(entry["action"], entry["authority"], entry["approver"],
                                                    entry["approved_at"], entry["reason"])
        self._write_recomputed(doc)
        with self.assertRaisesRegex(ApprovalError, "امضای ورودی"):
            load_registry(self.path, principals=reg.principals)

    def test_removed_authority_entry_is_detected_by_replay(self):
        reg, doc = self._saved()
        doc["authorities"] = doc["authorities"][1:]
        self._write_recomputed(doc)
        with self.assertRaises(ApprovalError):
            load_registry(self.path, principals=reg.principals)

    def test_activation_mapping_pointing_elsewhere_is_detected_by_the_state_digest(self):
        reg, doc = self._saved()
        doc["activation"] = []
        self._write_recomputed(doc)
        with self.assertRaisesRegex(RegistryError, "state_digest"):
            load_registry(self.path, principals=reg.principals)


class ImmutabilityAndRollbackTest(_Base):

    def test_event_log_is_append_only_across_saves(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        first = load_registry(self.path, principals=reg.principals).events()
        reg.add_family("s6.code2", "IR", "[تست]", "[تست]")
        save_registry(reg, self.path)
        second = load_registry(self.path, principals=reg.principals).events()
        self.assertEqual(second[:len(first)], first)
        self.assertGreater(len(second), len(first))

    def test_rollback_in_memory_does_not_change_the_saved_document(self):
        reg = _activated_registry()
        reg.checkpoint("before")
        save_registry(reg, self.path)
        before = self.path.read_text(encoding="utf-8")
        reg.add_family("s6.code3", "IR", "[تست]", "[تست]")
        reg.rollback("before", actor="u", reason="[تست]")
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)

    def test_loaded_registry_is_independent_of_the_original_object(self):
        reg = _activated_registry()
        save_registry(reg, self.path)
        loaded = load_registry(self.path, principals=reg.principals)
        loaded.get_edition("s6.code", "s6.code.ed1").label = "[تست] تغییر در حافظه"
        self.assertNotEqual(reg.get_edition("s6.code", "s6.code.ed1").label, "[تست] تغییر در حافظه")


if __name__ == "__main__":
    unittest.main()
