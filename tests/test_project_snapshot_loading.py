"""Embedded CodeSnapshot validation at project load (owner decision, Task 8 follow-up).

Loading a project validates any embedded snapshot through the canonical parser (via the calculation gate, the only
sanctioned route for services). Parsing or loading a snapshot never implies trust: pin, approval, registry-identity
and calculation-gate checks run independently. Every malformed input is edited from a real saved file.
"""

import copy
import json
import tempfile
import unittest
from pathlib import Path

import codes_fixtures as fx
from structpin.codes.project import ProjectCodePolicy, CodeSnapshot
from structpin.design.steel.interfaces import DesignContext
from structpin.model.structural_model import StructuralModel
from structpin.provenance import STATUS_LEGACY_UNKNOWN, load_project_with_provenance
from structpin.services.project_io import (
    CODE_SNAPSHOT_DIGEST_KEY, CODE_SNAPSHOT_KEY, ProjectFileError, model_to_dict, read_project_document,
    save_project,
)
from structpin.units import REGISTRY

from test_s4_pin_context import METHOD_A, _pinned


def _model():
    return StructuralModel("Snapshot project")


class _FileCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="snapload-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, True))
        self.reg, self.policy = _pinned()
        self.snapshot = self.policy.authoritative_snapshot(self.reg)

    def _path(self, name="p.json"):
        return self.tmp / name

    def _raw(self, path):
        return json.loads(path.read_text(encoding="utf-8"))

    def _write(self, path, data):
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def _saved_current(self):
        path = self._path()
        save_project(_model(), path, code_snapshot=self.snapshot.as_dict())
        return path

    def _assert_rejected(self, path, *fragments):
        with self.assertRaises(ProjectFileError) as ctx:
            read_project_document(path)
        message = str(ctx.exception)
        for fragment in fragments:
            self.assertIn(fragment, message)
        return message


class ValidLoadingTest(_FileCase):

    def test_a_current_snapshot_loads_and_its_block_is_returned_unchanged(self):
        path = self._saved_current()
        before = self._raw(path)[CODE_SNAPSHOT_KEY]
        model, block = read_project_document(path)
        self.assertEqual(block, before)
        self.assertEqual(CodeSnapshot.from_dict(block).digest(), self.snapshot.digest())

    def test_loading_does_not_rewrite_the_file(self):
        path = self._saved_current()
        raw_before = path.read_bytes()
        read_project_document(path)
        self.assertEqual(path.read_bytes(), raw_before)

    def test_a_legacy_snapshot_without_unit_identity_loads_and_stays_legacy(self):
        legacy = self.snapshot.as_dict()
        legacy.pop("unit_registry")
        path = self._path()
        data = model_to_dict(_model())
        data[CODE_SNAPSHOT_KEY] = legacy                     # historical file: no digest key either
        self._write(path, data)
        model, block = read_project_document(path)
        self.assertEqual(block, legacy)
        parsed = CodeSnapshot.from_dict(block)
        self.assertEqual(parsed.unit_registry_status(REGISTRY.digest()), "legacy")
        self.assertEqual(parsed.digest(), CodeSnapshot.from_dict(legacy).digest())

    def test_a_project_file_with_no_snapshot_loads_and_is_legacy_unknown_in_provenance(self):
        path = self._path()
        save_project(_model(), path)
        model, block = read_project_document(path)
        self.assertIsNone(block)
        loaded = load_project_with_provenance(path)
        self.assertEqual(loaded.status, STATUS_LEGACY_UNKNOWN)
        self.assertIsNone(loaded.snapshot)


class MalformedRejectionTest(_FileCase):

    def test_a_non_object_block_is_rejected(self):
        path = self._path()
        data = model_to_dict(_model())
        data[CODE_SNAPSHOT_KEY] = ["not", "an", "object"]
        self._write(path, data)
        self._assert_rejected(path, "code_snapshot")

    def test_a_block_missing_a_required_field_is_rejected(self):
        path = self._saved_current()
        data = self._raw(path)
        del data[CODE_SNAPSHOT_KEY]["pins"]
        data.pop(CODE_SNAPSHOT_DIGEST_KEY, None)
        self._write(path, data)
        self._assert_rejected(path, "pins")

    def test_an_unknown_top_level_field_is_rejected_not_silently_ignored(self):
        path = self._saved_current()
        data = self._raw(path)
        data[CODE_SNAPSHOT_KEY]["injected"] = "x"
        data.pop(CODE_SNAPSHOT_DIGEST_KEY, None)
        self._write(path, data)
        self._assert_rejected(path, "ناشناخته")

    def test_a_pins_entry_of_the_wrong_shape_is_rejected(self):
        path = self._saved_current()
        data = self._raw(path)
        data[CODE_SNAPSHOT_KEY]["pins"] = [["only", "two"]]
        data.pop(CODE_SNAPSHOT_DIGEST_KEY, None)
        self._write(path, data)
        self._assert_rejected(path)


