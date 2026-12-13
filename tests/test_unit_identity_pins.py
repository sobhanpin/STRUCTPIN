"""Unit-registry semantic identity bound into project pins, snapshots, approvals and recovery (Task 8).

Primary invariant: a project never silently uses changed unit semantics under an unchanged pin. A changed registry is
modelled by patching the project module's REGISTRY reference with a modified (valid) UnitRegistry, so the real
registry is never mutated.
"""

import copy
import dataclasses
import unittest
from unittest import mock

import codes_fixtures as fx
from structpin.codes import ProjectCodePolicy, RegistryError
from structpin.codes.project import (
    CodeSnapshot, POLICY_FIELDS, POLICY_FIELDS_V2, UNIT_FORMAT_CURRENT, UNIT_FORMAT_LEGACY, apply_policy_state,
    legacy_pins, migrate_policy_to_unit_identity, policy_from_state, policy_state, policy_state_digest,
    unit_pin_subject,
)
from structpin.codes.records import sha256_text, strict_json
from structpin.design.steel.interfaces import DesignContext
from structpin.units import REGISTRY, UnitRegistry, _build_definitions

from test_s4_pin_context import METHOD_A, _pinned


def _modified_registry(scale="999999"):
    """A valid registry whose MPa scale differs: a real change of physical meaning."""
    quantities, units = _build_definitions()
    quantities, units = dict(quantities), dict(units)
    from fractions import Fraction
    units["MPa"] = dataclasses.replace(units["MPa"], factor=Fraction(scale))
    return UnitRegistry(quantities, units)


def _legacy_state(policy):
    """The exact eight-field shape a project saved before this change carries."""
    state = policy_state(policy)
    return {k: state[k] for k in POLICY_FIELDS}


class CurrentPinBindingTest(unittest.TestCase):

    def test_a_new_pin_records_the_active_unit_identity_and_its_approval_is_signed_for_it(self):
        reg, policy = _pinned()
        self.assertEqual(policy.unit_format, UNIT_FORMAT_CURRENT)
        self.assertEqual(policy.pin_unit_identity["s4.code"], REGISTRY.identity())
        self.assertEqual(policy.verify_pins(reg), [])

    def test_the_pin_approval_subject_is_the_unit_identity(self):
        reg, policy = _pinned()
        rec = reg._approvals[policy.pin_approvals["s4.code"]]
        self.assertEqual(rec.subject(), unit_pin_subject(REGISTRY.identity()))

    def test_a_pinned_project_is_accepted_by_the_design_context_under_unchanged_units(self):
        reg, policy = _pinned()
        ctx = DesignContext.from_project(policy, reg, "s4.code", METHOD_A)
        self.assertEqual(ctx.code_id, "s4.code")


class ChangedUnitSemanticsTest(unittest.TestCase):
    """A changed registry must be refused before any engineering calculation runs."""

    def test_a_changed_scale_makes_the_pin_unusable_and_verify_reports_it(self):
        reg, policy = _pinned()
        with mock.patch("structpin.codes.project.REGISTRY", _modified_registry()):
            problems = policy.verify_pins(reg)
        self.assertTrue(any("هویت معنایی واحدها تغییر کرده" in p for p in problems), problems)

    def test_the_design_context_refuses_before_any_calculation_under_changed_units(self):
        reg, policy = _pinned()
        with mock.patch("structpin.codes.project.REGISTRY", _modified_registry()):
            with self.assertRaises(Exception):
                DesignContext.from_project(policy, reg, "s4.code", METHOD_A)

    def test_a_pin_approval_is_not_reusable_under_a_different_registry_identity(self):
        reg, policy = _pinned()
        aid = policy.pin_approvals["s4.code"]
        with mock.patch("structpin.codes.project.REGISTRY", _modified_registry()):
            problems = reg.check_approval(aid, scope="pin", code_id="s4.code", edition_id="s4.code.ed1",
                                          date_basis=policy.date_basis,
                                          subject=unit_pin_subject(REGISTRY.identity()))
            self.assertFalse(problems, "the approval itself is still valid for the identity it signed")
            # the identity the project checks against is the RECORDED one, so the approval cannot be re-aimed
            problems2 = reg.check_approval(aid, scope="pin", code_id="s4.code", edition_id="s4.code.ed1",
                                           date_basis=policy.date_basis,
                                           subject=unit_pin_subject(_modified_registry().identity()))
        self.assertTrue(problems2, "an approval for one identity must not authorise another")

    def test_pinning_a_second_code_under_a_different_identity_is_refused(self):
        reg, policy = _pinned()
        policy.pins["other.code"] = "s4.code.ed1"
        policy.pin_unit_identity["other.code"] = {"schema": "structpin-unit-semantics", "schema_version": 1,
                                                  "sha256": "0" * 64}
        with self.assertRaisesRegex(RegistryError, "هویت معنایی دیگری"):
            policy.pin(reg, "s4.code", "s4.code.ed1", actor="u", approval_id=policy.pin_approvals["s4.code"])


