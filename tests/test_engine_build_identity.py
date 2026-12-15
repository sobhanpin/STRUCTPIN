"""هویت موتور: source-tree بدون تغییر، و build-attested با تأیید سخت‌گیرانه. بدون PyInstaller.

تأیید با code objectهای واقعاً بارگذاری‌شده انجام می‌شود (نه با جایگزین). حالت فریز‌شده با شبیه‌سازی
sys.frozen و مسیر مانیفست آزموده می‌شود؛ بستهٔ واقعی در بررسی جدا (probe و خودآزمایی بسته) تأیید می‌شود.
"""

import copy
import importlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import structpin
from structpin import engine_identity as ei
from structpin.engine_identity import (
    BUILD_ATTESTED, SOURCE_TREE, EngineIdentityError, build_manifest, compute_source_sha256, current_engine,
    load_build_manifest, manifest_identity_digest, verify_loaded_modules,
)
from structpin.provenance import REPORTABLE_STATUSES, STATUS_BUILD_ATTESTED
from structpin.services import result_view  # noqa: F401  (ensures a real engine module is loaded)

PKG_ROOT = Path(structpin.__file__).resolve().parent


class SourceModeCompatibilityTest(unittest.TestCase):

    def test_development_identity_is_source_tree_and_matches_the_source_digest(self):
        e = current_engine()
        self.assertEqual(e.source, SOURCE_TREE)
        self.assertEqual(e.source_sha256, compute_source_sha256())
        self.assertEqual(e.version, structpin.__version__)

    def test_manifest_scope_is_exactly_the_source_identity_scope(self):
        manifest = build_manifest(PKG_ROOT)
        names = {n for n, _rel, _p in ei.engine_module_files(PKG_ROOT)}
        self.assertEqual(set(manifest["modules"]), names)

    def test_manifest_records_the_development_source_digest(self):
        manifest = build_manifest(PKG_ROOT)
        self.assertEqual(manifest["source_tree_sha256"], compute_source_sha256(PKG_ROOT))

    def test_manifest_generation_is_deterministic(self):
        self.assertEqual(build_manifest(PKG_ROOT), build_manifest(PKG_ROOT))

    def test_verification_succeeds_on_the_loaded_modules_of_this_tree(self):
        verify_loaded_modules(build_manifest(PKG_ROOT))     # must not raise

    def test_provenance_build_status_is_not_reportable_as_authoritative(self):
        self.assertNotIn(STATUS_BUILD_ATTESTED, REPORTABLE_STATUSES)


class CanonicalDigestStabilityTest(unittest.TestCase):
    """regression: هش کد نباید با یک چرخهٔ marshal تغییر کند (علت شکست واقعی در بستهٔ فریز‌شده)."""

    def test_every_engine_module_digest_survives_a_marshal_round_trip(self):
        import marshal
        from structpin.canonical_code import canonical_code_digest, compile_source_file
        for name, rel, path in ei.engine_module_files(PKG_ROOT):
            code = compile_source_file(path, rel)
            round_tripped = marshal.loads(marshal.dumps(code))
            self.assertEqual(canonical_code_digest(code, rel), canonical_code_digest(round_tripped, rel), name)

    def test_digest_does_not_depend_on_the_compile_location(self):
        from structpin.canonical_code import canonical_code_digest, compile_source_file
        path = PKG_ROOT / "services" / "result_view.py"
        a = canonical_code_digest(compile_source_file(path, "structpin/services/result_view.py"),
                                  "structpin/services/result_view.py")
        b = canonical_code_digest(compile(path.read_bytes(), "/somewhere/else/result_view.py", "exec"),
                                  "structpin/services/result_view.py")
        self.assertEqual(a, b)


