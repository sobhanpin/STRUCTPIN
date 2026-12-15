"""محتوای PDF برای عضو فولادی: ابعاد هندسی، ردیابی تقاضا، و وضعیت مدرک رسمی. نیاز به venv (reportlab، pypdf)."""

import os
import sys
import tempfile
import unittest
import unicodedata

sys.path.insert(0, os.path.dirname(__file__))
from test_steel_provisions_traceability import member  # noqa: E402

try:
    import arabic_reshaper  # noqa: F401
    import bidi.algorithm  # noqa: F401
    import pypdf
    from structpin.reporting import pdf_report
    from structpin.services.engineering_report import build_report
    HAVE = True
except ImportError:
    HAVE = False


@unittest.skipUnless(HAVE, "reportlab/pypdf/shaping نصب نیست (venv)")
class SteelPdfContentTest(unittest.TestCase):

    def test_pdf_states_slenderness_limit_as_not_verifiable_and_provenance_of_demand(self):
        p = member()
        p.analyze()
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.pdf")
            pdf_report.render_pdf(build_report(p), out)
            reader = pypdf.PdfReader(out)
            text = unicodedata.normalize("NFKC", "\n".join(pg.extract_text() or "" for pg in reader.pages))
        self.assertIn("L_eff", text)
        self.assertIn("NOT_VERIFIABLE", text)
        self.assertIn("ردیابی", text)
        self.assertIn("وضعیت مدرک", text)
        self.assertIsNone(__import__("re").search(r"حکم کلی:\s*PASS", text))


if __name__ == "__main__":
    unittest.main()
