"""S2 tests: canonical hashing, edition identity, date validation, verification transitions,
amendment relationships. All data is synthetic and labelled "[تست]". Nothing here activates a
real code edition or asserts an engineering value.
"""

import ast
import dataclasses
import hashlib
import json
import unittest
from datetime import date
from pathlib import Path

from structpin.codes import (
    CodeRegistry, Finding, IdentityError, LifecycleStatus, ParameterRecord,
    ProjectCodePolicy, RegistryError, SourceRef, VerificationStatus, edition_identity_dict,
    edition_sha256, strict_json,
)
from structpin.codes.states import (
    InvalidTransition, VERIFICATION_CAUSE_CHANGE, VERIFICATION_CAUSE_REVIEW,
    check_verification_transition,
)

REGISTRY_SRC = Path(__file__).resolve().parents[1] / "src" / "structpin" / "codes" / "registry.py"

import codes_fixtures as fx

SRC = SourceRef(authority=fx.TEST_AUTHORITY, title="[تست] سند", authority_kind="official",
                notification_no="T-1", notification_date="2030-02-01",
                url="https://example.invalid/t", file_sha256=fx.HASH_SRC)
SRC_BASE = SourceRef(authority=fx.TEST_AUTHORITY, title="[تست] سند پایه", authority_kind="official",
                     notification_no="T-0", notification_date="2029-12-15",
                     url="https://example.invalid/base", file_sha256=fx.HASH_SRC)
SRC_AMD = SourceRef(authority=fx.TEST_AUTHORITY, title="[تست] اصلاحیه", authority_kind="official",
                    notification_no="T-2", notification_date="2030-04-01",
                    url="https://example.invalid/amd", file_sha256=fx.HASH_ALT)

BASE_FIELDS = dict(label="[تست] ویرایش ۲", kind="edition", parent_id="",
                   published_date="2030-01-15", issued_date="2030-02-01",
                   effective_from="2030-03-01", effective_until="", coexists_with=(),
                   source=SRC, is_test_data=False)
PARAM = dict(param_id="s2.v", clause_ref="[تست] بند", value=1.0, unit="-", source_page="1")


def _build(*, param=None, **fields):
    reg = CodeRegistry()
    reg.add_family("s2.code", "IR", "[تست] خانواده", "[تست] نهاد")
    reg.add_edition("s2.code", "s2.code.ed1", "[تست] پایه", "edition",
                    published_date="2029-12-01", issued_date="2029-12-15",
                    effective_from="2030-01-01", source=SRC_BASE, is_test_data=False)
    kwargs = dict(BASE_FIELDS)
    kwargs.update(fields)
    label = kwargs.pop("label")
    kind = kwargs.pop("kind")
    reg.add_edition("s2.code", "s2.code.ed2", label, kind, **kwargs)
    values = dict(PARAM)
    values.update(param or {})
    reg.add_parameter("s2.code", "s2.code.ed2", ParameterRecord(**values))
    return reg


def _ed2(reg):
    return reg.get_edition("s2.code", "s2.code.ed2")


def _activate(reg, edition_id="s2.code.ed2", source=SRC):
    fx.activate(reg, "s2.code", edition_id, actor="tester", content=fx.content_for(source.file_sha256))


