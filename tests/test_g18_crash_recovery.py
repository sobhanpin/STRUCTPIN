"""Crash-consistency tests for the durable rollback transaction (G-18 follow-up).

The rollback runs in a child process. The child records every durable write boundary and can be made to
die (os._exit: no cleanup, no finally) immediately before any chosen boundary. A fresh store then opens the
files on disk and must recover to a state that the audit log never misrepresents. Synthetic fixtures only.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

import codes_fixtures as fx
from structpin.codes import CodeRegistry
from structpin.codes.project import policy_state
from structpin.codes.project_state import ProjectStateError, ProjectStateStore
import test_g18_project_state as g18

SRC = Path(__file__).resolve().parents[1] / "src"
TESTS = Path(__file__).resolve().parent

CHILD = textwrap.dedent('''
    import json, os, sys
    from pathlib import Path
    import codes_fixtures as fx
    from structpin.codes import CodeRegistry
    from structpin.codes import project_state as ps

    crash_at = int(os.environ["CRASH_AT"])
    events = []

    def boundary(label):
        if crash_at >= 0 and len(events) == crash_at:
            print("BOUNDARIES " + json.dumps(events), flush=True)
            os._exit(77)
        events.append(label)

    orig_append = ps.ProjectStateStore._append_audit
    def append(self, kind, **k):
        boundary("append:" + kind)
        return orig_append(self, kind, **k)
    ps.ProjectStateStore._append_audit = append

    orig_replace = ps.os.replace
    def replace(src, dst):
        boundary("replace:" + Path(dst).name)
        return orig_replace(src, dst)
    ps.os.replace = replace

    root = Path(os.environ["ROOT"])
    reg0 = CodeRegistry()
    fx.ensure_principals(reg0)
    store = ps.ProjectStateStore(root)
    reg, pol = store.load_live(principals=reg0.principals, project_id="P18")
    store.rollback_to(os.environ["CP"], live_registry=reg, live_policy=pol, actor="u", reason="[تست] بازگشت")
    print("BOUNDARIES " + json.dumps(events), flush=True)
    print("COMPLETED")
''')


class CrashHarness(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.work = Path(tempfile.mkdtemp(prefix="crash-"))
        cls.child_path = cls.work / "child.py"
        cls.child_path.write_text(CHILD, encoding="utf-8")
        cls.base = cls.work / "base"
        reg, pol = g18._world()
        store = ProjectStateStore(cls.base)
        store.save_live(reg, pol)
        store.create_checkpoint("before", reg, pol, actor="u", reason="[تست]")
        # the live state differs from the checkpoint: a re-pin with a new approval (no revocation)
        fx.pin(pol, reg, "g18.a", "g18.a.ed1", actor="u", approved_at="2030-08-01T10:00:00+00:00")
        store.save_live(reg, pol)
        cls.changed_approval = pol.pin_approvals["g18.a"]
        cls.checkpoint_approval = json.loads(
            (cls.base / "checkpoints" / "before.json").read_text(encoding="utf-8"))[
            "policy_state"]["pin_approvals"]["g18.a"]
        cls.boundaries = cls._record()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.work, True)

    @classmethod
    def _run_child(cls, crash_at, root):
        env = dict(os.environ, CRASH_AT=str(crash_at), ROOT=str(root), CP="before",
                   PYTHONPATH=f"{SRC}{os.pathsep}{TESTS}", PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, str(cls.child_path)], env=env, capture_output=True, text=True)

    @classmethod
    def _record(cls):
        root = cls.work / "record"
        shutil.copytree(cls.base, root)
        r = cls._run_child(-1, root)
        line = [l for l in r.stdout.splitlines() if l.startswith("BOUNDARIES ")]
        assert line, r.stderr
        return json.loads(line[0][len("BOUNDARIES "):])

    def fresh_root(self):
        root = Path(tempfile.mkdtemp(prefix="run-", dir=self.work))
        shutil.rmtree(root)
        shutil.copytree(self.base, root)
        return root

    def crash_at(self, index):
        root = self.fresh_root()
        r = self._run_child(index, root)
        self.assertEqual(r.returncode, 77 if index < len(self.boundaries) else 0, r.stderr)
        return root

    def point(self, label):
        """Index of the crash point just before the named boundary (first occurrence)."""
        return self.boundaries.index(label)

    def audit(self, root):
        path = root / "audit.json"
        return json.loads(path.read_text(encoding="utf-8"))["entries"] if path.exists() else []

    def live(self, root):
        return json.loads((root / "live.json").read_text(encoding="utf-8"))

    def reopen(self, root):
        return ProjectStateStore(root)

    def load_state(self, root):
        reg0 = CodeRegistry()
        fx.ensure_principals(reg0)
        return self.reopen(root).load_live(principals=reg0.principals, project_id="P18")

    def assert_audit_is_truthful(self, root):
        """The audit never claims a completion that the live state does not reflect."""
        live_sha = self.live(root)["document_sha256"]
        for entry in self.audit(root):
            if entry["kind"] == "rollback_completed":
                self.assertEqual(entry["expected_live_sha"], live_sha,
                                 "audit reports a completed rollback the live state does not reflect")

    def assert_no_open_intent(self, root):
        self.assertEqual(self.reopen(root).pending_rollbacks(), [])


class BoundaryDiscoveryTest(CrashHarness):

    def test_intent_is_journalled_before_the_live_write_and_commit_after_it(self):
        self.assertLess(self.point("append:rollback_started"), self.point("replace:live.json"))
        self.assertLess(self.point("replace:live.json"), self.point("append:rollback_completed"))

    def test_the_boundaries_are_exactly_the_expected_sequence(self):
        self.assertEqual(self.boundaries, ["append:rollback_started", "replace:audit.json",
                                           "replace:live.json", "append:rollback_completed",
                                           "replace:audit.json"])


class EveryBoundaryTest(CrashHarness):
    """Process death before every write boundary. Each case must recover to a truthful, consistent state."""

    def test_crash_before_intent_leaves_no_trace_and_the_original_state(self):
        root = self.crash_at(self.point("append:rollback_started"))
        self.assertEqual(self.audit(root)[-1]["kind"], "checkpoint_created")
        self.assertEqual(self.live(root)["policy_state"]["pin_approvals"]["g18.a"], self.changed_approval)
        self.assertEqual(self.reopen(root).pending_rollbacks(), [])

    def test_crash_while_writing_the_intent_leaves_no_intent_and_no_completion(self):
        root = self.crash_at(self.point("replace:audit.json"))
        kinds = [e["kind"] for e in self.audit(root)]
        self.assertNotIn("rollback_started", kinds)
        self.assertNotIn("rollback_completed", kinds)
        self.assertEqual(self.live(root)["policy_state"]["pin_approvals"]["g18.a"], self.changed_approval)

    def test_crash_after_the_intent_but_before_the_live_write_is_recovered_as_abandoned(self):
        """The defect this follow-up fixes: the audit must not record a completion here."""
        root = self.crash_at(self.point("replace:live.json"))
        kinds_before = [e["kind"] for e in self.audit(root)]
        self.assertEqual(kinds_before, ["checkpoint_created", "rollback_started"])
        self.reopen(root)                      # opening the store performs the recovery
        self.assertEqual(self.reopen(root).pending_rollbacks(), [])
        kinds = [e["kind"] for e in self.audit(root)]
        self.assertEqual(kinds, ["checkpoint_created", "rollback_started", "rollback_abandoned"])
        self.assertNotIn("rollback_completed", kinds)
        self.assertEqual(self.live(root)["policy_state"]["pin_approvals"]["g18.a"], self.changed_approval)
        self.assert_audit_is_truthful(root)

    def test_crash_after_the_live_write_before_the_commit_is_recovered_as_completed(self):
        root = self.crash_at(self.point("append:rollback_completed"))
        self.assertEqual([e["kind"] for e in self.audit(root)], ["checkpoint_created", "rollback_started"])
        self.reopen(root)
        kinds = [e["kind"] for e in self.audit(root)]
        self.assertEqual(kinds, ["checkpoint_created", "rollback_started", "rollback_completed"])
        completed = self.audit(root)[-1]
        self.assertTrue(completed["recovered"])
        self.assertEqual(self.live(root)["policy_state"]["pin_approvals"]["g18.a"], self.checkpoint_approval)
        self.assert_audit_is_truthful(root)

    def test_crash_after_the_commit_write_is_harmless(self):
        root = self.crash_at(len(self.boundaries) - 1)
        self.reopen(root)
        self.assertEqual([e["kind"] for e in self.audit(root)].count("rollback_completed"), 1)
        self.assert_audit_is_truthful(root)

    def test_uninterrupted_rollback_commits_normally(self):
        root = self.crash_at(len(self.boundaries))
        completed = self.audit(root)[-1]
        self.assertEqual(completed["kind"], "rollback_completed")
        self.assertFalse(completed["recovered"])
        self.assertEqual(self.live(root)["policy_state"]["pin_approvals"]["g18.a"], self.checkpoint_approval)

    def test_every_crash_point_recovers_consistently_and_truthfully(self):
        for index in range(len(self.boundaries)):
            with self.subTest(crash_before=self.boundaries[index]):
                root = self.crash_at(index)
                self.assert_audit_is_truthful(root)
                self.assert_no_open_intent(root)
                restored = any(e["kind"] == "rollback_completed" for e in self.audit(root))
                reg, pol = self.load_state(root)
                expected = self.checkpoint_approval if restored else self.changed_approval
                self.assertEqual(pol.pin_approvals["g18.a"], expected)
                self.assertEqual(pol.verify_pins(reg), [])


class RecoveryDeterminismTest(CrashHarness):

    def test_recovery_is_idempotent_across_repeated_restarts(self):
        for index in (self.point("replace:live.json"), self.point("append:rollback_completed")):
            with self.subTest(crash_before=self.boundaries[index]):
                root = self.crash_at(index)
                self.reopen(root)
                once = self.audit(root)
                self.reopen(root)
                self.reopen(root)
                self.assertEqual(self.audit(root), once)

    def test_retry_after_an_abandoned_rollback_completes_exactly_once(self):
        root = self.crash_at(self.point("replace:live.json"))
        store = self.reopen(root)
        reg, pol = self.load_state(root)
        store.rollback_to("before", live_registry=reg, live_policy=pol, actor="u", reason="[تست] تلاش مجدد")
        kinds = [e["kind"] for e in self.audit(root)]
        self.assertEqual(kinds.count("rollback_completed"), 1)
        self.assertEqual(kinds.count("rollback_abandoned"), 1)
        self.assertEqual(pol.pin_approvals["g18.a"], self.checkpoint_approval)
        self.assert_audit_is_truthful(root)

    def test_retry_after_a_recovered_completion_does_not_double_commit_the_old_intent(self):
        root = self.crash_at(self.point("append:rollback_completed"))
        store = self.reopen(root)
        reg, pol = self.load_state(root)
        store.rollback_to("before", live_registry=reg, live_policy=pol, actor="u", reason="[تست] تکرار")
        completions = [e for e in self.audit(root) if e["kind"] == "rollback_completed"]
        self.assertEqual(len(completions), 2)
        self.assertEqual(len({e["intent"] for e in completions}), 2)
        self.assertEqual(pol.pin_approvals["g18.a"], self.checkpoint_approval)
        self.assert_audit_is_truthful(root)

    def test_policy_registry_pins_and_approvals_stay_consistent_at_every_crash_point(self):
        for index in range(len(self.boundaries)):
            with self.subTest(crash_before=self.boundaries[index]):
                root = self.crash_at(index)
                reg, pol = self.load_state(root)
                self.assertEqual(policy_state(pol)["pin_approvals"], self.live(root)["policy_state"]["pin_approvals"])
                self.assertEqual(sorted(r.approval_id for r in reg.approvals()),
                                 sorted(self._approval_ids_of(root)))

    def _approval_ids_of(self, root):
        return [a["approval_id"] for a in self.live(root)["registry_document"]["approvals"]]


class RevocationDuringCrashTest(CrashHarness):

    def test_a_revocation_after_the_checkpoint_is_refused_before_any_intent_is_written(self):
        root = self.fresh_root()
        reg0 = CodeRegistry()
        fx.ensure_principals(reg0)
        store = self.reopen(root)
        reg, pol = store.load_live(principals=reg0.principals, project_id="P18")
        aid = pol.pin_approvals["g18.b"]
        text = reg.revocation_payload_for(aid, approver=fx.APPROVER_ID, revoked_at="2030-07-01T10:00:00+00:00",
                                          reason="[تست] لغو")
        reg.revoke_approval(aid, approver=fx.APPROVER_ID, signature=fx.sign(fx.APPROVER_ID, text),
                            revoked_at="2030-07-01T10:00:00+00:00", reason="[تست] لغو")
        store.save_live(reg, pol)
        with self.assertRaisesRegex(ProjectStateError, "لغو"):
            store.rollback_to("before", live_registry=reg, live_policy=pol, actor="u", reason="[تست]")
        self.assertNotIn("rollback_started", [e["kind"] for e in self.audit(root)])
        self.assertEqual(self.reopen(root).pending_rollbacks(), [])
        self.assertTrue(reg.get_approval(aid).revoked_at)

    def test_crash_never_restores_an_approval_that_is_revoked_in_the_live_state(self):
        for index in range(len(self.boundaries)):
            with self.subTest(crash_before=self.boundaries[index]):
                root = self.crash_at(index)
                reg, _ = self.load_state(root)
                for entry in self.live(root)["registry_document"]["approvals"]:
                    if entry.get("revoked_at"):
                        self.assertTrue(reg.get_approval(entry["approval_id"]).revoked_at)


class AlteredLiveFileTest(CrashHarness):

    def test_altered_live_content_with_the_expected_digest_is_not_recorded_as_committed(self):
        """Live file keeps the expected document_sha256 but its content was altered: recovery must not commit."""
        root = self.crash_at(self.point("append:rollback_completed"))
        live = json.loads((root / "live.json").read_text(encoding="utf-8"))
        live["registry_document"]["families"][0]["editions"][0]["label"] = "[تست] دست‌کاری"
        (root / "live.json").write_text(strict_json_text(live), encoding="utf-8")
        self.reopen(root)
        kinds = [e["kind"] for e in self.audit(root)]
        self.assertIn("rollback_abandoned", kinds)
        self.assertNotIn("rollback_completed", kinds)


def strict_json_text(doc):
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class CorruptedFilesDuringRecoveryTest(CrashHarness):

    def test_corrupt_live_file_with_an_open_intent_is_abandoned_not_completed(self):
        root = self.crash_at(self.point("replace:live.json"))
        (root / "live.json").write_text('{"truncated": ', encoding="utf-8")
        self.reopen(root)
        kinds = [e["kind"] for e in self.audit(root)]
        self.assertIn("rollback_abandoned", kinds)
        self.assertNotIn("rollback_completed", kinds)

    def test_tampered_intent_breaks_the_audit_chain_and_is_detected(self):
        root = self.crash_at(self.point("replace:live.json"))
        path = root / "audit.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["entries"][1]["expected_live_sha"] = "0" * 64
        path.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaisesRegex(ProjectStateError, "زنجیرهٔ حسابرسی"):
            self.reopen(root)


if __name__ == "__main__":
    unittest.main()
