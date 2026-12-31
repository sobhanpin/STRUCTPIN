"""S1 tests: engine identity, snapshot date basis, result provenance, project-file migration.

All registry data here is synthetic and labelled "[تست]". The verified/official flags are
set only to exercise the validation logic; no code value, coefficient or edition is claimed.
"""

import ast
import dataclasses
import inspect
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import structpin
from structpin import engine_identity as eid
from structpin.codes import (
    CodeRegistry, CodeSnapshot, LifecycleStatus, ParameterRecord,
    ProjectCodePolicy, SourceRef, compare_snapshots,
)
from structpin.codes.registry import RegistryError
from structpin.engine_identity import EngineIdentityError, compute_source_sha256, current_engine
from structpin.model.structural_model import StructuralModel
from structpin.provenance import (
    STATUS_AUTHORITATIVE, STATUS_CALLER_DECLARED, STATUS_LEGACY_UNKNOWN, STATUS_NO_SNAPSHOT,
    ProvenanceError, ProvenancedResult, legacy_provenance, load_project_with_provenance,
    verify_provenance, wrap_result,
)
from structpin.services.project_io import (
    ProjectFileError, model_to_dict, read_project_document, save_project,
)

SRC = Path(__file__).resolve().parents[1] / "src"
ENGINE_DIRS = ("fem", "model", "services", "codes", "design")

import codes_fixtures as fx

SRC_OK = SourceRef(authority=fx.TEST_AUTHORITY, title="[تست] سند ساختگی",
                   authority_kind="official", notification_no="TEST-1",
                   notification_date="2030-02-01", url="https://example.invalid/s1",
                   file_sha256=fx.HASH_SRC)
SRC_AMD = SourceRef(authority=fx.TEST_AUTHORITY, title="[تست] اصلاحیهٔ ساختگی",
                    authority_kind="official", notification_no="TEST-2",
                    notification_date="2030-04-01", url="https://example.invalid/s1-amd",
                    file_sha256=fx.HASH_ALT)


def _activate(reg, code, edition, source):
    fx.activate(reg, code, edition, actor="tester", content=fx.content_for(source.file_sha256))


def _registry(eff="2030-03-01", issued="2030-02-01", published="2030-01-15", until="",
              amendment=None, activate_amendment=True):
    reg = CodeRegistry()
    reg.add_family("s1.code", "IR", "[تست] خانواده", "[تست] نهاد")
    reg.add_edition("s1.code", "s1.code.ed1", "[تست] ویرایش ۱", "edition",
                    published_date=published, issued_date=issued, effective_from=eff,
                    effective_until=until, source=SRC_OK, is_test_data=False)
    reg.add_parameter("s1.code", "s1.code.ed1", ParameterRecord(
        param_id="s1.v", clause_ref="[تست] بند", value=1.0, unit="-", is_test_data=False))
    _activate(reg, "s1.code", "s1.code.ed1", SRC_OK)
    if amendment is not None:
        reg.add_edition("s1.code", "s1.code.ed1a", "[تست] اصلاحیه", "amendment",
                        parent_id="s1.code.ed1", published_date=amendment["published"],
                        issued_date=amendment["issued"], effective_from=amendment["eff"],
                        source=SRC_AMD, is_test_data=False)
        reg.add_parameter("s1.code", "s1.code.ed1a", ParameterRecord(
            param_id="s1.a", clause_ref="[تست] بند اصلاحیه", value=2.0, unit="-", is_test_data=False))
        if activate_amendment:
            _activate(reg, "s1.code", "s1.code.ed1a", SRC_AMD)
    return reg


AMD = {"published": "2030-03-20", "issued": "2030-04-01", "eff": "2030-04-15"}


def _snapshot(reg=None, basis="2030-06-01"):
    reg = reg or _registry()
    policy = ProjectCodePolicy("S1P", basis)
    fx.pin(policy, reg, "s1.code", "s1.code.ed1", actor="u")
    return policy.authoritative_snapshot(reg)