class PinTimeApprovalTest(unittest.TestCase):
    """pin() itself refuses an approval whose signed subject names another unit identity (not only verify_pins)."""

    def test_pin_refuses_an_approval_signed_for_a_different_unit_identity(self):
        reg, policy = _pinned()
        other = dict(REGISTRY.identity(), sha256="0" * 64)
        text = reg.approval_payload_for("s4.code", "s4.code.ed1", scope="pin", approver=fx.APPROVER_ID,
                                        approved_at=fx.APPROVED_AT, reason="[تست]",
                                        date_basis=policy.date_basis, subject=unit_pin_subject(other))
        aid = reg.approve("s4.code", "s4.code.ed1", scope="pin", approver=fx.APPROVER_ID,
                          signature=fx.sign(fx.APPROVER_ID, text), approved_at=fx.APPROVED_AT, reason="[تست]",
                          date_basis=policy.date_basis, subject=unit_pin_subject(other)).approval_id
        fresh = ProjectCodePolicy("P8", policy.date_basis)
        with self.assertRaisesRegex(RegistryError, "pin رد شد"):
            fresh.pin(reg, "s4.code", "s4.code.ed1", actor="u", approval_id=aid)
        self.assertEqual(fresh.pins, {}, "a refused pin must leave the policy unchanged")


class DiagnosisPrecisionTest(unittest.TestCase):
    """An approval valid for the identity it was granted for is not reported as defective when the registry changes;
    the report names the identity change, which is the actual cause."""

    def test_a_changed_registry_is_reported_as_an_identity_change_not_as_an_approval_defect(self):
        reg, policy = _pinned()
        with mock.patch("structpin.codes.project.REGISTRY", _modified_registry()):
            problems = policy.verify_pins(reg)
        self.assertTrue(any("هویت معنایی واحدها تغییر کرده" in p for p in problems), problems)
        self.assertFalse(any("موضوع تأیید" in p for p in problems),
                         "the pin approval is valid for its recorded identity; it must not be reported defective")


class TamperingTest(unittest.TestCase):

    def test_tampering_the_recorded_identity_is_detected_by_the_approval_subject(self):
        reg, policy = _pinned()
        forged = dict(REGISTRY.identity(), sha256="f" * 64)
        policy.pin_unit_identity["s4.code"] = forged
        problems = policy.verify_pins(reg)
        self.assertTrue(problems, "forged recorded identity must not verify")

    def test_tampering_the_snapshot_identity_changes_its_digest(self):
        reg, policy = _pinned()
        snap = policy.authoritative_snapshot(reg)
        forged = dataclasses.replace(snap, unit_registry_sha256="f" * 64)
        self.assertNotEqual(forged.digest(), snap.digest())

    def test_a_snapshot_records_the_active_identity(self):
        reg, policy = _pinned()
        snap = policy.authoritative_snapshot(reg)
        self.assertEqual(snap.unit_registry_sha256, REGISTRY.digest())
        self.assertEqual(snap.unit_registry_status(REGISTRY.digest()), "verified")
        self.assertEqual(snap.unit_registry_status("0" * 64), "mismatch")


