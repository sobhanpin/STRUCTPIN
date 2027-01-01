"""بررسی‌های ایستای بسته‌بندی: مجوزها، دارایی‌ها، نصاب، گردش‌کار CI، و خودآزمایی در حالت منبع.

این آزمون‌ها بسته را نمی‌سازند؛ ساخت PyInstaller و اجرای بستهٔ ساخته‌شده در packaging/check_package.py و
گردش‌کار ویندوز انجام می‌شود.
"""

import importlib.util
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class LicenseBundleTest(unittest.TestCase):

    def test_license_manifest_and_bundled_files_are_consistent(self):
        checker = _load("check_licenses", "packaging/check_licenses.py")
        self.assertEqual(checker.problems(), [])

    def test_lgpl_text_and_notice_are_bundled(self):
        lic = ROOT / "src" / "structpin" / "assets" / "licenses"
        text = (lic / "LGPL-3.0.txt").read_text(encoding="utf-8", errors="replace")
        self.assertIn("GNU LESSER GENERAL PUBLIC LICENSE", text)
        self.assertIn("Version 3, 29 June 2007", text)
        notice = (lic / "NOTICE.txt").read_text(encoding="utf-8")
        for component in ("PySide6", "python-bidi", "reportlab", "arabic-reshaper", "pillow", "DejaVu"):
            self.assertIn(component, notice)

    def test_manifest_hashes_match_files(self):
        import hashlib
        import json
        lic = ROOT / "src" / "structpin" / "assets" / "licenses"
        manifest = json.loads((lic / "MANIFEST.json").read_text(encoding="utf-8"))
        for entry in manifest["entries"]:
            digest = hashlib.sha256((lic / entry["file"]).read_bytes()).hexdigest()
            self.assertEqual(digest, entry["sha256"], entry["file"])


class AssetsTest(unittest.TestCase):

    def test_dejavu_fonts_are_bundled_as_real_truetype_files(self):
        fonts = ROOT / "src" / "structpin" / "assets" / "fonts"
        for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
            data = (fonts / name).read_bytes()
            self.assertGreater(len(data), 100_000, name)
            self.assertIn(data[:4], (b"\x00\x01\x00\x00", b"true"), name)

    def test_resource_path_resolves_inside_source_package_when_not_frozen(self):
        from structpin.resources import bundled_fonts_dir, package_root
        self.assertFalse(getattr(sys, "frozen", False))
        self.assertEqual(package_root(), (ROOT / "src" / "structpin").resolve())
        self.assertTrue((bundled_fonts_dir() / "DejaVuSans.ttf").is_file())

    def test_pdf_renderer_searches_bundled_fonts_first(self):
        from structpin.reporting import pdf_report
        candidates = pdf_report._font_candidates()
        from structpin.resources import bundled_fonts_dir
        self.assertEqual(candidates[0], str(bundled_fonts_dir()))


class PackagingFilesTest(unittest.TestCase):

    def test_spec_bundles_assets_and_data_of_shaping_and_report_libraries(self):
        spec = (ROOT / "packaging" / "structpin.spec").read_text(encoding="utf-8")
        for needle in ("structpin\", \"assets", "collect_data_files(\"bidi\")",
                       "collect_data_files(\"arabic_reshaper\")", "collect_data_files(\"reportlab\")",
                       "console=False"):
            self.assertIn(needle.replace('\\"', '"'), spec.replace('\\"', '"'))

    def test_installer_is_per_user_ascii_and_versioned_by_define(self):
        iss = (ROOT / "installer" / "STRUCTPIN.iss").read_bytes()
        text = iss.decode("utf-8-sig")
        self.assertTrue(all(ord(c) < 128 for c in text), "installer script must be ASCII-only")
        self.assertIn("PrivilegesRequired=lowest", text)
        self.assertIn("#ifndef MyAppVersion", text)
        self.assertIn("InfoBeforeFile=..\\packaging\\NOTICE-installer.txt", text)
        self.assertIn("UninstallDisplayIcon", text)

    def test_installer_notice_is_utf8_with_bom_and_names_licences(self):
        raw = (ROOT / "packaging" / "NOTICE-installer.txt").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn("LGPL", raw.decode("utf-8-sig"))

    def test_app_version_matches_installer_default_version(self):
        init = (ROOT / "src" / "structpin" / "__init__.py").read_text(encoding="utf-8")
        version = re.search(r'__version__\s*=\s*"([^"]+)"', init).group(1)
        iss = (ROOT / "installer" / "STRUCTPIN.iss").read_text(encoding="utf-8-sig")
        self.assertIn(f'#define MyAppVersion "{version}"', iss)


    def test_packaged_selftest_is_headless_and_gui_launch_is_checked_separately(self):
        checker = (ROOT / "packaging" / "check_package.py").read_text(encoding="utf-8")
        workflow = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")
        self.assertIn('"--no-gui"', checker)
        self.assertIn('Start-Process -FilePath $exe -PassThru', workflow)
        self.assertIn('Start-Sleep -Seconds 15', workflow)


class WindowsWorkflowTest(unittest.TestCase):

    def setUp(self):
        self.text = (ROOT / ".github" / "workflows" / "windows-build.yml").read_text(encoding="utf-8")

    def test_runs_on_a_windows_runner_with_pinned_python(self):
        self.assertIn("runs-on: windows-latest", self.text)
        self.assertIn('python-version: "3.12"', self.text)

    def test_windows_suite_uses_bounded_diagnostic_runner(self):
        runner = (ROOT / "packaging" / "run_tests.py").read_text(encoding="utf-8")
        self.assertIn("dump_traceback_later(300, repeat=True)", runner)
        self.assertIn('start_dir=str(ROOT / "tests")', runner)
        self.assertNotIn("top_level_dir=", runner)
        self.assertIn("timeout-minutes: 30", self.text)
        self.assertIn("packaging/run_tests.py", self.text)

    def test_runs_full_tests_with_pyside6_offscreen_and_verifies_installed_app(self):
        for needle in ("requirements-test.txt", "QT_QPA_PLATFORM: offscreen", "packaging/run_tests.py",
                       "packaging/check_package.py", "/VERYSILENT", "--selftest",
                       "unins000.exe", "installer/output"):
            self.assertIn(needle, self.text)


class SourceSelftestTest(unittest.TestCase):

    def setUp(self):
        try:
            import reportlab  # noqa: F401
            import arabic_reshaper  # noqa: F401
            import bidi.algorithm  # noqa: F401
        except ImportError:
            self.skipTest("گزارش PDF نیاز به reportlab و شکل‌دهی فارسی دارد (venv)")

    def test_source_selftest_passes_without_gui(self):
        from structpin.selftest import run_selftest
        report = run_selftest(with_gui=False)
        failed = [c for c in report["checks"] if not c["ok"]]
        self.assertEqual(failed, [], failed)
        self.assertFalse(report["frozen"])
        names = [c["check"] for c in report["checks"]]
        for expected in ("analysis", "json_round_trip", "csv_round_trip", "pdf_persian",
                         "fonts_bundled", "licenses_bundled", "gui_window"):
            self.assertIn(expected, names)


if __name__ == "__main__":
    unittest.main()
