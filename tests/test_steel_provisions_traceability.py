"""ردیابی تقاضا، وضعیت مدارک رسمی، و ابعاد هندسی مشتق‌شدهٔ عضو فولادی.

هیچ ضابطه، ضریب، یا حد مجاز آیین‌نامه‌ای در این آزمون‌ها نیست. نسبت لاغری تنها از شعاع ژیراسیون
(مکانیک محض: r = √(I/A)) محاسبه می‌شود و حدش NOT_VERIFIABLE است.
"""

import math
import unittest

from structpin.codes import CodeRegistry
from structpin.design.steel.tension import TENSION_FORMULA_IDS
from structpin.services.space_project import SpaceProject
from structpin.services.steel_design import (
    LIMIT_STATES, NOT_VERIFIABLE, REGISTERED_FORMULA_IDS, design_member, provision_status, slenderness,
)

L = 3.0


def member(iy=1e-4, iz=4e-4, a=0.01, with_record=True, load=-1000.0):
    p = SpaceProject("trace")
    p.add_material("S", E=200e9, nu=0.3)
    p.add_section("S1", A=a, Iy=iy, Iz=iz, J=2e-4)
    p.add_node("A", 0, 0, 0)
    p.add_node("B", L, 0, 0)
    p.add_member("M1", "A", "B", material="S", section="S1")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
    p.add_load_case("LC")
    p.add_nodal_load("LC", "B", fz=load)
    if with_record:
        p.set_steel_member("M1", section="S1", material="S", effective_length_y=L, effective_length_z=L)
    return p


class DoubleRegistry:
    """جایگزین آزمایشی رجیستری (فقط برای سنجش منطق وضعیت؛ داده رسمی نیست)."""

    class _Ed:
        def __init__(self, formulas):
            self.formulas = formulas

    def __init__(self, formulas=(), problems=()):
        self._formulas = {f: object() for f in formulas}
        self._problems = list(problems)

    def get_edition(self, code_id, edition_id):
        return self._Ed(self._formulas)

    def formula_problems(self, code_id, edition_id, formula_id):
        return list(self._problems)


class SlendernessTest(unittest.TestCase):

    def test_radius_of_gyration_and_slenderness_match_mechanics(self):
        p = member(iy=1e-4, iz=4e-4, a=0.01)
        s = slenderness(p, "M1")
        self.assertAlmostEqual(s["y"]["radius_of_gyration_m"], math.sqrt(1e-4 / 0.01), places=12)   # 0.1 m
        self.assertAlmostEqual(s["z"]["radius_of_gyration_m"], math.sqrt(4e-4 / 0.01), places=12)   # 0.2 m
        self.assertAlmostEqual(s["y"]["slenderness"], L / 0.1, places=9)                            # 30
        self.assertAlmostEqual(s["z"]["slenderness"], L / 0.2, places=9)                            # 15

    def test_slenderness_limit_is_always_not_verifiable(self):
        s = slenderness(member(), "M1")
        for axis in ("y", "z"):
            self.assertEqual(s[axis]["limit"], NOT_VERIFIABLE)
            self.assertIn("G-29", s[axis]["limit_reason"])

    def test_no_slenderness_without_a_steel_record(self):
        self.assertIsNone(slenderness(member(with_record=False), "M1"))

    def test_design_report_carries_slenderness_as_geometry_not_verdict(self):
        rep = design_member(member(), "M1")
        self.assertIsNotNone(rep.slenderness)
        self.assertEqual(rep.verdict, NOT_VERIFIABLE)


class DemandTraceabilityTest(unittest.TestCase):

    def test_demand_rows_name_result_fingerprint_station_and_sign_convention(self):
        p = member()
        p.analyze()
        rep = design_member(p, "M1")
        row = next(r for r in rep.rows if r.code == "shear_xz")
        self.assertIsNotNone(row.trace)
        self.assertEqual(row.trace["result"], "LC")
        self.assertEqual(row.trace["analysis_fingerprint"], p.analysis_digest()[:16])
        self.assertIn("x_m", row.trace)
        self.assertIn("side", row.trace)
        self.assertIn("قدر مطلق", row.trace["sign_convention"])

    def test_trace_points_to_the_station_of_the_governing_moment(self):
        # طرهٔ با بار نوک: لنگر بیشینه در گیردار (x = 0) و صفر در نوک است (مکانیک کلاسیک)
        p = member()
        p.analyze()
        row = next(r for r in design_member(p, "M1").rows if r.code == "flexure_xz")
        self.assertAlmostEqual(row.trace["x_m"], 0.0, delta=1e-9)
        self.assertEqual(row.trace["side"], "left")
        self.assertAlmostEqual(row.demand, 1000.0 * L, delta=1e-6)

    def test_no_trace_without_verified_demand(self):
        p = member()
        rep = design_member(p, "M1")
        self.assertTrue(all(r.trace is None for r in rep.rows))

    def test_stale_result_produces_no_trace(self):
        p = member()
        p.analyze()
        p.move_node("B", L + 0.5, 0, 0)
        rep = design_member(p, "M1")
        self.assertTrue(all(r.trace is None for r in rep.rows))

    def test_trace_changes_when_analysis_changes(self):
        p = member()
        p.analyze()
        before = next(r for r in design_member(p, "M1").rows if r.code == "shear_xz").trace["analysis_fingerprint"]
        p.add_nodal_load("LC", "B", fz=-50.0)
        p.analyze()
        after = next(r for r in design_member(p, "M1").rows if r.code == "shear_xz").trace["analysis_fingerprint"]
        self.assertNotEqual(before, after)