class LegacySnapshotTest(unittest.TestCase):
    """Historical snapshots stay readable, keep their digests, and are never reported as verified."""

    def test_a_legacy_snapshot_without_unit_identity_parses_and_round_trips_unchanged(self):
        reg, policy = _pinned()
        legacy = policy.authoritative_snapshot(reg).as_dict()
        legacy.pop("unit_registry")
        parsed = CodeSnapshot.from_dict(legacy)
        self.assertEqual(parsed.unit_registry_sha256, "")
        self.assertEqual(parsed.unit_registry_status(REGISTRY.digest()), "legacy")
        self.assertEqual(parsed.as_dict(), legacy)

    def test_a_legacy_snapshot_digest_is_the_digest_of_its_identity_without_the_unit_key(self):
        reg, policy = _pinned()
        legacy = policy.authoritative_snapshot(reg).as_dict()
        legacy.pop("unit_registry")
        parsed = CodeSnapshot.from_dict(legacy)
        self.assertEqual(parsed.digest(), sha256_text(strict_json(parsed.identity_dict())))
        self.assertNotIn("unit_registry", parsed.identity_dict())

    def test_a_malformed_unit_identity_in_a_snapshot_is_refused(self):
        reg, policy = _pinned()
        data = policy.authoritative_snapshot(reg).as_dict()
        data["unit_registry"] = {"schema": "structpin-unit-semantics", "sha256": "not-a-hash"}
        with self.assertRaises(RegistryError):
            CodeSnapshot.from_dict(data)


class LegacyProjectTest(unittest.TestCase):
    """A project saved before this change: readable, its pins unknown, refused until explicitly migrated and re-pinned."""

    def test_a_legacy_state_restores_with_pins_marked_unknown_and_refuses_verification(self):
        reg, policy = _pinned()
        legacy_policy = policy_from_state(_legacy_state(policy))
        self.assertEqual(legacy_policy.unit_format, UNIT_FORMAT_LEGACY)
        self.assertEqual(legacy_policy.pin_unit_identity, {})
        problems = legacy_policy.verify_pins(reg)
        self.assertTrue(any("legacy" in p for p in problems), problems)

    def test_the_legacy_state_digest_is_unchanged_by_this_change(self):
        reg, policy = _pinned()
        legacy = _legacy_state(policy)
        self.assertEqual(policy_state_digest(policy_from_state(legacy)), sha256_text(strict_json(legacy)))

    def test_a_legacy_project_cannot_pin_before_migration(self):
        reg, policy = _pinned()
        legacy_policy = policy_from_state(_legacy_state(policy))
        with self.assertRaisesRegex(RegistryError, "مهاجرت"):
            legacy_policy.pin(reg, "s4.code", "s4.code.ed1", actor="u",
                              approval_id=policy.pin_approvals["s4.code"])

    def test_the_gate_refuses_a_legacy_pin_before_any_calculation(self):
        reg, policy = _pinned()
        legacy_policy = policy_from_state(_legacy_state(policy))
        with self.assertRaises(Exception):
            DesignContext.from_project(legacy_policy, reg, "s4.code", METHOD_A)

    def test_migration_records_unknown_identities_and_never_assigns_the_active_one(self):
        reg, policy = _pinned()
        legacy_policy = policy_from_state(_legacy_state(policy))
        approver = fx.APPROVER_ID
        migrate_policy_to_unit_identity(legacy_policy, reg, actor=approver, reason="[تست] مهاجرت")
        self.assertEqual(legacy_policy.unit_format, UNIT_FORMAT_CURRENT)
        self.assertEqual(legacy_policy.pin_unit_identity, {"s4.code": {}})
        self.assertEqual(legacy_pins(legacy_policy), ["s4.code"])
        self.assertNotEqual(legacy_policy.pin_unit_identity["s4.code"], REGISTRY.identity())

    def test_migration_is_refused_for_a_non_approver_and_without_a_reason(self):
        reg, policy = _pinned()
        legacy_policy = policy_from_state(_legacy_state(policy))
        with self.assertRaises(RegistryError):
            migrate_policy_to_unit_identity(legacy_policy, reg, actor="u", reason="[تست]")
        with self.assertRaises(RegistryError):
            migrate_policy_to_unit_identity(legacy_policy, reg, actor=fx.APPROVER_ID, reason="  ")

    def test_migration_writes_an_audit_entry_citing_the_prior_state(self):
        reg, policy = _pinned()
        legacy_policy = policy_from_state(_legacy_state(policy))
        prior = policy_state_digest(legacy_policy)
        migrate_policy_to_unit_identity(legacy_policy, reg, actor=fx.APPROVER_ID, reason="[تست] مهاجرت")
        entry = legacy_policy.history[-1]
        self.assertEqual(entry["kind"], "unit_identity_migration")
        self.assertEqual(entry["prior_state_sha256"], prior)
        self.assertEqual(entry["migrated_pins"], ["s4.code"])

    def test_migrating_twice_is_refused(self):
        reg, policy = _pinned()
        legacy_policy = policy_from_state(_legacy_state(policy))
        migrate_policy_to_unit_identity(legacy_policy, reg, actor=fx.APPROVER_ID, reason="[تست]")
        with self.assertRaises(RegistryError):
            migrate_policy_to_unit_identity(legacy_policy, reg, actor=fx.APPROVER_ID, reason="[تست]")

    def test_a_re_pin_under_a_new_approval_restores_validity(self):
        reg, policy = _pinned()
        legacy_policy = policy_from_state(_legacy_state(policy))
        migrate_policy_to_unit_identity(legacy_policy, reg, actor=fx.APPROVER_ID, reason="[تست]")
        fx.pin(legacy_policy, reg, "s4.code", "s4.code.ed1", actor="u", approved_at="2030-06-02T10:00:00+00:00")
        self.assertEqual(legacy_policy.pin_unit_identity["s4.code"], REGISTRY.identity())
        self.assertEqual(legacy_policy.verify_pins(reg), [])


