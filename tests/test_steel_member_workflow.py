"""گردش کار عضو فولادی: رکورد، تقاضا-ظرفیت، و اعتبارسنجی. تقاضا تحلیلی؛ ظرفیت رسمی وجود ندارد."""

import json
import math
import unittest

from structpin.services.space_project import SpaceProject, SpaceProjectError
from structpin.codes.errors import RegistryError
from structpin.canonical_json import sha256_text, strict_json
from structpin.services.steel_design import (
    FAIL, LIMIT_STATES, NOT_VERIFIABLE, PASS, _finite_positive_calculation, design_member, evaluate_check, steel_member_report_text, elastic_buckling_reference, correlated_mechanics_reference, provision_status,
)

L = 3.0
P = 1000.0


def cantilever(tip=-P):
    p = SpaceProject("steel")
    p.add_material("S", E=200e9, nu=0.3)
    p.add_section("S1", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    p.add_node("A", 0, 0, 0)
    p.add_node("B", L, 0, 0)
    p.add_member("M1", "A", "B", material="S", section="S1")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
    p.add_load_case("LC")
    p.add_nodal_load("LC", "B", fz=tip)
    return p


def record(p, mid="M1", **kw):
    args = dict(section="S1", material="S", effective_length_y=L, effective_length_z=L)
    args.update(kw)
    p.set_steel_member(mid, **args)


class RecordValidationTest(unittest.TestCase):

    def test_valid_record_has_no_errors_only_unverified_warnings(self):
        p = cantilever()
        record(p)
        errors = [i for i in p.validate() if i.severity == "error"]
        self.assertEqual(errors, [])
        codes = {i.code for i in p.validate() if i.severity == "warning"}
        self.assertIn("steel_unverified_section", codes)
        self.assertIn("steel_unverified_material", codes)

    def test_unhashable_member_section_and_material_identifiers_are_rejected_cleanly(self):
        project = cantilever()
        for kwargs in (
            {"section": []},
            {"material": []},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(SpaceProjectError):
                    record(project, **kwargs)

    def test_unknown_section_or_material_is_refused_on_entry(self):
        p = cantilever()
        with self.assertRaises(SpaceProjectError):
            record(p, section="MISSING")
        with self.assertRaises(SpaceProjectError):
            record(p, material="MISSING")

    def test_unrepresentably_large_material_and_section_values_are_rejected_cleanly(self):
        p = cantilever()
        with self.assertRaises(SpaceProjectError):
            p.add_material("HUGE", E=10**1000, nu=0.3)
        with self.assertRaises(SpaceProjectError):
            p.add_section("HUGE", A=10**1000, Iy=1.0, Iz=1.0, J=1.0)

    def test_invalid_optional_section_modulus_update_is_atomic(self):
        p = cantilever()
        record(p, section_modulus_y=2e-4)
        original = dict(p.steel_members["M1"])
        for bad in (0.0, -1.0, float("nan"), float("inf"), 10**1000):
            with self.subTest(value=type(bad).__name__):
                with self.assertRaises(SpaceProjectError):
                    record(p, section_modulus_y=bad)
                self.assertEqual(p.steel_members["M1"], original)

    def test_steel_restraint_flags_require_explicit_booleans_and_update_atomically(self):
        p = cantilever()
        record(p, lateral_brace_y=True, lateral_brace_z=False, end_torsion_restraint=True)
        original = dict(p.steel_members["M1"])
        for field in ("lateral_brace_y", "lateral_brace_z", "end_torsion_restraint"):
            for bad in ("false", "true", 0, 1, None):
                kwargs = dict(lateral_brace_y=True, lateral_brace_z=False,
                              end_torsion_restraint=True)
                kwargs[field] = bad
                with self.subTest(field=field, value=bad):
                    with self.assertRaises(SpaceProjectError):
                        record(p, **kwargs)
                    self.assertEqual(p.steel_members["M1"], original)

    def test_nonpositive_effective_length_is_refused(self):
        p = cantilever()
        for bad in (0.0, -1.0, float("nan")):
            with self.assertRaises(ValueError):
                record(p, effective_length_y=bad)

    def test_unsupported_reference_vector_is_refused(self):
        p = cantilever()
        with self.assertRaises(SpaceProjectError):
            record(p, reference="custom")

    def test_record_for_unknown_member_is_refused(self):
        p = cantilever()
        with self.assertRaises(SpaceProjectError):
            record(p, mid="M9")

    def test_section_conflict_is_detected_after_member_is_reassigned(self):
        p = cantilever()
        p.add_section("S2", A=0.02, Iy=2e-4, Iz=2e-4, J=3e-4)
        record(p)
        p.assign_member("M1", section="S2")
        design_errors = [i.code for i in p.steel_member_issues() if i.severity == "error"]
        self.assertIn("steel_section_conflict", design_errors)
        report = design_member(p, "M1")
        self.assertIsNone(report.slenderness)
        self.assertIsNone(report.elastic_buckling)
        analysis = [(i.severity, i.code) for i in p.validate() if i.code == "steel_section_conflict"]
        self.assertEqual(analysis, [("warning", "steel_section_conflict")])

    def test_removing_member_with_record_is_refused_unless_cascade(self):
        p = cantilever()
        record(p)
        with self.assertRaises(SpaceProjectError):
            p.remove_member("M1")
        self.assertIn("M1", p.members)
        p.remove_member("M1", cascade=True)
        self.assertNotIn("M1", p.steel_members)


    def test_mutated_steel_record_is_rejected_by_design_gate_without_crashing(self):
        mutations = (
            ("effective_length_y", 0.0, "steel_bad_effective_length"),
            ("effective_length_z", float("inf"), "steel_bad_effective_length"),
            ("lateral_brace_y", "false", "steel_bad_restraint_flag"),
            ("section_modulus_y", float("nan"), "steel_bad_section_modulus"),
            ("reference", "custom", "steel_bad_reference"),
            ("section", [], "steel_bad_section_reference"),
        )
        for key, bad_value, expected_code in mutations:
            with self.subTest(key=key, bad_value=bad_value):
                project = cantilever()
                record(project)
                project.analyze()
                project.steel_members["M1"][key] = bad_value
                issues = project.steel_member_issues()
                self.assertIn(expected_code, {issue.code for issue in issues})
                report = design_member(project, "M1")
                self.assertFalse(report.complete)
                self.assertIsNone(report.slenderness)
                self.assertIsNone(report.elastic_buckling)
                self.assertEqual(report.verdict, NOT_VERIFIABLE)

    def test_corrupted_section_and_material_properties_are_rejected_by_audit(self):
        mutations = (
            ("section", "A", 0.0),
            ("section", "Iy", float("nan")),
            ("section", "Iz", None),
            ("section", "J", -1.0),
            ("material", "E", float("inf")),
            ("material", "nu", 0.5),
        )
        for owner, key, bad_value in mutations:
            with self.subTest(owner=owner, key=key, bad_value=bad_value):
                project = cantilever()
                record(project)
                store = project.sections if owner == "section" else project.materials
                store["S1" if owner == "section" else "S"][key] = bad_value
                issues = project.steel_member_issues()
                expected = "steel_bad_section_properties" if owner == "section" else "steel_bad_material_properties"
                self.assertIn(expected, {issue.code for issue in issues})

    def test_non_dictionary_steel_record_is_reported_as_invalid(self):
        project = cantilever()
        record(project)
        project.steel_members["M1"] = None
        issues = project.steel_member_issues()
        self.assertIn("steel_bad_record", {issue.code for issue in issues})
        report = design_member(project, "M1")
        self.assertFalse(report.complete)
        self.assertEqual(report.verdict, NOT_VERIFIABLE)

    def test_incomplete_section_geometry_is_reported_without_raw_key_error(self):
        p = cantilever()
        record(p)
        del p.sections["S1"]["Iy"]
        with self.assertRaisesRegex(SpaceProjectError, "هندسی لازم"):
            elastic_buckling_reference(p, "M1")
        report = design_member(p, "M1")
        self.assertIsNone(report.elastic_buckling)


class RecordPersistenceTest(unittest.TestCase):

    def test_optional_section_moduli_survive_round_trip(self):
        p = cantilever()
        record(p, section_modulus_y=2e-4, section_modulus_z=3e-4)
        q = SpaceProject.from_dict(json.loads(json.dumps(p.to_dict())))
        self.assertAlmostEqual(q.steel_members["M1"]["section_modulus_y"], 2e-4)
        self.assertAlmostEqual(q.steel_members["M1"]["section_modulus_z"], 3e-4)
        self.assertEqual(q.digest(), p.digest())

    def test_record_survives_round_trip_with_identical_digest(self):
        p = cantilever()
        record(p, lateral_brace_z=True, effective_length_y=2.5)
        q = SpaceProject.from_dict(json.loads(json.dumps(p.to_dict())))
        self.assertEqual(q.steel_members["M1"]["effective_length_y"], 2.5)
        self.assertTrue(q.steel_members["M1"]["lateral_brace_z"])
        self.assertEqual(q.digest(), p.digest())

    def test_project_without_records_has_no_steel_key_so_old_digests_are_unchanged(self):
        p = cantilever()
        self.assertNotIn("steel_members", p._definition())
        self.assertNotIn("steel_members", p.to_dict()["definition"])

    def test_old_file_without_steel_key_loads_unchanged(self):
        p = cantilever()
        data = p.to_dict()
        data["definition"].pop("steel_members", None)
        q = SpaceProject.from_dict(data)
        self.assertEqual(q.steel_members, {})

    def test_malformed_persisted_steel_record_is_rejected_with_project_error(self):
        project = cantilever()
        record(project)
        for malformed in (None, {"section": "S1"}):
            with self.subTest(malformed=malformed):
                data = project.to_dict()
                data["definition"]["steel_members"]["M1"] = malformed
                data["digest"] = sha256_text(strict_json(data["definition"]))
                with self.assertRaises(SpaceProjectError):
                    SpaceProject.from_dict(data)

    def test_tampered_record_is_refused_on_open(self):
        p = cantilever()
        record(p)
        data = p.to_dict()
        data["definition"]["steel_members"]["M1"]["effective_length_y"] = 9.0
        with self.assertRaises(SpaceProjectError):
            SpaceProject.from_dict(data)


class AnalyticDemandTest(unittest.TestCase):

    def test_cantilever_tip_load_demands_match_statics(self):
        p = cantilever()
        record(p)
        p.analyze()
        rep = design_member(p, "M1")
        self.assertTrue(rep.complete)
        self.assertAlmostEqual(rep.demand["shear_xz"][0], P, delta=1e-6)
        self.assertAlmostEqual(rep.demand["moment_xz"][0], P * L, delta=1e-6)
        self.assertAlmostEqual(rep.demand["tension"][0], 0.0, delta=1e-6)
        self.assertEqual(rep.demand["moment_xz"][1], "LC")

    def test_nominal_axial_stress_is_reported_as_mechanics_not_capacity(self):
        p = cantilever()
        p.add_load_case("AXIAL")
        p.add_nodal_load("AXIAL", "B", fx=-500.0)
        record(p)
        p.analyze()
        rep = design_member(p, "M1", names=("AXIAL",))
        self.assertIsNotNone(rep.nominal_axial_stress)
        self.assertAlmostEqual(rep.nominal_axial_stress.area_m2, 0.01)
        self.assertAlmostEqual(rep.nominal_axial_stress.compressive_force_N, 500.0, delta=1e-6)
        self.assertAlmostEqual(rep.nominal_axial_stress.compressive_stress_Pa, 50000.0, delta=1e-6)
        self.assertEqual(rep.nominal_axial_stress.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertEqual(rep.verdict, NOT_VERIFIABLE)

    def test_average_gross_area_shear_stress_is_reported_as_mechanics_only(self):
        p = cantilever()
        record(p)
        p.analyze()
        report = design_member(p, "M1")
        self.assertIsNotNone(report.nominal_shear_stress)
        self.assertAlmostEqual(report.nominal_shear_stress.shear_xz_force_N, P, delta=1e-6)
        self.assertAlmostEqual(report.nominal_shear_stress.average_shear_xz_Pa, P / 0.01, delta=1e-6)
        self.assertEqual(report.nominal_shear_stress.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertEqual(report.verdict, NOT_VERIFIABLE)

    def test_elastic_flexural_stress_reference_uses_explicit_section_moduli(self):
        p = cantilever()
        record(p, section_modulus_y=2e-4, section_modulus_z=3e-4)
        p.analyze()
        report = design_member(p, "M1")
        self.assertIsNotNone(report.nominal_flexural_stress)
        self.assertAlmostEqual(report.nominal_flexural_stress.bending_about_y_Nm, P * L, delta=1e-6)
        self.assertAlmostEqual(report.nominal_flexural_stress.elastic_stress_about_y_Pa,
                               P * L / 2e-4, delta=1e-6)
        self.assertAlmostEqual(report.nominal_flexural_stress.elastic_stress_about_z_Pa, 0.0, delta=1e-6)
        self.assertEqual(report.nominal_flexural_stress.status, "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertEqual(report.verdict, NOT_VERIFIABLE)
        output = steel_member_report_text(report)
        self.assertIn("تنش خمشی الاستیک M/S", output)
        self.assertIn("MPa", output)

    def test_compression_case_produces_compression_demand_not_tension(self):
        p = SpaceProject("axial")
        p.add_material("S", E=200e9, nu=0.3)
        p.add_section("S1", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
        p.add_node("A", 0, 0, 0)
        p.add_node("B", L, 0, 0)
        p.add_member("M1", "A", "B", material="S", section="S1")
        p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
        p.add_load_case("C")
        p.add_nodal_load("C", "B", fx=-500.0)
        record(p)
        p.analyze()
        rep = design_member(p, "M1")
        self.assertAlmostEqual(rep.demand["compression"][0], 500.0, delta=1e-6)
        self.assertAlmostEqual(rep.demand["tension"][0], 0.0, delta=1e-6)


class StaleAndMissingTest(unittest.TestCase):

    def test_saving_a_steel_record_does_not_make_results_stale(self):
        p = cantilever()
        p.analyze()
        record(p)
        self.assertEqual(p.result_status("LC"), "verified")
        self.assertNotEqual(p.digest(), p.analysis_digest())

    def test_editing_an_analysis_input_still_makes_results_stale(self):
        p = cantilever()
        record(p)
        p.analyze()
        p.move_node("B", L + 0.2, 0, 0)
        self.assertEqual(p.result_status("LC"), "stale")

    def test_stale_result_refuses_demand_and_states_why(self):
        p = cantilever()
        record(p)
        p.analyze()
        p.move_node("B", L + 0.5, 0, 0)
        rep = design_member(p, "M1")
        self.assertFalse(rep.complete)
        self.assertEqual(rep.demand, {})
        self.assertTrue(any("stale" in r for r in rep.reasons))
        self.assertTrue(all(r.demand is None for r in rep.rows))

    def test_missing_record_refuses_completeness_even_with_results(self):
        p = cantilever()
        p.analyze()
        rep = design_member(p, "M1")
        self.assertFalse(rep.complete)
        self.assertTrue(any("رکورد فولاد" in r for r in rep.reasons))

    def test_failed_result_is_never_used_as_demand(self):
        p = cantilever()
        record(p)
        p.results["LC"] = {"fingerprint": p.analysis_digest(), "kind": "case", "failed": "boom"}
        rep = design_member(p, "M1")
        self.assertEqual(rep.demand, {})
        self.assertTrue(any("failed" in r for r in rep.reasons))


class MechanicsNumericGuardTest(unittest.TestCase):

    def test_elastic_buckling_rejects_unrepresentable_stored_properties(self):
        p = cantilever()
        record(p)
        p.materials["S"]["E"] = 10**1000
        with self.assertRaises(SpaceProjectError):
            elastic_buckling_reference(p, "M1")

        p = cantilever()
        record(p)
        p.sections["S1"]["Iy"] = 10**1000
        with self.assertRaises(SpaceProjectError):
            elastic_buckling_reference(p, "M1")

    def test_positive_mechanics_guard_converts_and_rejects_extreme_values(self):
        self.assertEqual(_finite_positive_calculation(2, "test"), 2.0)
        for bad in (True, 0.0, -1.0, float("nan"), float("inf"), 10**1000):
            with self.subTest(value=type(bad).__name__):
                with self.assertRaises(SpaceProjectError):
                    _finite_positive_calculation(bad, "test")


class SteelMemberMarkdownReportTest(unittest.TestCase):

    def test_report_preserves_not_verifiable_status_and_euler_limitation(self):
        project = cantilever()
        record(project)
        report = design_member(project, "M1")
        text = steel_member_report_text(report, "project input status")
        self.assertIn("# گزارش طراحی/مکانیک عضو فولادی", text)
        self.assertIn("NOT_VERIFIABLE", text)
        self.assertIn("مرجع مکانیکی است، نه ظرفیت طراحی", text)
        self.assertIn("تنش برشی میانگین روی سطح ناخالص", text)
        self.assertIn("project input status", text)


class CapacityAndVerdictTest(unittest.TestCase):

    def test_every_limit_state_is_listed_with_its_missing_source_reason(self):
        p = cantilever()
        record(p)
        p.analyze()
        rep = design_member(p, "M1")
        self.assertEqual([r.code for r in rep.rows], [c[0] for c in LIMIT_STATES])
        for row in rep.rows:
            self.assertIsNone(row.capacity)
            self.assertEqual(row.status, NOT_VERIFIABLE)
            self.assertIn("G-29", row.reason)

    def test_verdict_is_never_pass_or_fail_without_official_capacities(self):
        p = cantilever()
        record(p)
        p.analyze()
        self.assertEqual(design_member(p, "M1").verdict, NOT_VERIFIABLE)

    def test_complete_demand_record_is_not_mislabeled_as_complete_capacity_design(self):
        p = cantilever()
        record(p)
        p.analyze()
        report = design_member(p, "M1")
        self.assertTrue(report.complete)
        self.assertFalse(report.capacity_complete)
        rendered = steel_member_report_text(report)
        self.assertIn("کامل بودن داده‌های عضو و پوشش تقاضا: True", rendered)
        self.assertIn("کامل بودن کنترل ظرفیت همهٔ حالت‌های حدی: False", rendered)

    def test_demand_and_capacity_are_separate_fields(self):
        p = cantilever()
        record(p)
        p.analyze()
        row = next(r for r in design_member(p, "M1").rows if r.code == "flexure_xz")
        self.assertAlmostEqual(row.demand, P * L, delta=1e-6)
        self.assertIsNone(row.capacity)
        self.assertEqual(row.demand_unit, "N·m")

    def test_evaluate_check_is_not_verifiable_without_capacity(self):
        self.assertEqual(evaluate_check(100.0, None), (NOT_VERIFIABLE, None))
        self.assertEqual(evaluate_check(None, 100.0), (NOT_VERIFIABLE, None))

    def test_evaluate_check_logic_with_a_capacity_value(self):
        status, ratio = evaluate_check(80.0, 100.0)
        self.assertEqual((status, round(ratio, 9)), (PASS, 0.8))
        self.assertEqual(evaluate_check(100.0, 100.0)[0], PASS)
        self.assertEqual(evaluate_check(120.0, 100.0)[0], FAIL)

    def test_evaluate_check_refuses_invalid_numbers(self):
        with self.assertRaises(ValueError):
            evaluate_check(-1.0, 100.0)
        with self.assertRaises(ValueError):
            evaluate_check(10.0, 0.0)
        with self.assertRaises(ValueError):
            evaluate_check(float("inf"), 100.0)
        with self.assertRaises(ValueError):
            evaluate_check(10.0, float("inf"))
        with self.assertRaises(ValueError):
            evaluate_check(True, 100.0)
        with self.assertRaises(ValueError):
            evaluate_check(10.0, True)
        with self.assertRaises(ValueError):
            evaluate_check(10**1000, 100.0)
        with self.assertRaises(ValueError):
            evaluate_check(10.0, 10**1000)
        with self.assertRaises(ValueError):
            evaluate_check(1e308, 1e-308)

    def test_production_workflow_rejects_all_unverified_capacity_injection(self):
        # هیچ نگاشت ظرفیت دلخواهی نباید بتواند از گیت منبع رسمی عبور کند.
        p = cantilever()
        record(p)
        p.analyze()
        test_only = {code: 1e12 for code, *_ in LIMIT_STATES}
        with self.assertRaises(SpaceProjectError):
            design_member(p, "M1", capacity_source=test_only)
        with self.assertRaises(SpaceProjectError):
            design_member(p, "M1", capacity_source={})
        self.assertEqual(design_member(p, "M1").verdict, NOT_VERIFIABLE)

    def test_record_conflict_does_not_block_structural_analysis(self):
        p = cantilever()
        p.add_section("S2", A=0.02, Iy=2e-4, Iz=2e-4, J=3e-4)
        record(p)
        p.assign_member("M1", section="S2")
        self.assertEqual(p.analyze(), {"LC": "verified"})

    def test_conflicting_record_makes_design_incomplete(self):
        p = cantilever()
        p.add_section("S2", A=0.02, Iy=2e-4, Iz=2e-4, J=3e-4)
        record(p)
        p.assign_member("M1", section="S2")
        p.analyze()                              # re-analyse so results are verified: only the conflict can block
        self.assertEqual(p.result_status("LC"), "verified")
        rep = design_member(p, "M1")
        self.assertFalse(rep.complete)
        self.assertTrue(any("ناهمخوان" in r for r in rep.reasons))
        self.assertIsNotNone(rep.demand)
        self.assertNotEqual(rep.demand, {})





class CorrelatedMemberForceStateTest(unittest.TestCase):

    def test_design_report_preserves_synchronized_six_component_station_states(self):
        project = cantilever()
        record(project)
        project.analyze()
        report = design_member(project, "M1", names=("LC",))

        self.assertTrue(report.correlated_force_states)
        state = next(
            row for row in report.correlated_force_states
            if row["result"] == "LC" and row["x"] == 0.0 and row["side"] == "left"
        )
        self.assertEqual(
            set(state),
            {"result", "x", "side", "N", "Vy", "Vz", "T", "My", "Mz"},
        )
        diagram = project.member_diagram("LC", "M1", n_points=24)
        matching = next(
            row for row in diagram["stations"]
            if row["x"] == state["x"] and row["side"] == state["side"]
        )
        for component in ("N", "Vy", "Vz", "T", "My", "Mz"):
            self.assertAlmostEqual(state[component], matching[component])
        self.assertIn("بردار نیروهای هم‌زمان", steel_member_report_text(report))
        self.assertIn("بدون کنترل اندرکنش", steel_member_report_text(report))

    def test_incomplete_analysis_never_exposes_correlated_force_states(self):
        project = cantilever()
        record(project)
        report = design_member(project, "M1")
        self.assertEqual(report.correlated_force_states, ())


class CorrelatedMechanicsReferenceTest(unittest.TestCase):

    def test_same_station_axial_biaxial_bending_shear_and_torsion(self):
        project = cantilever()
        record(project, section_modulus_y=2e-4, section_modulus_z=4e-4)
        project.analyze()
        report = design_member(project, "M1", names=("LC",))
        self.assertTrue(report.correlated_mechanics_states)
        state = next(row for row in report.correlated_mechanics_states
                     if row["result"] == "LC" and row["x"] == 0.0)
        source = next(row for row in report.correlated_force_states
                      if row["result"] == state["result"] and row["x"] == state["x"]
                      and row["side"] == state["side"])
        self.assertAlmostEqual(state["axial_average_Pa"], abs(source["N"]) / 0.01)
        self.assertAlmostEqual(state["flexural_y_abs_Pa"], abs(source["My"]) / 2e-4)
        self.assertAlmostEqual(state["flexural_z_abs_Pa"], abs(source["Mz"]) / 4e-4)
        self.assertAlmostEqual(state["normal_abs_upper_bound_Pa"],
                               abs(source["N"]) / 0.01 + abs(source["My"]) / 2e-4
                               + abs(source["Mz"]) / 4e-4)
        self.assertAlmostEqual(state["average_resultant_shear_Pa"],
                               math.hypot(source["Vy"], source["Vz"]) / 0.01)
        G = 200e9 / (2.0 * (1.0 + 0.3))
        self.assertAlmostEqual(state["shear_modulus_Pa"], G)
        self.assertAlmostEqual(state["twist_rate_rad_per_m"], source["T"] / (G * 2e-4))
        self.assertEqual(state["status"], "MECHANICS_ONLY_NOT_DESIGN_CAPACITY")
        self.assertIn("کران بالای تنش نرمال", steel_member_report_text(report))
        self.assertEqual(report.verdict, NOT_VERIFIABLE)

    def test_missing_one_section_modulus_suppresses_normal_bound(self):
        project = cantilever()
        record(project, section_modulus_y=2e-4)
        project.analyze()
        report = design_member(project, "M1", names=("LC",))
        self.assertTrue(report.correlated_mechanics_states)
        self.assertTrue(all(row["normal_abs_upper_bound_Pa"] is None
                            for row in report.correlated_mechanics_states))

    def test_invalid_torsion_geometry_does_not_abort_member_report(self):
        project = cantilever()
        record(project)
        project.sections["S1"]["J"] = 0.0
        report = design_member(project, "M1")
        self.assertEqual(report.verdict, NOT_VERIFIABLE)
        self.assertEqual(report.correlated_mechanics_states, ())
        self.assertTrue(any("مراجع نیروهای هم‌زمان محاسبه نشد" in reason
                            for reason in report.reasons))
        self.assertIsNotNone(report.elastic_buckling)

    def test_incomplete_analysis_does_not_expose_correlated_mechanics(self):
        project = cantilever()
        record(project, section_modulus_y=2e-4, section_modulus_z=4e-4)
        report = design_member(project, "M1")
        self.assertEqual(report.correlated_mechanics_states, ())

    def test_member_report_emits_axial_average_stress_section_once(self):
        project = cantilever()
        record(project)
        project.analyze()
        report = design_member(project, "M1", names=("LC",))
        rendered = steel_member_report_text(report)
        self.assertEqual(rendered.count("## تنش میانگین محوری"), 1)

    def test_invalid_isotropic_poisson_ratio_does_not_abort_member_report(self):
        for poisson in (-1.1, -1.0, 0.5, 0.6):
            with self.subTest(poisson=poisson):
                project = cantilever()
                record(project)
                project.analyze()
                project.materials["S"]["nu"] = poisson
                report = design_member(project, "M1")
                self.assertEqual(report.verdict, NOT_VERIFIABLE)
                self.assertEqual(report.correlated_mechanics_states, ())
                self.assertTrue(any("مراجع نیروهای هم‌زمان محاسبه نشد" in reason
                                    for reason in report.reasons))
                self.assertIsNotNone(report.elastic_buckling)

    def test_unrepresentable_torsional_rigidity_does_not_abort_member_report(self):
        project = cantilever()
        project.add_material("HUGE_E", E=1e307, nu=0.3)
        project.add_section("HUGE_J", A=0.01, Iy=1e-4, Iz=1e-4, J=1e308)
        project.assign_member("M1", material="HUGE_E", section="HUGE_J")
        record(project, material="HUGE_E", section="HUGE_J")
        project.analyze()
        report = design_member(project, "M1", names=("LC",))
        self.assertEqual(report.verdict, NOT_VERIFIABLE)
        self.assertEqual(report.correlated_mechanics_states, ())
        self.assertTrue(any("مراجع نیروهای هم‌زمان محاسبه نشد" in reason
                            for reason in report.reasons))
        self.assertIsNotNone(report.elastic_buckling)

    def test_correlated_force_station_must_lie_within_member_length(self):
        project = cantilever()
        record(project)
        valid = {"result": "LC", "x": 0.0, "side": "left",
                 "N": 0.0, "Vy": 0.0, "Vz": 0.0, "T": 0.0, "My": 0.0, "Mz": 0.0}
        for station in (-1e-9, L + 1e-9, 1e100):
            with self.subTest(station=station):
                with self.assertRaises(SpaceProjectError):
                    correlated_mechanics_reference(
                        project, "M1", ({**valid, "x": station},)
                    )
        result = correlated_mechanics_reference(
            project, "M1", ({**valid, "x": L},)
        )
        self.assertEqual(result[0]["x"], L)

    def test_correlated_mechanics_rejects_missing_member_with_domain_error(self):
        project = cantilever()
        record(project)
        state = {"result": "LC", "x": 0.0, "side": "left",
                 "N": 0.0, "Vy": 0.0, "Vz": 0.0, "T": 0.0, "My": 0.0, "Mz": 0.0}
        with self.assertRaises(SpaceProjectError):
            correlated_mechanics_reference(project, "MISSING", (state,))

    def test_correlated_force_states_reject_non_sequences_even_when_empty(self):
        project = cantilever()
        record(project)
        for invalid in ({}, None, "invalid"):
            with self.subTest(value=invalid):
                with self.assertRaises(SpaceProjectError):
                    correlated_mechanics_reference(project, "M1", invalid)
        self.assertEqual(correlated_mechanics_reference(project, "M1", []), ())
        self.assertEqual(correlated_mechanics_reference(project, "M1", ()), ())

    def test_malformed_correlated_force_state_is_rejected_cleanly(self):
        project = cantilever()
        record(project)
        valid = {"result": "LC", "x": 0.0, "side": "left",
                 "N": 0.0, "Vy": 0.0, "Vz": 0.0, "T": 0.0, "My": 0.0, "Mz": 0.0}
        for states in ((None,), ({**valid, "side": "middle"},),
                       ({key: value for key, value in valid.items() if key != "T"},),
                       ({**valid, "x": True},)):
            with self.subTest(states=states):
                with self.assertRaises(SpaceProjectError):
                    correlated_mechanics_reference(project, "M1", states)


class ProvisionStatusErrorBoundaryTests(unittest.TestCase):

    def test_registry_lookup_failure_is_reported_as_not_verifiable(self):
        class BrokenRegistry:
            def get_edition(self, code_id, edition_id):
                raise RegistryError("edition not found")

        status, reason = provision_status(
            "tension_yielding", BrokenRegistry(), "AISC", "360-22"
        )
        self.assertEqual(status, NOT_VERIFIABLE)
        self.assertIn("edition not found", reason)

    def test_unexpected_registry_failure_is_not_silently_downgraded(self):
        class BrokenRegistry:
            def get_edition(self, code_id, edition_id):
                raise RuntimeError("unexpected programming failure")

        with self.assertRaisesRegex(RuntimeError, "unexpected programming failure"):
            provision_status(
                "tension_yielding", BrokenRegistry(), "AISC", "360-22"
            )


if __name__ == "__main__":
    unittest.main()
