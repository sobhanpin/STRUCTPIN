"""Corrective tests for audited coverage gaps where the production behaviour already exists (Batch 1).

Every test asserts a behaviour the code already has, and each is tied to the audited claim it closes. No production
code is changed by this module. Synthetic ("[تست]") fixtures only.
"""

import ast
import dataclasses
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from structpin.codes import ProjectCodePolicy, RegistryError
from structpin.codes.project import compare_snapshots, policy_state
from structpin.design.steel.gate import bind_official, resolve_value  # noqa: F401
from structpin.design.steel.sections import SectionRecord
from structpin.design.steel.interfaces import NotVerified
from structpin.engine_identity import compute_source_sha256
from structpin.provenance import ResultProvenance, wrap_result

from test_s4_pin_context import _pinned, _reg
from test_s5_approvals import _revoke
from test_g09_g04_gate import _context, _project

SRC_ROOT = Path(__file__).resolve().parents[1] / "src" / "structpin"


class EffectiveDateBoundaryTest(unittest.TestCase):
    """G-07: the single in-force rule has explicit boundary semantics (from inclusive, until exclusive)."""

    def test_in_force_is_inclusive_at_effective_from_and_exclusive_at_effective_until(self):
        reg = _reg(until="2031-01-01")
        edition = "s4.code.ed1"
        truth = {"2030-02-28": False, "2030-03-01": True, "2030-12-31": True, "2031-01-01": False}
        for day, expected in truth.items():
            with self.subTest(day=day):
                self.assertIs(reg.is_in_force("s4.code", edition, day), expected)
                listed = any(e.edition_id == edition for e in reg.effective_on("s4.code", day))
                self.assertIs(listed, expected)


class RollbackRecoveryNegativeTest(unittest.TestCase):
    """G-18: a rollback is refused when a revocation happened after the checkpoint; the state is not touched."""

    def test_positive_control_rollback_without_revocation_restores_the_checkpoint(self):
        reg, policy = _pinned()
        reg.checkpoint("cp", policy=policy)
        before = policy_state(policy)
        reg.rollback("cp", actor="u", reason="[تست]", policy=policy)
        self.assertEqual(policy_state(policy), before)

    def test_rollback_is_refused_after_a_revocation_and_leaves_state_unchanged(self):
        reg, policy = _pinned()
        aid = policy.pin_approvals["s4.code"]
        reg.checkpoint("cp", policy=policy)
        before = policy_state(policy)
        _revoke(reg, aid)
        with self.assertRaisesRegex(RegistryError, "لغو"):
            reg.rollback("cp", actor="u", reason="[تست]", policy=policy)
        self.assertEqual(policy_state(policy), before)


class SnapshotWindowAndBasisTest(unittest.TestCase):
    """G-02: the pin window records effective_until and the notification data; a basis-only change is reported."""

    def test_pin_window_records_effective_until_and_notification_data(self):
        reg, policy = _pinned(until="2031-01-01")
        window = json.loads(policy.authoritative_snapshot(reg).pin_windows[0])
        ed = reg.get_edition("s4.code", "s4.code.ed1")
        self.assertEqual(window["effective_until"], "2031-01-01")
        self.assertEqual(window["notification_no"], ed.source.notification_no)
        self.assertEqual(window["notification_date"], ed.source.notification_date)

    def test_comparison_reports_a_basis_only_change(self):
        reg, policy = _pinned()
        old = policy.authoritative_snapshot(reg)
        new = dataclasses.replace(old, date_basis="2031-01-01")
        self.assertIn(("date_basis", "2030-06-01", "2031-01-01"), compare_snapshots(old, new))


class SectionGateAfterDataChangeTest(unittest.TestCase):
    """G-04: a section property bound to a pinned edition is refused after that edition's data changes."""

    def test_section_get_is_refused_after_the_bound_edition_data_changes(self):
        import dataclasses as dc
        reg, policy = _project()
        ctx = _context(reg, policy, "g09.a")
        bound = bind_official(ctx, reg, policy, name="A", param_id="A")
        section = SectionRecord("S-cov", "rolled", "[تست]", is_test_data=False)
        section.set_property("A", bound)
        self.assertAlmostEqual(section.get("A", context=ctx, registry=reg, policy=policy), 1e-4, places=12)
        ed = reg.get_edition("g09.a", "g09.a.ed1")
        ed.parameters["A"] = dc.replace(ed.parameters["A"], value=200.0)
        with self.assertRaises(NotVerified):
            section.get("A", context=ctx, registry=reg, policy=policy)


class EnvelopeStabilityTest(unittest.TestCase):
    """G-03: two identical result envelopes carry identical provenance."""

    def _wrap(self):
        return wrap_result({"ux": 1.5, "ok": True}, result_kind="frame_analysis", method="linear_static",
                           configuration={"n_points": 20}, input_document={"model": "m"},
                           assessment_date="2030-06-01")

    def test_identical_inputs_give_identical_envelopes_and_digests(self):
        first, second = self._wrap(), self._wrap()
        self.assertIsInstance(first.provenance, ResultProvenance)
        self.assertEqual(dataclasses.asdict(first.provenance), dataclasses.asdict(second.provenance))


class VerificationWriterGuardTest(unittest.TestCase):
    """G-16: only the two guarded writers assign a verification state anywhere in the production source."""

    ALLOWED = {"_set_verification", "_set_parameter_verification"}

    def _assignments(self):
        found = []
        for path in sorted(SRC_ROOT.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            owner = {}
            for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
                for node in ast.walk(fn):
                    owner.setdefault(id(node), fn.name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and any(
                        isinstance(t, ast.Attribute) and t.attr == "verification" for t in node.targets):
                    found.append((path.relative_to(SRC_ROOT).as_posix(), node.lineno, owner.get(id(node), "<module>")))
        return found

    def test_only_the_guarded_writers_assign_verification(self):
        assignments = self._assignments()
        offenders = [a for a in assignments if a[2] not in self.ALLOWED]
        self.assertEqual(offenders, [])
        self.assertEqual(len(assignments), 2, assignments)           # positive control: both writers are found


class EngineDirectoryCoverageTest(unittest.TestCase):
    """G-01: the engine digest changes when a module in each derived directory changes, not only in fem/."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="engine-cov-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "structpin"
        shutil.copytree(SRC_ROOT, self.root, ignore=shutil.ignore_patterns("__pycache__"))

    def test_digest_changes_for_a_module_in_each_engine_directory(self):
        before = compute_source_sha256(self.root)
        for directory in ("codes", "design", "services"):
            with self.subTest(directory=directory):
                target = sorted((self.root / directory).rglob("*.py"))[0]
                original = target.read_text(encoding="utf-8")
                target.write_text(original + "\n# coverage mutation\n", encoding="utf-8")
                try:
                    self.assertNotEqual(compute_source_sha256(self.root), before)
                finally:
                    target.write_text(original, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