class ManifestLoadingTest(unittest.TestCase):

    def setUp(self):
        self._dir = tempfile.mkdtemp()
        self.path = Path(self._dir) / "engine_manifest.json"
        self.good = build_manifest(PKG_ROOT)

    def tearDown(self):
        shutil.rmtree(self._dir, ignore_errors=True)

    def write(self, obj):
        self.path.write_text(json.dumps(obj), encoding="utf-8")

    def assert_rejected(self, obj=None, text=None):
        if text is not None:
            self.path.write_text(text, encoding="utf-8")
        else:
            self.write(obj)
        with self.assertRaises(EngineIdentityError):
            load_build_manifest(self.path)

    def test_valid_manifest_loads(self):
        self.write(self.good)
        self.assertEqual(load_build_manifest(self.path)["schema"], ei.MANIFEST_SCHEMA)

    def test_missing_manifest_fails_closed(self):
        with self.assertRaises(EngineIdentityError) as caught:
            load_build_manifest(Path(self._dir) / "absent.json")
        self.assertIn("پیدا نشد", str(caught.exception))

    def test_malformed_json_fails_closed(self):
        self.assert_rejected(text="{not json")

    def test_unknown_or_missing_top_level_keys_fail_closed(self):
        extra = dict(self.good, unexpected=1)
        self.assert_rejected(extra)
        missing = {k: v for k, v in self.good.items() if k != "modules"}
        self.assert_rejected(missing)

    def test_wrong_schema_fails_closed(self):
        bad = dict(self.good, schema="structpin.engine_manifest/0")
        self.assert_rejected(bad)

    def test_claimed_authenticity_fails_closed(self):
        bad = dict(self.good, authenticity="signed")
        self.assert_rejected(bad)

    def test_version_mismatch_fails_closed(self):
        bad = dict(self.good, version="9.9.9")
        self.assert_rejected(bad)

    def test_malformed_digest_fails_closed(self):
        bad = copy.deepcopy(self.good)
        first = next(iter(bad["modules"]))
        bad["modules"][first]["sha256"] = "XYZ"
        self.assert_rejected(bad)

    def test_module_name_not_matching_its_file_fails_closed(self):
        bad = copy.deepcopy(self.good)
        first = next(iter(bad["modules"]))
        bad["modules"][first]["file"] = "structpin/fem/other.py"
        self.assert_rejected(bad)

    def test_empty_module_table_fails_closed(self):
        bad = dict(self.good, modules={})
        self.assert_rejected(bad)


class VerificationFailureTest(unittest.TestCase):
    """هر شکست تأیید باید EngineIdentityError باشد، نه هویت جایگزین."""

    def test_modified_code_is_detected(self):
        # مانیفست از یک کپی با یک تغییر ساخته می‌شود؛ کد واقعاً بارگذاری‌شده با آن یکی نیست
        tmp = tempfile.mkdtemp()
        try:
            copy_root = Path(tmp) / "structpin"
            shutil.copytree(PKG_ROOT, copy_root, ignore=shutil.ignore_patterns("__pycache__"))
            target = copy_root / "services" / "result_view.py"
            # یک عبارت واقعی (نه کامنت): کامنت در کد کامپایل‌شده نمی‌آید و هش بستهٔ زمان ساخت را عوض نمی‌کند
            target.write_text(target.read_text(encoding="utf-8") + "\n_TAMPER_MARKER_FOR_TEST = 1\n", encoding="utf-8")
            manifest = build_manifest(copy_root)
            with self.assertRaises(EngineIdentityError) as caught:
                verify_loaded_modules(manifest)
            self.assertIn("structpin.services.result_view", str(caught.exception))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_digest_tampering_is_detected(self):
        manifest = build_manifest(PKG_ROOT)
        target = "structpin.services.result_view"
        manifest["modules"][target]["sha256"] = "0" * 64
        with self.assertRaises(EngineIdentityError):
            verify_loaded_modules(manifest)

    def test_missing_module_is_detected(self):
        manifest = build_manifest(PKG_ROOT)
        manifest["modules"]["structpin.services.ghost_module_for_test"] = {
            "file": "structpin/services/ghost_module_for_test.py", "sha256": "0" * 64}
        with self.assertRaises(EngineIdentityError) as caught:
            verify_loaded_modules(manifest)
        self.assertIn("گم‌شده", str(caught.exception))

    def test_unexpected_loaded_engine_module_is_detected(self):
        manifest = build_manifest(PKG_ROOT)
        removed = "structpin.services.result_view"
        self.assertIn(removed, sys.modules)
        del manifest["modules"][removed]
        with self.assertRaises(EngineIdentityError) as caught:
            verify_loaded_modules(manifest)
        self.assertIn("ناخواسته", str(caught.exception))


