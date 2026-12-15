"""G-15 safeguards (owner decision): report-and-review is preserved; no automatic rejection; every inconsistency is a
persistent, auditable finding; a material unresolved inconsistency keeps the record Pending and blocks activation.

Dates are never normalised or repaired by the tests or by the code. Synthetic ("[تست]") fixtures only.
"""

import dataclasses
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import codes_fixtures as fx
from structpin.codes import CodeRegistry
from structpin.codes.registry import RegistryError
from structpin.codes.persistence import load_registry, save_registry
from structpin.codes.states import InvalidTransition, LifecycleStatus, VerificationStatus
from structpin.codes.registry import BLOCKING_FINDING_KINDS

from test_s3_verification import _Base as _S3Base, _source

CODE, EID = "g15.code", "g15.code.ed1"
CLAUSE, METHOD = "[تست] بند", "[تست] روش"


def _registry(*, published="", issued="2030-02-01", effective="2030-03-01", notification="2030-02-01"):
    reg = CodeRegistry()
    fx.ensure_principals(reg)
    reg.add_family(CODE, "IR", "[تست]", "[تست]")
    reg.add_edition(CODE, EID, "[تست] ویرایش", "edition", published_date=published, issued_date=issued,
                    effective_from=effective, source=dataclasses.replace(fx.OFFICIAL, notification_date=notification),
                    is_test_data=False, methods=(METHOD,), clauses=(CLAUSE,))
    return reg


def _finding_events(reg):
    return [e for e in reg.events() if e["event"] == "finding"]


class RecordingTest(unittest.TestCase):

    def test_published_after_issued_is_recorded_as_a_blocking_finding_and_the_dates_are_not_changed(self):
        reg = _registry(published="2030-03-01", issued="2030-02-01")
        events = [e for e in _finding_events(reg) if e["kind"] == "chronology_published_after_issued"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["status"], "unresolved")
        self.assertTrue(events[0]["blocking"])
        self.assertEqual(events[0]["dates"]["published_date"], "2030-03-01")
        ed = reg.get_edition(CODE, EID)
        self.assertEqual((ed.published_date, ed.issued_date), ("2030-03-01", "2030-02-01"))

    def test_a_notification_date_that_differs_from_the_issue_date_is_recorded_as_blocking(self):
        reg = _registry(notification="2030-05-05")
        kinds = {e["kind"]: e for e in _finding_events(reg)}
        self.assertIn("notification_date_differs_from_issue_date", kinds)
        self.assertTrue(kinds["notification_date_differs_from_issue_date"]["blocking"])

    def test_a_consistent_edition_records_no_blocking_finding(self):
        reg = _registry()
        self.assertEqual(reg.open_blocking_findings(CODE, EID), [])
        self.assertEqual(_finding_events(reg), [])

    def test_an_incomplete_finding_is_recorded_but_is_not_a_blocking_kind(self):
        reg = _registry(issued="", effective="2030-03-01")
        kinds = {e["kind"]: e for e in _finding_events(reg)}
        self.assertEqual(kinds["effective_without_issue_date"]["status"], "incomplete")
        self.assertNotIn("effective_without_issue_date", BLOCKING_FINDING_KINDS)
        self.assertEqual(reg.open_blocking_findings(CODE, EID), [])


class PersistenceTest(unittest.TestCase):

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="g15-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_a_finding_and_its_blocking_effect_survive_save_and_reload(self):
        reg = _registry(published="2030-03-01")
        path = self.tmp / "registry.json"
        save_registry(reg, path)
        loaded = load_registry(path, principals=reg.principals)
        self.assertTrue(any(e["kind"] == "chronology_published_after_issued" and e["blocking"]
                            for e in _finding_events(loaded)))
        self.assertTrue(loaded.open_blocking_findings(CODE, EID))
        self.assertEqual(loaded.get_edition(CODE, EID).verification, VerificationStatus.PENDING)


