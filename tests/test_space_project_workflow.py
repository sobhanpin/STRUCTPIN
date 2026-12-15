"""آزمون‌های جریان کاری قاب سه‌بعدی: ورودی، اعتبارسنجی، تحلیل، وضعیت نتیجه، ذخیره و بازخوانی.

مقایسه‌های تحلیلی فقط برای سنجش صحت مسیر موتور هستند (تیر کنسول و تیر ساده با فرمول کلاسیک تیر اویلر–برنولی)،
نه ضابطهٔ آیین‌نامه‌ای.
"""

import json
import math
import os
import tempfile
import unittest

from structpin.services.space_project import (
    AnalysisRefused, SpaceProject, SpaceProjectError, load_space_project, report_text, save_space_project,
)

E = 200e9
I = 1e-4


def _base(name="cant"):
    p = SpaceProject(name)
    p.add_material("S", E=E, nu=0.3)
    p.add_section("S1", A=0.01, Iy=I, Iz=I, J=2e-4)
    return p


def cantilever(L=3.0, F=1000.0):
    p = _base()
    p.add_node("A", 0.0, 0.0, 0.0)
    p.add_node("B", L, 0.0, 0.0)
    p.add_member("M1", "A", "B", material="S", section="S1")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
    p.add_load_case("LC1")
    p.add_nodal_load("LC1", "B", fz=-F)
    return p


def simply_supported(L=4.0, q=-1000.0):
    """دو عضو با گره میانی آزاد؛ تکیه‌گاه ساده در دو انتها. بار گسترده در هر دو عضو."""
    p = _base("ss")
    p.add_node("A", 0.0, 0.0, 0.0)
    p.add_node("M", L / 2, 0.0, 0.0)
    p.add_node("B", L, 0.0, 0.0)
    p.add_member("M1", "A", "M", material="S", section="S1")
    p.add_member("M2", "M", "B", material="S", section="S1")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True)
    p.set_restraint("B", uy=True, uz=True)
    p.add_load_case("UDL")
    p.add_member_udl("UDL", "M1", qz=q)
    p.add_member_udl("UDL", "M2", qz=q)
    return p


class AnalyticVerificationTest(unittest.TestCase):

    def test_cantilever_tip_deflection_matches_classical_formula(self):
        p = cantilever()
        self.assertEqual(p.analyze(), {"LC1": "verified"})
        uz = p.verified_result("LC1")["displacements"]["B"][2]
        expected = -1000.0 * 3.0 ** 3 / (3 * E * I)
        self.assertTrue(math.isclose(uz, expected, rel_tol=1e-8), (uz, expected))

    def test_cantilever_base_reaction_balances_the_load(self):
        p = cantilever()
        p.analyze()
        reaction = p.verified_result("LC1")["reactions"]["A"]
        self.assertTrue(math.isclose(reaction[2], 1000.0, rel_tol=1e-9))
        self.assertTrue(math.isclose(abs(reaction[4]), 3000.0, rel_tol=1e-9))

    def test_simply_supported_midspan_deflection_matches_classical_formula(self):
        p = simply_supported()
        p.analyze()
        uz = p.verified_result("UDL")["displacements"]["M"][2]
        expected = -5 * 1000.0 * 4.0 ** 4 / (384 * E * I)
        self.assertTrue(math.isclose(uz, expected, rel_tol=1e-6), (uz, expected))

    def test_user_combination_scales_linearly_with_its_factor(self):
        p = cantilever()
        p.add_combination("C15", {"LC1": 1.5})
        p.analyze()
        base = p.verified_result("LC1")["displacements"]["B"][2]
        combo = p.verified_result("C15")["displacements"]["B"][2]
        self.assertTrue(math.isclose(combo, 1.5 * base, rel_tol=1e-12))