class EngineIdentityTest(unittest.TestCase):

    def test_version_is_the_package_version(self):
        eng = current_engine()
        self.assertEqual(eng.version, structpin.__version__)
        self.assertEqual(eng.source, "source-tree")
        self.assertRegex(eng.source_sha256, r"^[0-9a-f]{64}$")

    def test_identity_is_deterministic(self):
        self.assertEqual(current_engine(), current_engine())

    def test_current_engine_takes_no_caller_input(self):
        self.assertEqual(list(inspect.signature(current_engine).parameters), [])
        with self.assertRaises(TypeError):
            current_engine(version="9.9")

    def _copy_engine(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        for name in ENGINE_DIRS:
            shutil.copytree(SRC / "structpin" / name, tmp / name,
                            ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(SRC / "structpin" / "__init__.py", tmp / "__init__.py")
        return tmp

    def test_digest_changes_when_calculation_source_changes(self):
        root = self._copy_engine()
        before = compute_source_sha256(root)
        target = root / "fem" / "linalg.py"
        target.write_text(target.read_text(encoding="utf-8") + "\n# mutation\n", encoding="utf-8")
        self.assertNotEqual(before, compute_source_sha256(root))

    def test_digest_ignores_line_ending_style(self):
        root = self._copy_engine()
        before = compute_source_sha256(root)
        target = root / "codes" / "records.py"
        text = target.read_text(encoding="utf-8").replace("\r\n", "\n")
        target.write_text(text.replace("\n", "\r\n"), encoding="utf-8", newline="")
        self.assertEqual(before, compute_source_sha256(root))

    def test_digest_excludes_ui_on_purpose(self):
        root = self._copy_engine()
        before = compute_source_sha256(root)
        (root / "ui").mkdir()
        (root / "ui" / "new.py").write_text("x = 1\n", encoding="utf-8")
        self.assertEqual(before, compute_source_sha256(root))

    def test_missing_engine_directory_refused(self):
        root = self._copy_engine()
        shutil.rmtree(root / "design")
        with self.assertRaises(EngineIdentityError):
            compute_source_sha256(root)

    def test_packaged_build_refused_instead_of_invented(self):
        with mock.patch.object(sys, "frozen", True, create=True):
            with self.assertRaises(EngineIdentityError):
                current_engine()

    def test_invalid_version_refused(self):
        with mock.patch.object(structpin, "__version__", "not-a-version"):
            with self.assertRaises(EngineIdentityError):
                current_engine()

    def test_version_sources_agree(self):
        from structpin.ui import UI_PACKAGE_VERSION
        installer = (SRC.parent / "installer" / "STRUCTPIN.iss").read_text(encoding="utf-8")
        match = re.search(r'#define MyAppVersion "([^"]+)"', installer)
        self.assertIsNotNone(match)
        self.assertEqual(UI_PACKAGE_VERSION, structpin.__version__)
        self.assertEqual(match.group(1), structpin.__version__)


class SnapshotDateBasisTest(unittest.TestCase):

    def test_authoritative_snapshot_records_engine_and_date_basis(self):
        snap = _snapshot()
        self.assertEqual(snap.engine_source, "source-tree")
        self.assertEqual(snap.engine_version, structpin.__version__)
        self.assertEqual(snap.engine_source_sha256, current_engine().source_sha256)
        self.assertEqual(snap.date_basis, "2030-06-01")

    def test_pin_window_keeps_publication_issuance_effective_and_assessment_separate(self):
        snap = _snapshot()
        window = json.loads(snap.pin_windows[0])
        self.assertEqual(window["published_date"], "2030-01-15")
        self.assertEqual(window["issued_date"], "2030-02-01")
        self.assertEqual(window["effective_from"], "2030-03-01")
        self.assertEqual(snap.date_basis, "2030-06-01")
        self.assertTrue(window["in_force_on_basis"])
        self.assertEqual(len({window["published_date"], window["issued_date"],
                              window["effective_from"], snap.date_basis}), 4)

    def test_pin_refused_when_assessment_is_after_effective_until(self):
        """S4 (G-06): the pin itself enforces the in-force rule. This pre-S4 gap is closed."""
        reg = _registry(until="2030-05-01")
        policy = ProjectCodePolicy("S1P", "2030-06-01")
        with self.assertRaises(RegistryError):
            fx.pin(policy, reg, "s1.code", "s1.code.ed1", actor="u")

    def test_invalid_date_basis_refused(self):
        """An invalid basis is refused by pin (S4) and, after a valid pin, by the snapshot."""
        for bad in ("2030/06/01", "", "2030-13-01", 20300601):
            with self.subTest(bad=bad):
                reg = _registry()
                with self.assertRaises(RegistryError):
                    fx.pin(ProjectCodePolicy("S1P", bad), reg, "s1.code", "s1.code.ed1", actor="u")
                policy = ProjectCodePolicy("S1P", "2030-06-01")
                fx.pin(policy, reg, "s1.code", "s1.code.ed1", actor="u")
                policy.date_basis = bad
                with self.assertRaises(RegistryError):
                    policy.authoritative_snapshot(reg)

    def test_issuance_after_effective_date_refused_at_snapshot(self):
        # G-15: the inconsistency is material for activation, so it is refused on the path to a snapshot
        # (at activation, the earliest point the owner rule allows); no snapshot can be taken for it.
        with self.assertRaises(RegistryError):
            _snapshot(_registry(issued="2030-04-01", eff="2030-03-01"))

    def test_publication_after_issuance_refused_at_snapshot(self):
        # G-15: refused on the path to a snapshot (at activation, the earliest point); see the G-15 tests.
        with self.assertRaises(RegistryError):
            _snapshot(_registry(published="2030-03-01", issued="2030-02-01"))

    def test_changing_effective_date_changes_snapshot_identity(self):
        a = _snapshot(_registry(eff="2030-03-01"))
        b = _snapshot(_registry(eff="2030-03-05"))
        self.assertNotEqual(a.digest(), b.digest())
        self.assertTrue(any(d[0] == "pin_windows" for d in compare_snapshots(a, b)))

    def test_changing_amendment_metadata_changes_snapshot_identity(self):
        a = _snapshot(_registry(amendment=dict(AMD, eff="2030-04-15")))
        b = _snapshot(_registry(amendment=dict(AMD, eff="2030-05-01")))
        self.assertNotEqual(a.digest(), b.digest())

    def test_unverified_amendment_is_not_recorded_as_in_force(self):
        snap = _snapshot(_registry(amendment=AMD, activate_amendment=False))
        self.assertEqual(json.loads(snap.pin_windows[0])["amendments_in_force"], [])

    def test_verified_amendment_in_force_is_recorded(self):
        snap = _snapshot(_registry(amendment=AMD))
        amendments = json.loads(snap.pin_windows[0])["amendments_in_force"]
        self.assertEqual([a["edition_id"] for a in amendments], ["s1.code.ed1a"])

    def test_snapshot_identity_stable_across_calls(self):
        reg = _registry()
        policy = ProjectCodePolicy("S1P", "2030-06-01")
        fx.pin(policy, reg, "s1.code", "s1.code.ed1", actor="u")
        first, second = policy.authoritative_snapshot(reg), policy.authoritative_snapshot(reg)
        self.assertEqual(first.digest(), second.digest())

    def test_legacy_snapshot_is_labelled_caller_declared(self):
        reg = _registry()
        policy = ProjectCodePolicy("S1P", "2030-06-01")
        fx.pin(policy, reg, "s1.code", "s1.code.ed1", actor="u")
        legacy = policy.snapshot(reg, engine_version="9.9")
        self.assertEqual(legacy.engine_source, "caller-declared")
        self.assertEqual(legacy.date_basis, "")


class CallerCannotOverrideEngineTest(unittest.TestCase):

    def test_authoritative_snapshot_has_no_engine_parameter(self):
        params = list(inspect.signature(ProjectCodePolicy.authoritative_snapshot).parameters)
        self.assertEqual(params, ["self", "registry", "overrides"])

    def test_authoritative_snapshot_rejects_engine_arguments(self):
        policy = ProjectCodePolicy("S1P", "2030-06-01")
        fx.pin(policy, _registry(), "s1.code", "s1.code.ed1", actor="u")
        with self.assertRaises(TypeError):
            policy.authoritative_snapshot(_registry(), engine_version="9.9")
        with self.assertRaises(TypeError):
            policy.authoritative_snapshot(_registry(), engine_source_sha256="0" * 64)

    def test_caller_value_never_becomes_the_provenance_engine(self):
        reg = _registry()
        policy = ProjectCodePolicy("S1P", "2030-06-01")
        fx.pin(policy, reg, "s1.code", "s1.code.ed1", actor="u")
        legacy = policy.snapshot(reg, engine_version="9.9")
        wrapped = wrap_result({"v": 1}, result_kind="t", method="m", configuration={},
                              input_document={}, snapshot=legacy, assessment_date="2030-06-01")
        self.assertEqual(wrapped.provenance.status, STATUS_CALLER_DECLARED)
        self.assertEqual(wrapped.provenance.engine["version"], structpin.__version__)
        self.assertNotEqual(wrapped.provenance.engine["version"], "9.9")

    def test_snapshot_claiming_authoritative_but_from_other_engine_refused(self):
        good = _snapshot()
        forged = dataclasses.replace(good, engine_source_sha256="f" * 64)
        with self.assertRaises(ProvenanceError):
            wrap_result({"v": 1}, result_kind="t", method="m", configuration={},
                        input_document={}, snapshot=forged)


class SnapshotSerializationTest(unittest.TestCase):

    def test_round_trip_preserves_identity(self):
        snap = _snapshot(_registry(amendment=AMD))
        restored = CodeSnapshot.from_dict(snap.as_dict())
        self.assertEqual(restored.digest(), snap.digest())
        self.assertEqual(restored.pin_windows, snap.pin_windows)

    def test_as_dict_keeps_legacy_keys(self):
        d = _snapshot().as_dict()
        for key in ("pins", "engine_version", "computed_at", "overrides"):
            self.assertIn(key, d)

    def _base(self):
        return json.loads(json.dumps(_snapshot().as_dict()))

    def test_malformed_blocks_rejected(self):
        cases = {
            "not an object": [],
            "missing date_basis": {k: v for k, v in self._base().items() if k != "date_basis"},
            "schema 2": dict(self._base(), schema=2),
            "schema bool": dict(self._base(), schema=True),
            "bad pin shape": dict(self._base(), pins=[["a", "b"]]),
            "bad pin hash": dict(self._base(), pins=[["a", "b", "x", "y"]]),
            "unknown engine source": dict(self._base(), engine_source="magic"),
            "bad engine hash": dict(self._base(), engine_source_sha256="xyz"),
            "bad date basis": dict(self._base(), date_basis="2030-99-01"),
            "pin_windows not objects": dict(self._base(), pin_windows=["x"]),
            "authoritative without hash": dict(self._base(), engine_source_sha256=""),
        }
        for name, data in cases.items():
            with self.subTest(name):
                with self.assertRaises(RegistryError):
                    CodeSnapshot.from_dict(data)


class ResultProvenanceTest(unittest.TestCase):

    CONFIG = {"n_points": 20, "solver": "dense"}
    INPUT = {"schema_version": 1, "name": "demo"}

    def _wrap(self, result=None, **kw):
        result = {"ux": 1.5, "ok": True} if result is None else result
        args = dict(result_kind="frame_analysis", method="linear_static",
                    configuration=self.CONFIG, input_document=self.INPUT)
        if kw.get("snapshot") is None:
            args["assessment_date"] = "2030-06-01"   # no snapshot: the date must be supplied
        args.update(kw)
        return wrap_result(result, **args)

    def test_authoritative_result_records_every_provenance_field(self):
        snap = _snapshot()
        wrapped = self._wrap(snapshot=snap)
        p = wrapped.provenance
        self.assertEqual(p.status, STATUS_AUTHORITATIVE)
        self.assertEqual(p.engine["version"], structpin.__version__)
        self.assertEqual(p.engine["source_sha256"], current_engine().source_sha256)
        self.assertEqual(p.snapshot_sha256, snap.digest())
        self.assertEqual(p.snapshot["date_basis"], "2030-06-01")
        self.assertEqual(p.assessment_date, "2030-06-01")
        self.assertEqual(p.method, "linear_static")
        self.assertEqual(p.configuration, self.CONFIG)
        self.assertRegex(p.input_sha256, r"^[0-9a-f]{64}$")
        self.assertRegex(p.payload_sha256, r"^[0-9a-f]{64}$")

    def test_untouched_result_verifies(self):
        self.assertTrue(self._wrap(snapshot=_snapshot()).verify())

    def test_payload_tamper_detected(self):
        payload = {"ux": 1.5}
        wrapped = self._wrap(payload)
        payload["ux"] = 2.5
        with self.assertRaises(ProvenanceError):
            wrapped.verify()

    def test_provenance_field_tamper_detected(self):
        wrapped = self._wrap(snapshot=_snapshot())
        forged = dataclasses.replace(wrapped.provenance, method="another_method")
        with self.assertRaises(ProvenanceError):
            verify_provenance(forged)

    def test_provenance_record_is_immutable(self):
        wrapped = self._wrap()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            wrapped.provenance.method = "x"
        with self.assertRaises(dataclasses.FrozenInstanceError):
            wrapped.result = None

    def test_recorded_at_is_not_part_of_identity(self):
        a = self._wrap(recorded_at="2030-01-01T00:00:00Z")
        b = self._wrap(recorded_at="2031-06-01T12:00:00Z")
        self.assertEqual(a.provenance.digest, b.provenance.digest)

    def test_method_or_configuration_change_changes_identity(self):
        base = self._wrap().provenance.digest
        self.assertNotEqual(base, self._wrap(method="other").provenance.digest)
        self.assertNotEqual(base, self._wrap(configuration={"n_points": 21, "solver": "dense"})
                            .provenance.digest)

    def test_snapshot_date_disagreeing_with_assessment_refused(self):
        with self.assertRaises(ProvenanceError):
            self._wrap(snapshot=_snapshot(), assessment_date="2031-01-01")

    def test_no_snapshot_status_and_required_assessment_date(self):
        with self.assertRaises(ProvenanceError):
            self._wrap(assessment_date=None)
        wrapped = self._wrap(assessment_date="2030-06-01")
        self.assertEqual(wrapped.provenance.status, STATUS_NO_SNAPSHOT)
        self.assertEqual(wrapped.provenance.snapshot, None)
        self.assertEqual(wrapped.provenance.snapshot_sha256, "")

    def test_non_finite_and_unsupported_payloads_refused(self):
        with self.assertRaises(ProvenanceError):
            self._wrap({"x": float("nan")}, assessment_date="2030-06-01")
        with self.assertRaises(ProvenanceError):
            self._wrap({"x": object()}, assessment_date="2030-06-01")

    def test_legacy_provenance_invents_nothing(self):
        legacy = legacy_provenance({"ux": 1.0}, result_kind="frame_analysis", method="unknown",
                                   configuration={}, reason="computed before S1")
        p = legacy.provenance
        self.assertEqual(p.status, STATUS_LEGACY_UNKNOWN)
        self.assertEqual(p.engine, {"status": "unknown", "reason": "computed before S1"})
        self.assertIsNone(p.snapshot)
        self.assertEqual(p.assessment_date, "")
        self.assertEqual(p.input_sha256, "")
        self.assertTrue(legacy.verify())

    def test_legacy_requires_a_reason(self):
        with self.assertRaises(ProvenanceError):
            legacy_provenance({}, result_kind="k", method="m", configuration={}, reason="")

    def test_real_analysis_report_is_provenanced(self):
        from structpin.services.analysis_service import AnalysisReport
        report = AnalysisReport(displacements={}, reactions={}, member_end_actions={},
                                internal_forces={}, n_points=2)
        wrapped = wrap_result(report, result_kind="frame_analysis", method="linear_static",
                              configuration={"n_points": 2}, input_document=self.INPUT,
                              assessment_date="2030-06-01")
        self.assertTrue(wrapped.verify())


class ProjectFileProvenanceTest(unittest.TestCase):

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.model = StructuralModel("S1 project")

    def _path(self, name="p.json"):
        return self.dir / name

    def test_save_without_snapshot_is_byte_identical_to_pre_s1_format(self):
        path = self._path()
        save_project(self.model, path)
        expected = json.dumps(model_to_dict(self.model), ensure_ascii=False, indent=2, allow_nan=False)
        self.assertEqual(path.read_text(encoding="utf-8"), expected)

    def test_legacy_file_loads_with_explicit_legacy_status(self):
        path = self._path()
        save_project(self.model, path)
        loaded = load_project_with_provenance(path)
        self.assertEqual(loaded.status, STATUS_LEGACY_UNKNOWN)
        self.assertIsNone(loaded.snapshot)
        self.assertFalse(loaded.engine_matches_current)
        self.assertEqual(loaded.model.name, "S1 project")

    def test_handwritten_legacy_json_without_block_loads(self):
        path = self._path()
        path.write_text(json.dumps(model_to_dict(self.model)), encoding="utf-8")
        self.assertEqual(load_project_with_provenance(path).status, STATUS_LEGACY_UNKNOWN)

    def test_snapshot_block_round_trip_matches_current_engine(self):
        path = self._path()
        snap = _snapshot()
        save_project(self.model, path, code_snapshot=snap.as_dict())
        loaded = load_project_with_provenance(path)
        self.assertEqual(loaded.status, STATUS_AUTHORITATIVE)
        self.assertTrue(loaded.engine_matches_current)
        self.assertEqual(loaded.snapshot.digest(), snap.digest())

    def test_loader_used_by_ui_still_returns_model(self):
        path = self._path()
        save_project(self.model, path, code_snapshot=_snapshot().as_dict())
        from structpin.services.project_io import load_project
        self.assertEqual(load_project(path).name, "S1 project")

    def test_non_object_block_rejected(self):
        path = self._path()
        data = model_to_dict(self.model)
        data["code_snapshot"] = []
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ProjectFileError):
            read_project_document(path)

    def test_malformed_block_is_rejected_not_ignored(self):
        path = self._path()
        data = model_to_dict(self.model)
        data["code_snapshot"] = {"schema": 1}
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ProvenanceError):
            load_project_with_provenance(path)

    def test_save_rejects_non_object_snapshot(self):
        with self.assertRaises(ProjectFileError):
            save_project(self.model, self._path(), code_snapshot=["not", "a", "dict"])

    def test_file_schema_version_unchanged(self):
        from structpin.services.project_io import SCHEMA_VERSION
        self.assertEqual(SCHEMA_VERSION, 1)