def _legacy_param_digest(p):
    payload = json.dumps({"id": p.param_id, "clause": p.clause_ref, "value": p.value,
                          "unit": p.unit}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class CanonicalHashingTest(unittest.TestCase):

    def test_json_native_parameter_digests_match_pre_s2_formula(self):
        for value in (1.5, 2, "text", [1, "x", {"k": 2}], {"a": [1, 2.0]}, True, None, (1, 2)):
            with self.subTest(value=value):
                p = ParameterRecord("a.b", "cl", value, "mm")
                self.assertEqual(p.digest(), _legacy_param_digest(p))

    def test_edition_data_hash_matches_pre_s2_formula(self):
        reg = _build(param={"value": [1, 2.5, "x"]})
        ed = _ed2(reg)
        expected = hashlib.sha256(json.dumps(
            {pid: _legacy_param_digest(p) for pid, p in ed.parameters.items()},
            ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        self.assertEqual(ed.data_sha256, expected)

    def test_non_finite_numbers_rejected(self):
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad=bad):
                with self.assertRaises(IdentityError):
                    ParameterRecord("a", "c", bad, "u").digest()
                with self.assertRaises(IdentityError):
                    strict_json({"x": bad})

    def test_unsupported_values_rejected_not_stringified(self):
        class Opaque:
            pass
        for bad in (object(), Opaque(), {1, 2}, b"raw", 1j, {"s": {1, 2}}, {1: "non-string key"}):
            with self.subTest(bad=repr(bad)[:30]):
                with self.assertRaises(IdentityError):
                    ParameterRecord("a", "c", bad, "u").digest()
                with self.assertRaises(IdentityError):
                    strict_json({"x": bad})

    def test_tuple_and_list_serialise_identically(self):
        self.assertEqual(strict_json({"x": (1, 2)}), strict_json({"x": [1, 2]}))

    def test_key_order_does_not_change_serialisation(self):
        self.assertEqual(strict_json({"a": 1, "b": 2}), strict_json({"b": 2, "a": 1}))

    def test_identity_error_is_a_value_error(self):
        self.assertTrue(issubclass(IdentityError, ValueError))


class EditionIdentityTest(unittest.TestCase):

    def test_unchanged_record_has_stable_identity(self):
        a, b = _ed2(_build()), _ed2(_build())
        self.assertEqual(edition_sha256(a), edition_sha256(b))
        self.assertEqual(edition_sha256(a), edition_sha256(a))

    def _variants(self):
        base_source = dataclasses.replace
        return {
            "label": dict(label="[تست] دیگر"),
            "kind_and_parent": dict(kind="amendment", parent_id="s2.code.ed1"),
            "published_date": dict(published_date="2030-01-10"),
            "issued_date": dict(issued_date="2030-02-02"),
            "effective_from": dict(effective_from="2030-03-02"),
            "effective_until": dict(effective_until="2040-01-01"),
            "coexists_with": dict(coexists_with=("s2.code.ed1",)),
            "is_test_data": dict(is_test_data=True),
            "source.authority": dict(source=base_source(SRC, authority="[تست] دیگر")),
            "source.title": dict(source=base_source(SRC, title="[تست] عنوان دیگر")),
            "source.authority_kind": dict(source=base_source(SRC, authority_kind="lead")),
            "source.notification_no": dict(source=base_source(SRC, notification_no="T-9")),
            "source.notification_date": dict(source=base_source(SRC, notification_date="2030-02-02")),
            "source.url": dict(source=base_source(SRC, url="https://example.invalid/other")),
            "source.file_sha256": dict(source=base_source(SRC, file_sha256="c" * 64)),
        }

    def test_each_identity_field_changes_the_edition_hash(self):
        base = edition_sha256(_ed2(_build()))
        for name, overrides in self._variants().items():
            with self.subTest(field=name):
                self.assertNotEqual(edition_sha256(_ed2(_build(**overrides))), base)

    def test_parameter_changes_change_data_hash_and_edition_hash(self):
        base = _ed2(_build())
        for name, param in {"value": {"value": 2.0}, "clause_ref": {"clause_ref": "[تست] بند ۲"},
                            "unit": {"unit": "mm"}, "param_id": {"param_id": "s2.w"}}.items():
            with self.subTest(param=name):
                changed = _ed2(_build(param=param))
                self.assertNotEqual(changed.data_sha256, base.data_sha256)
                self.assertNotEqual(edition_sha256(changed), edition_sha256(base))

    def test_metadata_changes_keep_parameter_data_hash_but_change_identity(self):
        base = _ed2(_build())
        dated = _ed2(_build(effective_from="2030-03-02"))
        self.assertEqual(dated.data_sha256, base.data_sha256)
        self.assertNotEqual(edition_sha256(dated), edition_sha256(base))

    def test_coexistence_order_is_not_identity_relevant(self):
        a = _ed2(_build(coexists_with=("s2.code.ed1", "s2.code.x")))
        b = _ed2(_build(coexists_with=("s2.code.x", "s2.code.ed1")))
        self.assertEqual(edition_sha256(a), edition_sha256(b))

    def test_lifecycle_and_verification_do_not_change_identity(self):
        reg = _build()
        before = edition_sha256(_ed2(reg))
        _activate(reg)
        self.assertEqual(_ed2(reg).lifecycle, LifecycleStatus.EFFECTIVE)
        self.assertEqual(edition_sha256(_ed2(reg)), before)

    def test_identity_dict_records_every_identity_field(self):
        d = edition_identity_dict(_ed2(_build()))
        for key in ("code_id", "edition_id", "label", "kind", "parent_id", "published_date",
                    "issued_date", "effective_from", "effective_until", "coexists_with",
                    "is_test_data", "data_sha256", "source"):
            self.assertIn(key, d)
        self.assertEqual(d["source"]["file_sha256"], SRC.file_sha256)

    def test_four_hash_kinds_are_distinct(self):
        reg = _build()
        _activate(reg)
        ed = _ed2(reg)
        policy = ProjectCodePolicy("S2P", "2030-06-01")
        fx.pin(policy, reg, "s2.code", "s2.code.ed2", actor="u")
        snapshot_digest = policy.authoritative_snapshot(reg).digest()
        values = {ed.data_sha256, ed.source.file_sha256, edition_sha256(ed), snapshot_digest}
        self.assertEqual(len(values), 4)
        self.assertEqual(ed.source.file_sha256, SRC.file_sha256)

    def test_pin_detects_metadata_change_after_pinning(self):
        reg = _build()
        _activate(reg)
        policy = ProjectCodePolicy("S2P", "2030-06-01")
        fx.pin(policy, reg, "s2.code", "s2.code.ed2", actor="u")
        self.assertEqual(policy.verify_pins(reg), [])
        reg.update_edition("s2.code", "s2.code.ed2", actor="u", reason="[تست] اصلاح تاریخ",
                           effective_from="2030-03-02")
        problems = policy.verify_pins(reg)
        self.assertTrue(any("فراداده یا هویت" in p for p in problems), problems)
        with self.assertRaises(RegistryError):
            policy.authoritative_snapshot(reg)


class DateValidationTest(unittest.TestCase):

    def test_valid_iso_dates_accepted(self):
        for value in ("2030-02-28", "2032-02-29", "1999-12-31"):
            with self.subTest(value=value):
                self.assertEqual(_ed2(_build(issued_date=value)).issued_date, value)

    def test_malformed_or_impossible_dates_rejected(self):
        bad_values = ("1405/01/01", "2030-1-1", "20300101", "2030-02-30", "2030-13-01",
                      "2030-01-01T00:00", "30-01-01", date(2030, 1, 1), 2030)
        for field_name in ("published_date", "issued_date", "effective_from", "effective_until"):
            for bad in bad_values:
                with self.subTest(field=field_name, value=repr(bad)):
                    with self.assertRaises(ValueError):
                        _build(**{field_name: bad})

    def test_empty_optional_dates_accepted(self):
        reg = _build(published_date="", issued_date="", effective_until="")
        self.assertEqual(_ed2(reg).published_date, "")

    def test_inverted_effective_window_refused(self):
        with self.assertRaises(RegistryError):
            _build(effective_from="2031-01-01", effective_until="2030-01-01")

    def test_notification_date_must_be_iso(self):
        bad = SourceRef(authority="[تست]", title="[تست]", authority_kind="official",
                        notification_date="1405/01/01", file_sha256="a" * 64)
        with self.assertRaises(RegistryError):
            _build(source=bad)

    def test_unknown_source_kind_refused(self):
        bad = dataclasses.replace(SRC, authority_kind="magic")
        with self.assertRaises(RegistryError):
            _build(source=bad)

    def test_non_hex_source_hash_refused(self):
        bad = dataclasses.replace(SRC, file_sha256="not-a-hash")
        with self.assertRaises(RegistryError):
            _build(source=bad)

    def test_chronology_is_reported_not_invented_as_law(self):
        reg = _build(published_date="2030-03-01", issued_date="2030-02-01",
                     effective_from="2030-01-15")
        findings = {f.kind: f for f in reg.consistency_report("s2.code")}
        self.assertIn("chronology_published_after_issued", findings)
        self.assertIn("chronology_issued_after_effective", findings)
        self.assertEqual(findings["chronology_issued_after_effective"].status, "unresolved")

    def test_no_finding_is_ever_marked_resolved(self):
        reg = _build(published_date="2030-03-01", issued_date="2030-02-01",
                     effective_from="2030-01-15", source=dataclasses.replace(
                         SRC, notification_date="2030-05-05"))
        for f in reg.consistency_report("s2.code"):
            self.assertIn(f.status, ("unresolved", "incomplete"))

    def test_notification_issue_date_mismatch_reported_unresolved(self):
        reg = _build(source=dataclasses.replace(SRC, notification_date="2030-02-02"))
        kinds = {f.kind: f for f in reg.consistency_report("s2.code")}
        self.assertEqual(kinds["notification_date_differs_from_issue_date"].status, "unresolved")

    def test_effective_without_issue_date_is_incomplete(self):
        reg = _build(issued_date="")
        kinds = {f.kind: f for f in reg.consistency_report("s2.code")}
        self.assertEqual(kinds["effective_without_issue_date"].status, "incomplete")

    def test_missing_source_is_incomplete(self):
        reg = _build(source=None)
        kinds = {f.kind: f for f in reg.consistency_report("s2.code")}
        self.assertEqual(kinds["missing_source"].status, "incomplete")

    def test_unknown_coexistence_target_is_incomplete(self):
        reg = _build(coexists_with=("s2.code.nowhere",))
        kinds = {f.kind: f for f in reg.consistency_report("s2.code")}
        self.assertEqual(kinds["coexistence_unknown_edition"].status, "incomplete")

    def test_consistency_report_is_deterministic(self):
        reg = _build(issued_date="", source=None)
        self.assertEqual(reg.consistency_report("s2.code"), reg.consistency_report("s2.code"))

    def test_metadata_update_validates_dates_and_leaves_state_unchanged(self):
        reg = _build()
        before = edition_sha256(_ed2(reg))
        with self.assertRaises(ValueError):
            reg.update_edition("s2.code", "s2.code.ed2", actor="u", reason="[تست]",
                               issued_date="1405/01/01")
        self.assertEqual(edition_sha256(_ed2(reg)), before)


class VerificationTransitionTest(unittest.TestCase):

    def test_review_cannot_reset_verified_to_pending(self):
        with self.assertRaises(InvalidTransition):
            check_verification_transition(VerificationStatus.VERIFIED, VerificationStatus.PENDING)
        with self.assertRaises(InvalidTransition):
            check_verification_transition(VerificationStatus.VERIFIED, VerificationStatus.PENDING,
                                          cause=VERIFICATION_CAUSE_REVIEW)

    def test_change_cause_only_allows_the_reset_edge(self):
        check_verification_transition(VerificationStatus.VERIFIED, VerificationStatus.PENDING,
                                      cause=VERIFICATION_CAUSE_CHANGE)
        for current, target in ((VerificationStatus.PENDING, VerificationStatus.VERIFIED),
                                (VerificationStatus.VERIFIED, VerificationStatus.REJECTED),
                                (VerificationStatus.REJECTED, VerificationStatus.PENDING)):
            with self.subTest(current=current.value, target=target.value):
                with self.assertRaises(InvalidTransition):
                    check_verification_transition(current, target, cause=VERIFICATION_CAUSE_CHANGE)

    def test_unknown_cause_refused(self):
        with self.assertRaises(InvalidTransition):
            check_verification_transition(VerificationStatus.PENDING, VerificationStatus.VERIFIED,
                                          cause="whim")

    def test_parameter_change_resets_and_logs_the_transition(self):
        reg = _build()
        _activate(reg)
        self.assertEqual(_ed2(reg).verification, VerificationStatus.VERIFIED)
        reg.add_parameter("s2.code", "s2.code.ed2",
                          ParameterRecord(param_id="s2.new", clause_ref="[تست]", value=3, unit="-"))
        self.assertEqual(_ed2(reg).verification, VerificationStatus.PENDING)
        self.assertTrue(all(p.verification == VerificationStatus.PENDING
                            for p in _ed2(reg).parameters.values()))
        event = [e for e in reg.events() if e["event"] == "verification" and e.get("cause") == "change"]
        self.assertTrue(event)
        self.assertEqual((event[-1]["old"], event[-1]["new"]), ("Verified", "Pending"))

    def test_metadata_change_resets_verification_and_logs_identity_hashes(self):
        reg = _build()
        _activate(reg)
        reg.update_edition("s2.code", "s2.code.ed2", actor="reviewer", reason="[تست] اصلاح",
                           issued_date="2030-02-02")
        self.assertEqual(_ed2(reg).verification, VerificationStatus.PENDING)
        event = [e for e in reg.events() if e["event"] == "metadata"][-1]
        self.assertEqual(event["changed"], ["issued_date"])
        self.assertNotEqual(event["old_sha"], event["new_sha"])
        self.assertEqual(event["actor"], "reviewer")

    def test_noop_metadata_update_writes_no_event(self):
        reg = _build()
        count = len(reg.events())
        reg.update_edition("s2.code", "s2.code.ed2", actor="u", reason="[تست]",
                           issued_date="2030-02-01")
        self.assertEqual(len(reg.events()), count)

    def test_update_refuses_identity_fields_outside_the_metadata_path(self):
        reg = _build()
        for field_name, value in (("kind", "circular"), ("parent_id", "s2.code.ed1"),
                                  ("is_test_data", True), ("lifecycle", LifecycleStatus.EFFECTIVE),
                                  ("verification", VerificationStatus.VERIFIED)):
            with self.subTest(field=field_name):
                with self.assertRaises(RegistryError):
                    reg.update_edition("s2.code", "s2.code.ed2", actor="u", reason="[تست]",
                                       **{field_name: value})

    def test_update_requires_a_reason(self):
        with self.assertRaises(RegistryError):
            _build().update_edition("s2.code", "s2.code.ed2", actor="u", reason="",
                                    issued_date="2030-02-02")

    def test_rejected_edition_cannot_be_rejected_again(self):
        reg = _build()
        reg.reject("s2.code", "s2.code.ed2", actor="u", reason="[تست]")
        with self.assertRaises(InvalidTransition):
            reg.reject("s2.code", "s2.code.ed2", actor="u", reason="[تست] دوباره")

    def test_verification_events_carry_old_and_new_states(self):
        reg = _build()
        _activate(reg)
        verify_events = [e for e in reg.events() if e["event"] == "verification"]
        self.assertTrue(all("old" in e and "new" in e for e in verify_events))

    def test_no_direct_verification_writes_outside_the_single_writers(self):
        allowed = {"_set_verification", "_set_parameter_verification"}
        tree = ast.parse(REGISTRY_SRC.read_text(encoding="utf-8"))
        offenders = []
        for func in ast.walk(tree):
            if not isinstance(func, ast.FunctionDef):
                continue
            for node in ast.walk(func):
                targets = []
                if isinstance(node, ast.Assign):
                    targets = node.targets
                elif isinstance(node, ast.AugAssign):
                    targets = [node.target]
                for target in targets:
                    if isinstance(target, ast.Attribute) and target.attr == "verification":
                        if func.name not in allowed:
                            offenders.append(f"{func.name}:{node.lineno}")
        self.assertEqual(offenders, [])

    def test_rollback_restores_identity_and_digest(self):
        reg = _build()
        reg.checkpoint("before")
        before_identity = edition_sha256(_ed2(reg))
        before_digest = reg.state_digest()
        reg.update_edition("s2.code", "s2.code.ed2", actor="u", reason="[تست]",
                           issued_date="2030-02-02")
        self.assertNotEqual(edition_sha256(_ed2(reg)), before_identity)
        events_before = len(reg.events())
        reg.rollback("before", actor="u", reason="[تست]")
        self.assertEqual(edition_sha256(_ed2(reg)), before_identity)
        self.assertEqual(reg.state_digest(), before_digest)
        self.assertGreater(len(reg.events()), events_before)

    def test_state_digest_changes_when_identity_metadata_changes(self):
        reg = _build()
        before = reg.state_digest()
        reg.update_edition("s2.code", "s2.code.ed2", actor="u", reason="[تست]",
                           issued_date="2030-02-02")
        self.assertNotEqual(reg.state_digest(), before)

    def test_state_digest_is_deterministic_across_identical_builds(self):
        self.assertEqual(_build().state_digest(), _build().state_digest())


class AmendmentRelationshipTest(unittest.TestCase):

    def _family(self, *amendments):
        reg = CodeRegistry()
        reg.add_family("s2.amd", "IR", "[تست]", "[تست]")
        reg.add_edition("s2.amd", "s2.amd.base", "[تست] پایه", "edition",
                        issued_date="2030-01-01", effective_from="2030-01-15", source=dataclasses.replace(SRC_BASE, notification_date="2030-01-01"),
                        is_test_data=False)
        reg.add_parameter("s2.amd", "s2.amd.base", ParameterRecord("s2.p", "c", 1.0, "-"))
        for spec in amendments:
            reg.add_edition("s2.amd", spec["id"], "[تست] اصلاحیه", spec.get("kind", "amendment"),
                            parent_id=spec.get("parent", "s2.amd.base"),
                            issued_date=spec.get("issued", ""), effective_from=spec.get("eff", ""),
                            effective_until=spec.get("until", ""), source=spec.get("source", dataclasses.replace(SRC_AMD, notification_date=spec.get("issued", ""))),
                            is_test_data=False)
            reg.add_parameter("s2.amd", spec["id"], ParameterRecord(
                f"{spec['id']}.p", "c", len(spec["id"]), "-"))
        return reg

    def test_adding_an_amendment_does_not_change_the_base_identity(self):
        reg = self._family()
        before = edition_sha256(reg.get_edition("s2.amd", "s2.amd.base"))
        reg.add_edition("s2.amd", "s2.amd.a1", "[تست]", "amendment", parent_id="s2.amd.base",
                        issued_date="2030-04-01", effective_from="2030-04-15", source=SRC_AMD,
                        is_test_data=False)
        self.assertEqual(edition_sha256(reg.get_edition("s2.amd", "s2.amd.base")), before)

    def test_amendment_identity_depends_on_its_parent_alone(self):
        """Only the parent differs; every other field of the amendment is identical."""
        def build(parent):
            reg = CodeRegistry()
            reg.add_family("s2.amd", "IR", "[تست]", "[تست]")
            for base in ("s2.amd.base", "s2.amd.base2"):
                reg.add_edition("s2.amd", base, "[تست] پایه", "edition", issued_date="2030-01-01",
                                effective_from="2030-01-15",
                                source=dataclasses.replace(SRC_BASE, notification_date="2030-01-01"),
                                is_test_data=False)
                reg.add_parameter("s2.amd", base, ParameterRecord("s2.p", "c", 1.0, "-"))
            reg.add_edition("s2.amd", "s2.amd.a1", "[تست] اصلاحیه", "amendment", parent_id=parent,
                            issued_date="2030-04-01", effective_from="2030-04-15", source=SRC_AMD,
                            is_test_data=False)
            reg.add_parameter("s2.amd", "s2.amd.a1", ParameterRecord("s2.a", "c", 2.0, "-"))
            return edition_sha256(reg.get_edition("s2.amd", "s2.amd.a1"))
        self.assertEqual(build("s2.amd.base"), build("s2.amd.base"))
        self.assertNotEqual(build("s2.amd.base"), build("s2.amd.base2"))

    def test_amendment_must_reference_an_existing_parent(self):
        reg = self._family()
        with self.assertRaises(RegistryError):
            reg.add_edition("s2.amd", "s2.amd.x", "[تست]", "amendment", parent_id="s2.amd.missing")

    def test_overlapping_amendments_are_reported_unresolved(self):
        reg = self._family(
            {"id": "s2.amd.a1", "issued": "2030-04-01", "eff": "2030-04-15", "until": "2031-01-01"},
            {"id": "s2.amd.a2", "issued": "2030-06-01", "eff": "2030-06-10", "until": ""},
        )
        overlaps = [f for f in reg.consistency_report("s2.amd") if f.kind == "amendment_window_overlap"]
        self.assertEqual(len(overlaps), 1)
        self.assertEqual(overlaps[0].status, "unresolved")
        self.assertEqual(overlaps[0].subjects, ("s2.amd.a1", "s2.amd.a2"))

    def test_disjoint_amendments_are_not_reported(self):
        reg = self._family(
            {"id": "s2.amd.a1", "issued": "2030-04-01", "eff": "2030-04-15", "until": "2030-06-01"},
            {"id": "s2.amd.a2", "issued": "2030-07-01", "eff": "2030-07-10", "until": ""},
        )
        self.assertFalse([f for f in reg.consistency_report("s2.amd")
                          if f.kind == "amendment_window_overlap"])

    def test_undated_amendments_are_not_reported_as_overlapping(self):
        reg = self._family({"id": "s2.amd.a1"}, {"id": "s2.amd.a2"})
        self.assertFalse([f for f in reg.consistency_report("s2.amd")
                          if f.kind == "amendment_window_overlap"])

    def test_duplicate_source_reference_reported_unresolved(self):
        reg = self._family({"id": "s2.amd.a1", "issued": "2030-04-01", "eff": "2030-04-15",
                            "source": SRC_BASE})
        dup = [f for f in reg.consistency_report("s2.amd") if f.kind == "duplicate_source_reference"]
        self.assertEqual(len(dup), 1)
        self.assertEqual(dup[0].status, "unresolved")

    def test_amendment_of_amendment_reported_unresolved(self):
        reg = self._family({"id": "s2.amd.a1", "issued": "2030-04-01", "eff": "2030-04-15"})
        reg.add_edition("s2.amd", "s2.amd.a2", "[تست]", "addendum", parent_id="s2.amd.a1",
                        issued_date="2030-05-01", effective_from="2030-05-15", source=SRC_AMD,
                        is_test_data=False)
        chain = [f for f in reg.consistency_report("s2.amd") if f.kind == "amendment_of_amendment"]
        self.assertEqual(len(chain), 1)
        self.assertEqual(chain[0].status, "unresolved")

    def test_no_overlap_is_ever_resolved_by_invented_precedence(self):
        reg = self._family(
            {"id": "s2.amd.a1", "issued": "2030-04-01", "eff": "2030-04-15"},
            {"id": "s2.amd.a2", "issued": "2030-04-02", "eff": "2030-04-15"},
        )
        findings = reg.consistency_report("s2.amd")
        self.assertTrue(any(f.kind == "amendment_window_overlap" for f in findings))
        self.assertTrue(all(f.status != "resolved" for f in findings))

    def test_snapshot_records_overlap_finding_without_enforcing_it(self):
        reg = self._family(
            {"id": "s2.amd.a1", "issued": "2030-04-01", "eff": "2030-04-15"},
            {"id": "s2.amd.a2", "issued": "2030-05-01", "eff": "2030-05-10"},
        )
        for amd in ("s2.amd.a1", "s2.amd.a2"):
            fx.activate(reg, "s2.amd", amd, actor="t", content=fx.CONTENT_ALT)
        fx.activate(reg, "s2.amd", "s2.amd.base", actor="t", content=fx.CONTENT)
        policy = ProjectCodePolicy("S2A", "2030-06-15")
        fx.pin(policy, reg, "s2.amd", "s2.amd.base", actor="u")
        snapshot = policy.authoritative_snapshot(reg)
        window = json.loads(snapshot.pin_windows[0])
        kinds = [f["kind"] for f in window["unresolved_findings"]]
        self.assertIn("amendment_window_overlap", kinds)
        self.assertEqual(window["unresolved_findings"][0]["status"], "unresolved")


class CodeRegistryPublicSurfaceTest(unittest.TestCase):
    """The S2 changes keep the public registry surface available."""

    def test_public_methods_still_exist(self):
        for name in ("add_family", "add_edition", "add_parameter", "transition_lifecycle", "verify",
                     "reject", "deprecate", "get_edition", "effective_on", "families", "events",
                     "checkpoint", "rollback", "state_digest", "update_edition", "consistency_report"):
            self.assertTrue(callable(getattr(CodeRegistry, name)), name)

    def test_finding_is_immutable(self):
        f = Finding("k", "unresolved", ("a",), "d")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            f.status = "resolved"


if __name__ == "__main__":
    unittest.main()