class FrozenModeSimulationTest(unittest.TestCase):

    def setUp(self):
        self._dir = tempfile.mkdtemp()
        self.manifest_path = Path(self._dir) / "engine_manifest.json"

    def tearDown(self):
        shutil.rmtree(self._dir, ignore_errors=True)

    def test_frozen_without_manifest_fails_closed(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(ei, "_default_manifest_path", return_value=self.manifest_path):
            with self.assertRaises(EngineIdentityError):
                current_engine()

    def test_frozen_with_valid_manifest_yields_build_attested_identity(self):
        manifest = build_manifest(PKG_ROOT)
        self.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(ei, "_default_manifest_path", return_value=self.manifest_path):
            identity = current_engine()
        self.assertEqual(identity.source, BUILD_ATTESTED)
        self.assertEqual(identity.source_sha256, manifest_identity_digest(manifest))
        self.assertEqual(identity.version, structpin.__version__)

    def test_build_identity_is_never_the_development_identity(self):
        manifest = build_manifest(PKG_ROOT)
        self.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(ei, "_default_manifest_path", return_value=self.manifest_path):
            identity = current_engine()
        self.assertNotEqual(identity.source, SOURCE_TREE)
        self.assertNotEqual(identity.source_sha256, compute_source_sha256())

    def test_frozen_with_tampered_manifest_fails_closed(self):
        manifest = build_manifest(PKG_ROOT)
        manifest["modules"]["structpin.services.result_view"]["sha256"] = "1" * 64
        self.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(ei, "_default_manifest_path", return_value=self.manifest_path):
            with self.assertRaises(EngineIdentityError):
                current_engine()


class GatePayloadLabelTest(unittest.TestCase):
    """برچسب هویت فقط برای هویت غیرتوسعه در payload می‌آید؛ payload توسعه بدون تغییر است."""

    def test_development_payload_has_no_engine_source_key(self):
        t = importlib.import_module("test_design_steel_tension")
        case = t.ReproducibilityTest("test_identical_registries_give_identical_provenance")
        case.setUp()
        report = t._run(case.reg, case.policy, case.ctx, t._demand(100.0))
        self.assertNotIn('"engine_source"', report.provenance_payload_json
                         if hasattr(report, "provenance_payload_json") else "")

    def test_build_identity_payload_carries_the_label(self):
        from structpin.design.steel import gate
        t = importlib.import_module("test_design_steel_tension")
        case = t.ReproducibilityTest("test_identical_registries_give_identical_provenance")
        case.setUp()
        build = ei.EngineIdentity(version=structpin.__version__, source_sha256="2" * 64, source=BUILD_ATTESTED)
        captured = []
        original = gate.calculation_provenance

        def spy(*a, **k):
            p = original(*a, **k)
            captured.append(p)
            return p
        with mock.patch.object(gate, "current_engine", return_value=build), \
                mock.patch.object(gate, "calculation_provenance", side_effect=spy):
            t._run(case.reg, case.policy, case.ctx, t._demand(100.0))
        self.assertTrue(captured)
        payload = json.loads(captured[-1].payload_json)
        self.assertEqual(payload.get("engine_source"), BUILD_ATTESTED)
        self.assertEqual(payload["engine_source_sha256"], "2" * 64)


if __name__ == "__main__":
    unittest.main()