class RollbackConsistencyTest(unittest.TestCase):
    """Registry rollback restores the recorded unit identity exactly and leaves the pins verifiable."""

    def test_rollback_restores_the_recorded_identity_exactly(self):
        reg, policy = _pinned()
        reg.checkpoint("before", policy=policy)
        recorded = copy.deepcopy(policy.pin_unit_identity)
        policy.pin_unit_identity["s4.code"] = {}          # a later change drops the identity
        reg.rollback("before", actor="u", reason="[تست]", policy=policy)
        self.assertEqual(policy.pin_unit_identity, recorded)
        self.assertEqual(policy.verify_pins(reg), [])

    def test_rollback_does_not_reinstate_a_legacy_identity_as_current(self):
        reg, policy = _pinned()
        reg.checkpoint("before", policy=policy)
        policy.pin_unit_identity["s4.code"] = {}
        reg.rollback("before", actor="u", reason="[تست]", policy=policy)
        self.assertNotEqual(policy.pin_unit_identity["s4.code"], {})


class SerialisationAndRecoveryTest(unittest.TestCase):

    def test_a_current_state_round_trips_with_an_identical_digest(self):
        reg, policy = _pinned()
        state = policy_state(policy)
        restored = policy_from_state(copy.deepcopy(state))
        self.assertEqual(policy_state(restored), state)
        self.assertEqual(policy_state_digest(restored), policy_state_digest(policy))

    def test_the_current_state_field_set_is_the_documented_one(self):
        reg, policy = _pinned()
        self.assertEqual(set(policy_state(policy)), set(POLICY_FIELDS_V2))

    def test_a_forged_identity_entry_in_a_state_is_refused_on_restore(self):
        reg, policy = _pinned()
        state = policy_state(policy)
        state["pin_unit_identity"]["s4.code"] = {"schema": "x", "schema_version": 1, "sha256": "bad"}
        with self.assertRaises(RegistryError):
            policy_from_state(state)

    def test_an_identity_for_an_unknown_pin_is_refused_on_restore(self):
        reg, policy = _pinned()
        state = policy_state(policy)
        state["pin_unit_identity"]["ghost.code"] = dict(REGISTRY.identity())
        with self.assertRaises(RegistryError):
            policy_from_state(state)

    def test_apply_restores_every_identity_field_exactly(self):
        reg, policy = _pinned()
        state = policy_state(policy)
        live = policy_from_state(_legacy_state(policy))
        apply_policy_state(live, state)
        self.assertEqual(live.unit_format, UNIT_FORMAT_CURRENT)
        self.assertEqual(live.pin_unit_identity, policy.pin_unit_identity)


if __name__ == "__main__":
    unittest.main()