class ProductionIsolationTest(unittest.TestCase):
    """The S1 isolation boundary, as narrowed by G-09 (Phase 0b).

    fem, ui and model: no code system, design, provenance or engine-identity import (unchanged from S1).
    services: may import only the calculation gate structpin.design.steel.gate, which is the sanctioned
    G-09 boundary. It may not import provenance, engine identity, or the code packages directly.
    """

    FORBIDDEN = ("structpin.provenance", "structpin.engine_identity",
                 "structpin.codes", "structpin.design")
    SCOPES = ("fem", "services", "ui", "model")
    SANCTIONED = {"services": ("structpin.design.steel", "structpin.design.concrete")}

    def _imports(self, path):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                names.add(node.module)
                names.update(f"{node.module}.{a.name}" for a in node.names)
        return names

    def test_no_calculation_or_ui_module_imports_s1_code(self):
        offenders = []
        for scope in self.SCOPES:
            allowed = self.SANCTIONED.get(scope, ())
            for path in (SRC / "structpin" / scope).rglob("*.py"):
                for name in self._imports(path):
                    if any(name == a or name.startswith(a + ".") for a in allowed):
                        continue
                    if any(name == f or name.startswith(f + ".") for f in self.FORBIDDEN):
                        offenders.append(f"{path.relative_to(SRC).as_posix()}: {name}")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
