"""واردسازی از رابط: شکست اتمیک (پروژهٔ فعال بدون تغییر) و موفقیت (جایگزینی). offscreen؛ دیالوگ‌ها mock هستند."""

import csv
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(__file__))
try:
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

if HAVE_QT:
    APP = QApplication.instance() or QApplication([])
    from full_fixture import full_model
    from structpin.gui.main_window import MainWindow
    from structpin.services import model_exchange as mx


@unittest.skipUnless(HAVE_QT, "PySide6 غیرقابل بارگذاری است")
class GuiImportAtomicityTest(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self.w = MainWindow()
        self.w.show()
        self.w.project = full_model()
        self.w.dirty = False
        self.w.refresh_all()
        self.before = self.w.project.digest()
        self.before_obj = self.w.project

    def tearDown(self):
        self.w.dirty = False
        self.w.close()
        shutil.rmtree(self._tmp, ignore_errors=True)
        APP.processEvents()

    def _csv_with_bad_row(self):
        d = os.path.join(self._tmp, "bad")
        mx.export_csv(full_model(), d)
        path = os.path.join(d, "member_points.csv")
        with open(path, encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh))
        rows.append(["LL", "beam", "not-a-number", "0", "-1", "0"])
        with open(path, "w", encoding="utf-8", newline="") as fh:
            csv.writer(fh).writerows(rows)
        return d

    def test_failed_csv_import_shows_all_errors_and_keeps_active_project(self):
        d = self._csv_with_bad_row()
        with mock.patch("structpin.gui.main_window.QFileDialog.getExistingDirectory", return_value=d), \
                mock.patch("structpin.gui.main_window.QMessageBox.critical") as critical:
            self.w.import_csv_dialog()
            self.assertTrue(critical.called)
            shown = critical.call_args[0][2]
            self.assertIn("عدد نیست", shown)
            self.assertIn("هیچ تغییری", shown)
        self.assertIs(self.w.project, self.before_obj)
        self.assertEqual(self.w.project.digest(), self.before)

    def test_failed_json_import_keeps_active_project(self):
        path = os.path.join(self._tmp, "broken.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        with mock.patch("structpin.gui.main_window.QFileDialog.getOpenFileName", return_value=(path, "")), \
                mock.patch("structpin.gui.main_window.QMessageBox.critical") as critical:
            self.w.import_json_dialog()
            self.assertTrue(critical.called)
        self.assertEqual(self.w.project.digest(), self.before)

    def test_successful_csv_import_replaces_project_and_marks_unsaved(self):
        d = os.path.join(self._tmp, "good")
        other = full_model()
        other.add_level("L9", 9.0)
        mx.export_csv(other, d)
        with mock.patch("structpin.gui.main_window.QFileDialog.getExistingDirectory", return_value=d):
            self.w.import_csv_dialog()
        self.assertIsNot(self.w.project, self.before_obj)
        self.assertEqual(self.w.project.digest(), other.digest())
        self.assertTrue(self.w.dirty)
        self.assertIsNone(self.w.path)

    def test_export_csv_and_reimport_through_the_window_round_trips(self):
        d = os.path.join(self._tmp, "out")
        with mock.patch("structpin.gui.main_window.QFileDialog.getExistingDirectory", return_value=d), \
                mock.patch("structpin.gui.main_window.QMessageBox.information"):
            self.w.export_csv_dialog()
        with mock.patch("structpin.gui.main_window.QFileDialog.getExistingDirectory", return_value=d):
            self.w.import_csv_dialog()
        self.assertEqual(self.w.project.digest(), self.before)

    def test_pdf_export_from_window_writes_pdf_for_current_model(self):
        out = os.path.join(self._tmp, "r.pdf")
        self.w.project.analyze()
        with mock.patch("structpin.gui.main_window.QFileDialog.getSaveFileName", return_value=(out, "")):
            self.w.export_pdf_report()
        with open(out, "rb") as fh:
            self.assertEqual(fh.read(5), b"%PDF-")


if __name__ == "__main__":
    unittest.main()