class ValidationTest(unittest.TestCase):

    def test_missing_supports_refuse_analysis_with_actionable_message(self):
        p = cantilever()
        p.set_restraint("A")                  # remove all supports
        with self.assertRaises(AnalysisRefused) as caught:
            p.analyze()
        self.assertIn("no_supports", [i.code for i in caught.exception.issues])

    def test_member_without_section_is_refused_by_name(self):
        p = cantilever()
        p.members["M1"]["section"] = None
        with self.assertRaises(AnalysisRefused) as caught:
            p.analyze()
        codes = [i.code for i in caught.exception.issues]
        self.assertIn("member_no_section", codes)
        self.assertIn("M1", " ".join(i.message for i in caught.exception.issues))

    def test_zero_length_member_is_refused_at_creation(self):
        p = _base()
        p.add_node("A", 1.0, 1.0, 1.0)
        p.add_node("B", 1.0, 1.0, 1.0)
        with self.assertRaises(SpaceProjectError):
            p.add_member("M1", "A", "B", material="S", section="S1")

    def test_removing_a_used_node_is_refused_unless_cascaded(self):
        p = cantilever()
        with self.assertRaises(SpaceProjectError):
            p.remove_node("B")
        p.remove_node("B", cascade=True)
        self.assertNotIn("M1", p.members)
        self.assertEqual(p.cases["LC1"]["nodal"], [])

    def test_point_load_position_must_lie_inside_the_member(self):
        p = cantilever(L=3.0)
        for bad in (0.0, 3.0, 4.0, -1.0):
            with self.assertRaises(SpaceProjectError):
                p.add_member_point("LC1", "M1", bad, pz=-100.0)
        p.add_member_point("LC1", "M1", 1.5, pz=-100.0)

    def test_nonpositive_or_nonfinite_properties_are_refused(self):
        p = _base()
        with self.assertRaises(SpaceProjectError):
            p.add_section("bad", A=0.0, Iy=I, Iz=I, J=1e-4)
        with self.assertRaises(SpaceProjectError):
            p.add_material("bad", E=float("nan"), nu=0.3)
        with self.assertRaises(SpaceProjectError):
            p.add_material("bad", E=E, nu=0.5)

    def test_numeric_coercion_of_bool_is_refused(self):
        p = _base()
        with self.assertRaises(SpaceProjectError):
            p.add_node("A", True, 0.0, 0.0)

    def test_code_factors_are_not_accepted_by_this_service(self):
        p = cantilever()
        with self.assertRaises(SpaceProjectError):
            p.add_combination("ULS", {"LC1": object()})


class StalenessAndFailureTest(unittest.TestCase):

    def test_editing_the_project_makes_results_stale_and_hides_them(self):
        p = cantilever()
        p.analyze()
        self.assertEqual(p.result_status("LC1"), "verified")
        p.move_node("B", 3.5, 0.0, 0.0)
        self.assertEqual(p.result_status("LC1"), "stale")
        with self.assertRaises(SpaceProjectError):
            p.verified_result("LC1")
        with self.assertRaises(SpaceProjectError):
            p.deformed_coordinates("LC1", 10.0)

    def test_reanalysis_after_edit_restores_verified_status(self):
        p = cantilever()
        p.analyze()
        p.move_node("B", 3.5, 0.0, 0.0)
        p.analyze()
        self.assertEqual(p.result_status("LC1"), "verified")

    def test_singular_model_reports_failure_without_fabricating_numbers(self):
        p = _base("mech")
        p.add_node("A", 0.0, 0.0, 0.0)
        p.add_node("B", 3.0, 0.0, 0.0)
        p.add_member("M1", "A", "B", material="S", section="S1")
        p.set_restraint("A", ux=True)           # passes validation, but the frame is a mechanism
        p.add_load_case("LC1")
        p.add_nodal_load("LC1", "B", fz=-100.0)
        status = p.analyze()
        self.assertEqual(status["LC1"], "failed")
        self.assertNotIn("displacements", p.results["LC1"])
        text = report_text(p)
        self.assertIn("failed", text)
        self.assertNotIn("تغییرمکان گره‌ها", text.split("## LC1")[1])

    def test_deformed_shape_is_scaled_from_verified_results_only(self):
        p = cantilever()
        p.analyze()
        shape = p.deformed_coordinates("LC1", 1000.0)
        base_uz = p.verified_result("LC1")["displacements"]["B"][2]
        self.assertTrue(math.isclose(shape["B"][2] - 0.0, 1000.0 * base_uz, rel_tol=1e-12))
        with self.assertRaises(SpaceProjectError):
            p.deformed_coordinates("LC1", 0.0)


