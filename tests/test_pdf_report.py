"""گزارش PDF: تولید، محتوای استخراج‌شده، Persian، و رد نتیجهٔ قدیمی. نیاز به reportlab و pypdf (venv)."""

import os
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
from full_fixture import full_model  # noqa: E402

try:
    import arabic_reshaper  # noqa: F401
    import bidi.algorithm  # noqa: F401
    import pypdf
    from structpin.reporting import pdf_report
    from structpin.services.engineering_report import build_report
    HAVE = True
except ImportError:
    HAVE = False


def _text(path):
    """متن استخراج‌شده با NFKC نرمال می‌شود: شکل‌های نمایشی عربی به حروف پایه برمی‌گردند."""
    import unicodedata
    reader = pypdf.PdfReader(path)
    raw = "\n".join(page.extract_text() or "" for page in reader.pages)
    return unicodedata.normalize("NFKC", raw), len(reader.pages)


@unittest.skipUnless(HAVE, "reportlab/pypdf نصب نیست (اجرا با venv_gui)")
class PdfReportTest(unittest.TestCase):

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.out = os.path.join(self._dir.name, "report.pdf")

    def tearDown(self):
        self._dir.cleanup()

    def render(self, project):
        pdf_report.render_pdf(build_report(project), self.out)
        with open(self.out, "rb") as fh:
            head = fh.read(5)
        self.assertEqual(head, b"%PDF-")
        return _text(self.out)

    def test_verified_report_is_a_real_multipage_pdf_with_core_sections(self):
        p = full_model()
        p.analyze()
        text, pages = self.render(p)
        self.assertGreater(pages, 5)
        for needle in ("ux (m)", "NOT_VERIFIABLE", "ULS"):
            self.assertIn(needle, text)

    def test_envelope_section_heading_is_rendered_in_persian(self):
        p = full_model()
        p.analyze()
        text, _ = self.render(p)
        self.assertIn("پوشش نیاز", text)

    def test_persian_text_is_present_in_rendered_output(self):
        p = full_model()
        p.analyze()
        text, _ = self.render(p)
        arabic = re.findall(r"[\u0600-\u06FF\uFB50-\uFEFF]", text)
        self.assertGreater(len(arabic), 100)

    def test_stale_model_renders_reason_and_no_displacement_table(self):
        p = full_model()
        p.analyze()
        p.move_node("b2", 6.2, 0.0, 3.0)
        text, _ = self.render(p)
        self.assertIn("stale", text)
        self.assertNotIn("ux (m)", text)
        self.assertNotIn("Fz (N)", text)

    def test_unanalysed_model_renders_without_any_result_numbers(self):
        text, _ = self.render(full_model())
        self.assertIn("missing", text)
        self.assertNotIn("ux (m)", text)
        self.assertNotIn("ux (m)", text)

    def test_steel_section_never_states_pass_or_fail_as_verdict(self):
        p = full_model()
        p.analyze()
        text, _ = self.render(p)
        self.assertIn("NOT_VERIFIABLE", text)
        self.assertIsNone(re.search(r"حکم کلی:\s*PASS", text))
        self.assertIsNone(re.search(r"حکم کلی:\s*FAIL", text))

    def test_diagram_section_is_present_for_verified_results(self):
        p = full_model()
        p.analyze()
        text, _ = self.render(p)
        self.assertIn("Vz", text)
        self.assertIn("beam", text)

    def test_missing_font_is_refused_rather_than_producing_unreadable_pdf(self):
        p = full_model()
        p.analyze()
        with mock.patch.object(pdf_report, "FONT_CANDIDATES", ("/nonexistent-folder",)):
            with self.assertRaises(pdf_report.ReportRenderError):
                pdf_report.render_pdf(build_report(p), self.out)
        self.assertFalse(os.path.exists(self.out))

    def test_missing_shaping_library_is_a_readable_refusal(self):
        p = full_model()
        p.analyze()
        import builtins
        real_import = builtins.__import__

        def blocked(name, *args, **kwargs):
            if name.startswith("arabic_reshaper") or name.startswith("bidi"):
                raise ImportError(name)
            return real_import(name, *args, **kwargs)
        with mock.patch("builtins.__import__", side_effect=blocked):
            with self.assertRaises(pdf_report.ReportRenderError) as caught:
                pdf_report.render_pdf(build_report(p), self.out)
        self.assertIn("شکل‌دهی فارسی", str(caught.exception))

    def test_renderer_refuses_non_report_input(self):
        with self.assertRaises(pdf_report.ReportRenderError):
            pdf_report.render_pdf(object(), self.out)


if __name__ == "__main__":
    unittest.main()
