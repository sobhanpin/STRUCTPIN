"""محتوای PDF نتایج: واکنش‌ها و نیروهای انتهای عضو، برچسب‌ها و واحدها، صفحه‌بندی جدول بلند با تکرار سرستون،
نمایش صفر برای نویز عددی، و عدم نمایش عدد برای نتیجهٔ غیرمعتبر. متن PDF واقعی استخراج و سنجیده می‌شود."""

import os
import re
import sys
import tempfile
import unittest
import unicodedata

sys.path.insert(0, os.path.dirname(__file__))
from full_fixture import full_model  # noqa: E402

try:
    import pypdf
    from structpin.reporting import pdf_report
    from structpin.services.engineering_report import build_report
    from structpin.services.space_project import SpaceProject
    HAVE = True
except ImportError:
    HAVE = False


def _pages_text(path):
    reader = pypdf.PdfReader(path)
    return [unicodedata.normalize("NFKC", pg.extract_text() or "") for pg in reader.pages]


def _render(project, path):
    pdf_report.render_pdf(build_report(project), path)
    return _pages_text(path)


def _chain(n_members):
    p = SpaceProject("chain")
    p.add_material("S", E=200e9, nu=0.3)
    p.add_section("SEC", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    for k in range(n_members + 1):
        p.add_node(f"n{k}", float(k), 0.0, 0.0)
    for k in range(n_members):
        p.add_member(f"m{k}", f"n{k}", f"n{k + 1}", material="S", section="SEC")
    p.set_restraint("n0", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
    p.add_load_case("LC")
    p.add_nodal_load("LC", f"n{n_members}", fz=-100.0)
    p.analyze()
    return p


@unittest.skipUnless(HAVE, "reportlab/pypdf/shaping نصب نیست (venv)")
class VerifiedResultsPdfTest(unittest.TestCase):

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._dir.name, "r.pdf")
        p = full_model()
        p.analyze()
        self.pages = _render(p, self.path)
        self.text = "\n".join(self.pages)

    def tearDown(self):
        self._dir.cleanup()

    def test_reaction_header_has_units_and_the_solver_values_are_printed(self):
        self.assertIn("Fz (N)", self.text)
        self.assertIn("Mz (N·m)", self.text)
        self.assertIn("6300", self.text, "Fz at c1 missing")
        self.assertIn("-14400", self.text, "My at c1 missing")

    def test_global_and_local_end_tables_are_both_present_with_labels(self):
        self.assertIn("دستگاه سراسری", self.text)
        self.assertIn("دستگاه محلی", self.text)
        lines = self.text.splitlines()
        for token in ("col", "beam", "c1", "b1", "b2"):
            self.assertIn(token, lines, f"cell {token!r} missing")

    def test_I_and_J_end_labels_appear_as_cells(self):
        lines = self.text.splitlines()
        self.assertGreaterEqual(lines.count("I"), 2)
        self.assertGreaterEqual(lines.count("J"), 2)

    def test_sign_conventions_are_printed_in_results_section(self):
        self.assertIn("محور محلی", self.text)
        self.assertIn("شرط تعادل گره", self.text)

    def test_round_off_noise_is_never_printed_as_an_engineering_value(self):
        # نویز حل‌گر (توان 10^-10 تا 10^-19) نه در جدول و نه روی محور نمودار باید چاپ شود
        noise = re.findall(r"(?<![0-9.])\d(?:\.\d+)?e-1[0-9]", self.text)
        self.assertEqual(noise, [], "round-off noise printed as a value")


@unittest.skipUnless(HAVE, "reportlab/pypdf/shaping نصب نیست (venv)")
class LongTablePaginationTest(unittest.TestCase):

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._dir.name, "chain.pdf")
        self.n = 60
        self.pages = _render(_chain(self.n), self.path)

    def tearDown(self):
        self._dir.cleanup()

    def test_every_member_row_is_rendered_across_pages(self):
        lines = set("\n".join(self.pages).splitlines())
        for k in range(self.n):
            self.assertIn(f"m{k}", lines, f"member m{k} missing from every page")

    def test_long_table_spans_several_pages(self):
        self.assertGreaterEqual(len(self.pages), 4)

    def test_end_force_header_repeats_on_each_page_that_carries_end_rows(self):
        # ردیف انتها = نام عضو و سپس برچسب I یا J در سطر بعد؛ جدول محلی سرستون Vy و جدول سراسری Fx دارد
        end_row = re.compile(r"^m\d+\n[IJ]$", re.M)
        pages_with_ends = [t for t in self.pages if end_row.search(t)]
        self.assertGreaterEqual(len(pages_with_ends), 4)
        for page in pages_with_ends:
            self.assertTrue("Vy" in page or "Fx (N)" in page,
                            "end-force table header not repeated on a page carrying its rows")


@unittest.skipUnless(HAVE, "reportlab/pypdf/shaping نصب نیست (venv)")
class NonVerifiedPdfTest(unittest.TestCase):

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._dir.name, "x.pdf")

    def tearDown(self):
        self._dir.cleanup()

    def test_stale_pdf_has_no_result_tables_and_explains_why(self):
        p = full_model()
        p.analyze()
        p.move_node("b2", 6.2, 0.0, 3.0)
        text = "\n".join(_render(p, self.path))
        self.assertNotIn("Fz (N)", text, "result table leaked")
        self.assertNotIn("ux (m)", text, "displacement table leaked")
        self.assertNotIn("واکنش تکیه‌گاهی در دستگاه سراسری", text)
        self.assertNotIn("نیروهای انتهای عضو — دستگاه محلی", text)
        self.assertIn("قدیمی", text)

    def test_failed_pdf_shows_engine_reason_and_no_tables(self):
        p = full_model()
        p.results["DL"] = {"fingerprint": p.analysis_digest(), "kind": "case", "failed": "singular test"}
        text = "\n".join(_render(p, self.path))
        self.assertIn("singular test", text)
        self.assertNotIn("Fz (N)", text, "result table leaked")

    def test_missing_pdf_has_no_numbers(self):
        text = "\n".join(_render(full_model(), self.path))
        self.assertIn("انجام نشده", text)          # the report's missing-analysis wording
        self.assertNotIn("Fz (N)", text, "result table leaked")
        self.assertNotIn("واکنش تکیه‌گاهی در دستگاه سراسری", text)


if __name__ == "__main__":
    unittest.main()
