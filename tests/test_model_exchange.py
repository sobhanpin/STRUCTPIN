"""تبادل مدل: JSON و CSV. گردشِ رفت‌وبرگشت، خطاهای جمع‌شده، واحد، سازگاری عقب، و اتمیک‌بودن."""

import csv
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from full_fixture import full_model  # noqa: E402

from structpin.services import model_exchange as mx  # noqa: E402
from structpin.services.space_project import SpaceProject, SpaceProjectError  # noqa: E402


class _TmpCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self._tmp, ignore_errors=True)

    def path(self, *parts):
        return os.path.join(self._tmp, *parts)

    def export_model(self, project=None):
        d = self.path("csv")
        mx.export_csv(project or full_model(), d)
        return d

    def edit_csv(self, directory, table, mutate):
        path = os.path.join(directory, f"{table}.csv")
        with open(path, encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh))
        rows = mutate(rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            csv.writer(fh).writerows(rows)


class JsonExchangeTest(_TmpCase):

    def test_json_round_trip_preserves_definition_and_results(self):
        p = full_model()
        p.analyze()
        path = self.path("m.json")
        mx.export_json(p, path)
        q = mx.import_json(path)
        self.assertEqual(q.digest(), p.digest())
        self.assertEqual(q.result_status("DL"), "verified")
        self.assertEqual(q.verified_result("DL")["displacements"], p.verified_result("DL")["displacements"])

    def test_json_import_of_tampered_file_is_refused_with_message(self):
        path = self.path("m.json")
        mx.export_json(full_model(), path)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        data["definition"]["nodes"]["c1"][0] = 9.0
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        with self.assertRaises(mx.ExchangeError):
            mx.import_json(path)

    def test_json_import_rejects_foreign_units(self):
        path = self.path("m.json")
        mx.export_json(full_model(), path)
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        data["definition"]["units"] = {"length": "mm", "force": "N", "stress": "Pa"}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        with self.assertRaises(mx.ExchangeError) as caught:
            mx.import_json(path)
        self.assertIn("واحد", str(caught.exception))

    def test_json_import_of_malformed_text_is_an_actionable_error(self):
        path = self.path("bad.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        with self.assertRaises(mx.ExchangeError):
            mx.import_json(path)

    def test_old_project_without_steel_or_results_still_loads(self):
        p = full_model()
        p.remove_steel_member("beam")           # a file created before steel records existed
        data = p.to_dict()
        data["results"] = {}
        path = self.path("old.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        q = mx.import_json(path)
        self.assertEqual(q.steel_members, {})


class CsvRoundTripTest(_TmpCase):

    def test_csv_round_trip_preserves_the_full_definition_digest(self):
        p = full_model()
        q = mx.import_csv(self.export_model(p))
        self.assertEqual(q.digest(), p.digest())
        self.assertEqual(q.analysis_digest(), p.analysis_digest())

    def test_analysis_after_csv_import_reproduces_the_same_numbers(self):
        p = full_model()
        p.analyze()
        q = mx.import_csv(self.export_model(p))
        q.analyze()
        for name in ("DL", "LL", "ULS"):
            self.assertEqual(q.verified_result(name)["displacements"], p.verified_result(name)["displacements"])
            self.assertEqual(q.verified_result(name)["reactions"], p.verified_result(name)["reactions"])

    def test_export_report_states_what_csv_cannot_represent(self):
        rep = mx.export_csv(full_model(), self.path("c"))
        self.assertTrue(any("نتیجه" in x for x in rep.not_represented))
        self.assertTrue(any("دیجست" in x for x in rep.not_represented))

    def test_numbers_survive_exactly_through_repr(self):
        p = SpaceProject("exact")
        p.add_material("M", E=2.0e11 / 3.0, nu=0.3)
        p.add_section("S", A=1e-2 / 7.0, Iy=3e-5, Iz=2e-6, J=1e-7)
        q = mx.import_csv(self.export_model(p))
        self.assertEqual(q.materials["M"]["E"], p.materials["M"]["E"])
        self.assertEqual(q.sections["S"]["A"], p.sections["S"]["A"])


class CsvValidationTest(_TmpCase):

    def test_wrong_header_is_rejected_with_expected_columns(self):
        d = self.export_model()
        self.edit_csv(d, "nodes", lambda rows: [["id", "x", "y", "z"]] + rows[1:])
        with self.assertRaises(mx.ExchangeError) as caught:
            mx.import_csv(d)
        self.assertIn("nodes", str(caught.exception))
        self.assertIn("x_m", str(caught.exception))

    def test_all_row_errors_are_collected_not_just_the_first(self):
        d = self.export_model()

        def mutate(rows):
            rows[1][1] = "not-a-number"           # nodes row 2: bad x
            rows.append(["bad_node", "1", "2"])    # wrong column count
            return rows
        self.edit_csv(d, "nodes", mutate)
        with self.assertRaises(mx.ExchangeError) as caught:
            mx.import_csv(d)
        messages = caught.exception.errors
        self.assertGreaterEqual(len(messages), 2)
        self.assertTrue(any("عدد نیست" in m for m in messages))
        self.assertTrue(any("تعداد ستون‌ها" in m for m in messages))

    def test_nonfinite_number_is_rejected(self):
        d = self.export_model()
        self.edit_csv(d, "nodes", lambda rows: rows[:1] + [["c1", "nan", "0.0", "0.0"]] + rows[2:])
        with self.assertRaises(mx.ExchangeError):
            mx.import_csv(d)

    def test_unit_mismatch_in_metadata_is_rejected(self):
        d = self.export_model()
        self.edit_csv(d, "metadata", lambda rows: [[r[0], "mm" if r[0] == "length_unit" else r[1]] for r in rows])
        with self.assertRaises(mx.ExchangeError) as caught:
            mx.import_csv(d)
        self.assertIn("تبدیل واحد", str(caught.exception))

    def test_duplicate_node_identifier_is_refused(self):
        d = self.export_model()
        self.edit_csv(d, "nodes", lambda rows: rows + [rows[1]])
        with self.assertRaises(mx.ExchangeError):
            mx.import_csv(d)

    def test_member_referencing_missing_node_is_refused(self):
        d = self.export_model()
        self.edit_csv(d, "members", lambda rows: [rows[0], ["col", "c1", "ghost", "S275", "IPE"]] + rows[2:])
        with self.assertRaises(mx.ExchangeError) as caught:
            mx.import_csv(d)
        self.assertIn("ghost", str(caught.exception))

    def test_load_on_missing_member_is_refused(self):
        d = self.export_model()
        self.edit_csv(d, "member_udl", lambda rows: rows + [["DL", "nowhere", "0", "0", "-1"]])
        with self.assertRaises(mx.ExchangeError):
            mx.import_csv(d)

    def test_nonboolean_flag_is_rejected(self):
        d = self.export_model()
        self.edit_csv(d, "restraints", lambda rows: rows[:1] + [["c1", "yes", "1", "1", "1", "1", "1"]] + rows[2:])
        with self.assertRaises(mx.ExchangeError):
            mx.import_csv(d)

    def test_combination_with_unknown_case_is_refused(self):
        d = self.export_model()
        self.edit_csv(d, "combinations", lambda rows: rows + [["ULS", "GHOST", "1.0"]])
        with self.assertRaises(mx.ExchangeError):
            mx.import_csv(d)

    def test_conflicting_steel_record_is_refused(self):
        d = self.export_model()
        self.edit_csv(d, "steel_records", lambda rows: [rows[0], ["beam", "IPE", "S275", "6", "6", "0", "0", "0", "default_Z"]])
        # مقطع رکورد با عضو همخوان است؛ ناهمخوانی واقعی با تغییر مقطع عضو ایجاد می‌شود:
        self.edit_csv(d, "members", lambda rows: [rows[0], rows[1], ["beam", "b1", "b2", "S275", "OTHER"]])
        with self.assertRaises(mx.ExchangeError):
            mx.import_csv(d)

    def test_missing_required_file_is_refused(self):
        d = self.export_model()
        os.remove(os.path.join(d, "members.csv"))
        with self.assertRaises(mx.ExchangeError) as caught:
            mx.import_csv(d)
        self.assertIn("members", str(caught.exception))

    def test_nonexistent_directory_is_refused(self):
        with self.assertRaises(mx.ExchangeError):
            mx.import_csv(self.path("missing"))


class AtomicityTest(_TmpCase):

    def test_failed_import_never_modifies_the_active_project(self):
        active = full_model()
        before = active.digest()
        d = self.export_model()
        self.edit_csv(d, "member_points", lambda rows: rows + [["LL", "beam", "99.0", "0", "-1", "0"]])
        try:
            incoming = mx.import_csv(d)
        except mx.ExchangeError:
            incoming = None
        self.assertIsNone(incoming)
        self.assertEqual(active.digest(), before)

    def test_failed_import_leaves_no_partial_state_in_the_returned_object_path(self):
        d = self.export_model()
        self.edit_csv(d, "nodes", lambda rows: rows + [["c1", "0", "0", "0"]])   # duplicate id
        with self.assertRaises(mx.ExchangeError):
            mx.import_csv(d)
        # دوباره صادر و وارد کن؛ وضعیت قبلی نباید روی اجرای بعدی اثر بگذارد
        clean = self.export_model()
        self.assertEqual(mx.import_csv(clean).digest(), full_model().digest())


class BackwardCompatibilityTest(_TmpCase):

    def test_definition_without_optional_keys_still_imports(self):
        p = full_model()
        p.remove_steel_member("beam")
        data = p.to_dict()
        path = self.path("nosteel.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        self.assertEqual(mx.import_json(path).steel_members, {})


if __name__ == "__main__":
    unittest.main()