class PersistenceTest(unittest.TestCase):

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._dir.name, "project.stpj")

    def tearDown(self):
        self._dir.cleanup()

    def test_round_trip_keeps_definition_digest_and_verified_results(self):
        p = simply_supported()
        p.add_combination("C", {"UDL": 1.35})
        p.analyze()
        before = p.verified_result("C")["displacements"]["M"]
        save_space_project(p, self.path)
        loaded = load_space_project(self.path)
        self.assertEqual(loaded.digest(), p.digest())
        self.assertEqual(loaded.result_status("C"), "verified")
        self.assertEqual(loaded.verified_result("C")["displacements"]["M"], before)

    def test_reopened_project_reanalyses_to_identical_numbers(self):
        p = simply_supported()
        p.analyze()
        save_space_project(p, self.path)
        loaded = load_space_project(self.path)
        loaded.analyze()
        self.assertEqual(loaded.verified_result("UDL")["displacements"],
                         p.verified_result("UDL")["displacements"])

    def test_identical_definitions_built_twice_share_a_digest(self):
        self.assertEqual(cantilever().digest(), cantilever().digest())

    def test_tampered_load_value_is_refused_on_open(self):
        p = cantilever()
        p.analyze()
        save_space_project(p, self.path)
        with open(self.path, encoding="utf-8") as fh:
            data = json.load(fh)
        data["definition"]["cases"]["LC1"]["nodal"][0][3] = -5000.0   # fz changed, digest not updated
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        with self.assertRaises(SpaceProjectError):
            load_space_project(self.path)

    def test_unknown_schema_version_is_refused(self):
        p = cantilever()
        data = p.to_dict()
        data["schema"] = "structpin.space_project/99"
        with self.assertRaises(SpaceProjectError):
            SpaceProject.from_dict(data)

    def test_stored_results_from_a_different_definition_are_loaded_as_stale(self):
        p = cantilever()
        p.analyze()
        data = p.to_dict()
        data["results"]["LC1"]["fingerprint"] = "0" * 64      # result claims another definition
        loaded = SpaceProject.from_dict(data)
        self.assertEqual(loaded.result_status("LC1"), "stale")

    def test_atomic_save_leaves_no_temporary_file(self):
        save_space_project(cantilever(), self.path)
        self.assertTrue(os.path.exists(self.path))
        self.assertFalse(os.path.exists(self.path + ".tmp"))


class GridAndReportTest(unittest.TestCase):

    def test_nodes_are_placed_at_grid_and_level_intersections(self):
        p = _base("frame")
        p.add_grid("x", "G1", 0.0)
        p.add_grid("x", "G2", 6.0)
        p.add_grid("y", "A", 0.0)
        p.add_level("L1", 3.0)
        p.add_node_at_grid("c1", "G1", "A", "L1")
        p.add_node_at_grid("c2", "G2", "A", "L1")
        self.assertEqual(p.nodes["c2"], (6.0, 0.0, 3.0))
        with self.assertRaises(SpaceProjectError):
            p.add_grid("x", "G1", 9.0)
        with self.assertRaises(SpaceProjectError):
            p.add_node_at_grid("c3", "G9", "A", "L1")

    def test_report_states_units_scope_and_no_code_checks(self):
        p = cantilever()
        p.analyze()
        text = report_text(p)
        self.assertIn("N", text)
        self.assertIn("m", text)
        self.assertIn("NOT_VERIFIABLE", text)
        self.assertIn("ورودی کاربر", text)
        self.assertIn("verified", text)

    def test_report_for_unanalysed_project_shows_missing_not_numbers(self):
        p = cantilever()
        text = report_text(p)
        self.assertIn("missing", text)
        self.assertNotIn("تغییرمکان گره‌ها", text)


if __name__ == "__main__":
    unittest.main()


class DuplicateMemberTest(unittest.TestCase):
    """دو عضو بین همان دو گره، ماتریس سختی را تکین می‌کند؛ پروژه باید پیش از تحلیل آن را گزارش کند."""

    def test_duplicate_pair_is_refused_at_creation(self):
        p = cantilever()
        with self.assertRaises(SpaceProjectError) as caught:
            p.add_member("M2", "B", "A", material="S", section="S1")
        self.assertIn("M1", str(caught.exception))
        self.assertEqual(set(p.members), {"M1"})

    def test_duplicate_pair_in_loaded_file_is_a_validation_error(self):
        p = cantilever()
        p.members["M2"] = {"i": "B", "j": "A", "material": "S", "section": "S1"}   # bypass creation check
        codes = [i.code for i in p.validate() if i.severity == "error"]
        self.assertIn("duplicate_member", codes)
        with self.assertRaises(AnalysisRefused):
            p.analyze()