class TamperedIdentityTest(_FileCase):

    def _tamper(self, mutate):
        path = self._saved_current()
        data = self._raw(path)
        mutate(data[CODE_SNAPSHOT_KEY])
        data.pop(CODE_SNAPSHOT_DIGEST_KEY, None)       # the digest is not what is under test here
        self._write(path, data)
        return path

    def test_a_malformed_identity_hash_is_rejected(self):
        path = self._tamper(lambda b: b["unit_registry"].update(sha256="not-a-hash"))
        self._assert_rejected(path, "هش هویت واحد")

    def test_an_identity_with_an_extra_field_is_rejected(self):
        path = self._tamper(lambda b: b["unit_registry"].update(note="x"))
        self._assert_rejected(path, "unit_registry")

    def test_an_identity_for_another_schema_name_is_rejected(self):
        path = self._tamper(lambda b: b["unit_registry"].update(schema="some-other-schema"))
        self._assert_rejected(path, "طرح هویت واحد پشتیبانی نمی‌شود")


class DigestConsistencyTest(_FileCase):

    def test_a_correct_stored_digest_is_accepted(self):
        path = self._saved_current()
        data = self._raw(path)
        self.assertEqual(data[CODE_SNAPSHOT_DIGEST_KEY], self.snapshot.digest())
        read_project_document(path)

    def test_an_altered_stored_digest_is_rejected(self):
        path = self._saved_current()
        data = self._raw(path)
        data[CODE_SNAPSHOT_DIGEST_KEY] = "0" * 64
        self._write(path, data)
        self._assert_rejected(path, CODE_SNAPSHOT_DIGEST_KEY)

    def test_a_block_edited_after_saving_is_rejected_by_the_stored_digest(self):
        path = self._saved_current()
        data = self._raw(path)
        data[CODE_SNAPSHOT_KEY]["engine_version"] = data[CODE_SNAPSHOT_KEY]["engine_version"] + ".x"
        self._write(path, data)
        self._assert_rejected(path, CODE_SNAPSHOT_DIGEST_KEY)

    def test_a_digest_without_a_block_is_rejected(self):
        path = self._path()
        data = model_to_dict(_model())
        data[CODE_SNAPSHOT_DIGEST_KEY] = "0" * 64
        self._write(path, data)
        self._assert_rejected(path, "بدون")


class UnsupportedVersionTest(_FileCase):

    def test_an_unsupported_snapshot_schema_is_rejected(self):
        path = self._saved_current()
        data = self._raw(path)
        data[CODE_SNAPSHOT_KEY]["schema"] = 99
        data.pop(CODE_SNAPSHOT_DIGEST_KEY, None)
        self._write(path, data)
        self._assert_rejected(path, "schema")

    def test_an_unsupported_unit_identity_schema_version_is_rejected(self):
        path = self._saved_current()
        data = self._raw(path)
        data[CODE_SNAPSHOT_KEY]["unit_registry"]["schema_version"] = 2
        data.pop(CODE_SNAPSHOT_DIGEST_KEY, None)
        self._write(path, data)
        self._assert_rejected(path, "نسخهٔ طرح هویت واحد")


class AuthorisationNotImpliedTest(_FileCase):
    """A structurally valid snapshot is not authority. Every gate still runs on its own."""

    def test_a_valid_but_unauthorised_snapshot_loads_and_changes_no_pin_or_approval(self):
        path = self._saved_current()
        model, block = read_project_document(path)                 # loads: it is structurally valid
        self.assertIsNotNone(block)
        empty = ProjectCodePolicy("unpinned", self.policy.date_basis)
        self.assertEqual(empty.pins, {})
        self.assertEqual(empty.pin_approvals, {})

    def test_the_calculation_gate_still_refuses_an_unpinned_project_after_loading_a_snapshot(self):
        path = self._saved_current()
        read_project_document(path)
        empty = ProjectCodePolicy("unpinned", self.policy.date_basis)
        with self.assertRaises(Exception):
            DesignContext.from_project(empty, self.reg, "s4.code", METHOD_A)

    def test_a_pinned_project_keeps_its_own_verification_regardless_of_a_loaded_snapshot(self):
        path = self._saved_current()
        read_project_document(path)
        self.assertEqual(self.policy.verify_pins(self.reg), [])
        DesignContext.from_project(self.policy, self.reg, "s4.code", METHOD_A)


if __name__ == "__main__":
    unittest.main()
