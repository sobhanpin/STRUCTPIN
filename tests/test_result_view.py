"""نمای نتیجه (واکنش و نیروهای انتهای عضو): مقدارها با خروجی حل‌گر برابرند، تعادل گره برقرار است،
و نتیجه‌های غیرمعتبر هیچ عددی نشان نمی‌دهند. بدون Qt."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from full_fixture import full_model  # noqa: E402

from structpin.services.result_view import CONVENTIONS, equilibrium_residuals, result_view  # noqa: E402
from structpin.services.space_project import SpaceProject  # noqa: E402


def cantilever(p_load=-1000.0, L=3.0):
    p = SpaceProject("cant")
    p.add_material("S", E=200e9, nu=0.3)
    p.add_section("SEC", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    p.add_node("A", 0, 0, 0)
    p.add_node("B", L, 0, 0)
    p.add_member("M1", "A", "B", material="S", section="SEC")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
    p.add_load_case("LC")
    p.add_nodal_load("LC", "B", fz=p_load)
    return p


def inclined():
    """عضو مورب در فضا با محور محلی غیرتراز: آزمون دوران کامل نیروها."""
    p = SpaceProject("incl")
    p.add_material("S", E=200e9, nu=0.3)
    p.add_section("SEC", A=0.01, Iy=1e-4, Iz=3e-4, J=2e-4)
    p.add_node("A", 0, 0, 0)
    p.add_node("B", 2.0, 1.5, 2.5)
    p.add_node("C", 4.0, 0.5, 1.0)
    p.add_member("M1", "A", "B", material="S", section="SEC")
    p.add_member("M2", "B", "C", material="S", section="SEC")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
    p.add_load_case("LC")
    p.add_nodal_load("LC", "B", fx=300.0, fy=-200.0, fz=-900.0, mx=40.0)
    p.add_member_udl("LC", "M2", qz=-150.0)
    p.analyze()
    return p


class VerifiedValuesTest(unittest.TestCase):

    def setUp(self):
        self.p = full_model()
        self.p.analyze()
        self.v = result_view(self.p, "DL")
        self.r = self.p.verified_result("DL")

    def test_displacement_rows_equal_solver_output_exactly(self):
        rows = {row[0]: row[1:] for row in self.v["displacements"]}
        for nid, vals in self.r["displacements"].items():
            self.assertEqual(rows[nid], tuple(vals))

    def test_reactions_are_solver_reactions_at_restrained_nodes_only(self):
        rows = {row[0]: row[1:] for row in self.v["reactions"]}
        self.assertEqual(set(rows), set(self.p.restraints))
        for nid in self.p.restraints:
            self.assertEqual(rows[nid], tuple(self.r["reactions"][nid]))

    def test_local_end_actions_equal_solver_end_actions_with_correct_labels(self):
        ends = {(e["member"], e["end"]): e for e in self.v["member_ends"]}
        for mid, (qi, qj) in self.r["member_end_actions"].items():
            d = self.p.members[mid]
            self.assertEqual(ends[(mid, "I")]["node"], d["i"])
            self.assertEqual(ends[(mid, "J")]["node"], d["j"])
            self.assertEqual(ends[(mid, "I")]["local"], tuple(qi))
            self.assertEqual(ends[(mid, "J")]["local"], tuple(qj))

    def test_base_reaction_equals_the_member_end_action_it_balances(self):
        base = next(e for e in self.v["member_ends"] if e["member"] == "col" and e["end"] == "I")
        reaction = dict((row[0], row[1:]) for row in self.v["reactions"])["c1"]
        for k in range(6):
            self.assertAlmostEqual(base["global"][k], reaction[k], delta=1e-6)

    def test_cantilever_base_moment_magnitude_is_PL_and_force_is_P(self):
        p = cantilever(p_load=-1000.0, L=3.0)
        p.analyze()
        v = result_view(p, "LC")
        base = next(e for e in v["member_ends"] if e["end"] == "I")
        self.assertAlmostEqual(base["global"][2], 1000.0, delta=1e-6)     # Fz = +P (upward)
        self.assertAlmostEqual(abs(base["global"][4]), 3000.0, delta=1e-6)  # |My| = P·L

    def test_conventions_name_units_and_the_equilibrium_rule(self):
        text = " ".join(CONVENTIONS)
        self.assertIn("N", text)
        self.assertIn("N·m", text)
        self.assertIn("تعادل", text)


class EquilibriumTest(unittest.TestCase):

    def test_equilibrium_holds_at_every_node_for_each_case_and_combination(self):
        p = full_model()
        p.analyze()
        for name in ("DL", "LL", "ULS"):
            res = equilibrium_residuals(p, name)
            worst = max(max(abs(v) for v in r) for r in res.values())
            self.assertLess(worst, 1e-6, name)

    def test_equilibrium_holds_for_an_inclined_frame_with_distributed_load(self):
        p = inclined()
        res = equilibrium_residuals(p, "LC")
        worst = max(max(abs(v) for v in r) for r in res.values())
        self.assertLess(worst, 1e-6)

    def test_residuals_refused_for_non_verified_results(self):
        p = full_model()
        with self.assertRaises(ValueError):
            equilibrium_residuals(p, "DL")


class StateTest(unittest.TestCase):

    def assert_no_numbers(self, v):
        self.assertEqual(v["displacements"], [])
        self.assertEqual(v["reactions"], [])
        self.assertEqual(v["member_ends"], [])

    def test_missing_result_carries_message_and_no_numbers(self):
        v = result_view(full_model(), "DL")
        self.assertEqual(v["status"], "missing")
        self.assertIn("اجرا نشده", v["message"])
        self.assert_no_numbers(v)

    def test_stale_result_carries_message_and_no_numbers(self):
        p = full_model()
        p.analyze()
        p.move_node("b2", 6.2, 0.0, 3.0)
        v = result_view(p, "DL")
        self.assertEqual(v["status"], "stale")
        self.assertIn("قدیمی", v["message"])
        self.assert_no_numbers(v)

    def test_failed_result_reports_the_engine_reason_and_no_numbers(self):
        p = full_model()
        p.results["DL"] = {"fingerprint": p.analysis_digest(), "kind": "case", "failed": "singular test"}
        v = result_view(p, "DL")
        self.assertEqual(v["status"], "failed")
        self.assertIn("singular test", v["message"])
        self.assert_no_numbers(v)

    def test_verified_result_has_no_message(self):
        p = full_model()
        p.analyze()
        self.assertEqual(result_view(p, "DL")["message"], "")


if __name__ == "__main__":
    unittest.main()