class ActivationBlockTest(unittest.TestCase):

    def test_activation_is_refused_while_a_material_finding_is_open_and_the_refusal_is_recorded(self):
        reg = _registry(published="2030-03-01")
        before = reg.get_edition(CODE, EID).lifecycle
        with self.assertRaisesRegex(InvalidTransition, "G-15"):
            reg.transition_lifecycle(CODE, EID, LifecycleStatus.EFFECTIVE, actor="u", approval_id="x")
        self.assertEqual(reg.get_edition(CODE, EID).lifecycle, before)
        self.assertTrue(any(e.get("trigger") == "activation_attempt" for e in _finding_events(reg)))

    def test_positive_control_a_consistent_edition_is_not_blocked_by_the_findings_rule(self):
        reg = _registry()
        self.assertEqual(reg.open_blocking_findings(CODE, EID), [])


class VerificationHoldTest(_S3Base):
    """Uses the S3 per-parameter review harness: the completion path itself is exercised."""

    def test_verification_is_held_pending_while_a_material_finding_is_open(self):
        reg = self._registry(source=_source(notification_date="2030-05-05"))
        self._attest(reg, source=_source(notification_date="2030-05-05"))  # the source the edition records
        self._review_all(reg)
        ed = self._ed(reg)
        self.assertEqual(ed.verification, VerificationStatus.PENDING)
        self.assertTrue(any(e.get("trigger") == "verification_attempt" and e["blocking"]
                            for e in _finding_events(reg)))

    def test_positive_control_the_same_flow_without_inconsistency_verifies(self):
        reg = self._registry()
        self._attest(reg)
        self._review_all(reg)
        self.assertEqual(self._ed(reg).verification, VerificationStatus.VERIFIED)


class IntroducedByUpdateTest(unittest.TestCase):

    def test_a_metadata_update_that_introduces_an_inconsistency_is_recorded_with_the_metadata_trigger(self):
        reg = _registry()
        self.assertEqual(_finding_events(reg), [])
        reg.update_edition(CODE, EID, actor="u", reason="[تست] تغییر تاریخ", published_date="2030-03-01")
        recorded = [e for e in _finding_events(reg) if e["kind"] == "chronology_published_after_issued"]
        self.assertEqual(len(recorded), 1)
        self.assertEqual(recorded[0]["trigger"], "metadata")
        self.assertTrue(recorded[0]["blocking"])
        self.assertEqual(recorded[0]["actor"], "u")


class AttestationConflictTest(_S3Base):
    """G-15: attestation never replaces a recorded source; a different source is refused and logged."""

    def test_a_conflicting_attested_source_is_refused_named_logged_and_not_written(self):
        reg = self._registry()
        recorded_title = self._ed(reg).source.title
        with self.assertRaisesRegex(RegistryError, "بی‌صدا"):
            self._attest(reg, source=_source(title="[تست] عنوان متفاوت"))
        self.assertEqual(self._ed(reg).source.title, recorded_title)
        conflicts = [e for e in reg.events() if e["event"] == "source_conflict"]
        self.assertEqual(len(conflicts), 1)
        self.assertIn("title", conflicts[0]["fields"])

    def test_positive_control_the_same_source_attests_without_conflict(self):
        reg = self._registry()
        self._attest(reg)
        self.assertEqual([e for e in reg.events() if e["event"] == "source_conflict"], [])


class ClearingTest(unittest.TestCase):

    def test_a_corrected_update_clears_the_finding_by_an_explicit_event_and_keeps_history(self):
        reg = _registry(published="2030-03-01")
        reg.update_edition(CODE, EID, actor="u", reason="[تست] اصلاح دستی", published_date="2030-01-15")
        cleared = [e for e in reg.events() if e["event"] == "finding_cleared"]
        self.assertEqual([e["kind"] for e in cleared], ["chronology_published_after_issued"])
        self.assertEqual(len([e for e in _finding_events(reg)
                              if e["kind"] == "chronology_published_after_issued"]), 1,
                         "the original finding stays in the history")
        self.assertEqual(reg.open_blocking_findings(CODE, EID), [])
        self.assertEqual(reg.get_edition(CODE, EID).published_date, "2030-01-15")


if __name__ == "__main__":
    unittest.main()