class ProvisionStatusTest(unittest.TestCase):

    def test_no_pinned_edition_is_reported_as_no_official_source(self):
        status, reason = provision_status("tension_yielding")
        self.assertEqual(status, NOT_VERIFIABLE)
        self.assertIn("پین نشده", reason)

    def test_real_registry_without_the_edition_reports_registry_message(self):
        reg = CodeRegistry()
        status, reason = provision_status("tension_yielding", reg, "NO.CODE", "NO.ED")
        self.assertEqual(status, NOT_VERIFIABLE)
        self.assertIn("قابل خواندن نیست", reason)

    def test_registered_formula_identifier_matches_the_tension_module(self):
        self.assertEqual(REGISTERED_FORMULA_IDS["tension_yielding"], TENSION_FORMULA_IDS["gross_yielding"])
        self.assertEqual(REGISTERED_FORMULA_IDS["tension_rupture"], TENSION_FORMULA_IDS["net_rupture"])

    def test_unregistered_formula_is_reported(self):
        reg = DoubleRegistry(formulas=())
        status, reason = provision_status("tension_yielding", reg, "C", "E")
        self.assertEqual(status, NOT_VERIFIABLE)
        self.assertIn("ثبت نشده", reason)

    def test_formula_with_problems_is_reported_with_the_problems(self):
        reg = DoubleRegistry(formulas=[REGISTERED_FORMULA_IDS["tension_yielding"]],
                             problems=["بازبینی امضاشده ندارد"])
        status, reason = provision_status("tension_yielding", reg, "C", "E")
        self.assertEqual(status, NOT_VERIFIABLE)
        self.assertIn("بازبینی امضاشده ندارد", reason)

    def test_ready_formula_still_does_not_produce_a_capacity_or_a_verdict(self):
        reg = DoubleRegistry(formulas=[REGISTERED_FORMULA_IDS["tension_yielding"]], problems=[])
        status, reason = provision_status("tension_yielding", reg, "C", "E")
        self.assertEqual(status, NOT_VERIFIABLE)
        self.assertIn("متصل نیست", reason)
        p = member()
        p.analyze()
        rep = design_member(p, "M1", registry=reg, code_id="C", edition_id="E")
        row = next(r for r in rep.rows if r.code == "tension_yielding")
        self.assertIsNone(row.capacity)
        self.assertEqual(row.status, NOT_VERIFIABLE)
        self.assertIn("متصل نیست", row.reason)
        self.assertEqual(rep.verdict, NOT_VERIFIABLE)

    def test_limit_states_without_identifier_say_so(self):
        status, reason = provision_status("shear_xy", DoubleRegistry(), "C", "E")
        self.assertEqual(status, NOT_VERIFIABLE)
        self.assertIn("شناسه‌ای", reason)

    def test_every_limit_state_row_remains_not_verifiable_with_registry_pinned(self):
        p = member()
        p.analyze()
        reg = DoubleRegistry(formulas=[REGISTERED_FORMULA_IDS["tension_yielding"],
                                       REGISTERED_FORMULA_IDS["tension_rupture"]], problems=[])
        rep = design_member(p, "M1", registry=reg, code_id="C", edition_id="E")
        self.assertEqual(len(rep.rows), len(LIMIT_STATES))
        self.assertTrue(all(r.status == NOT_VERIFIABLE for r in rep.rows))
        self.assertTrue(all(r.capacity is None for r in rep.rows))


if __name__ == "__main__":
    unittest.main()


class ReportIntegrationTest(unittest.TestCase):

    def test_report_model_carries_slenderness_traces_and_provision_note(self):
        from structpin.services.engineering_report import build_report
        p = member()
        p.analyze()
        m = build_report(p)
        sr = next(s for s in m.steel if s.member == "M1")
        self.assertIsNotNone(sr.slenderness)
        self.assertAlmostEqual(sr.slenderness["y"]["slenderness"], L / 0.1, places=9)
        self.assertTrue(any(t and t["result"] == "LC" for t in sr.traces))
        self.assertIn("پین نشده", sr.provision_note)

    def test_report_model_for_unanalysed_member_has_no_trace_or_numbers(self):
        from structpin.services.engineering_report import build_report
        sr = next(s for s in build_report(member()).steel if s.member == "M1")
        self.assertTrue(all(t is None for t in sr.traces))
        self.assertTrue(all(r[1] is None for r in sr.rows))
