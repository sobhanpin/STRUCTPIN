"""مدل گزارش مهندسی: فقط نتیجهٔ معتبر و جاری، رد نتیجهٔ قدیمی/ناموفق، NOT_VERIFIABLE فولاد، و مقادیر تحلیلی."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from full_fixture import full_model  # noqa: E402

from structpin.services.engineering_report import build_report, model_fingerprint  # noqa: E402
from structpin.services.space_project import SpaceProject  # noqa: E402


def simply_supported(w=1000.0, L=4.0):
    p = SpaceProject("ss")
    p.add_material("S", E=200e9, nu=0.3)
    p.add_section("S1", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    p.add_node("A", 0, 0, 0)
    p.add_node("B", L, 0, 0)
    p.add_member("M1", "A", "B", material="S", section="S1")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True)
    p.set_restraint("B", uy=True, uz=True)
    p.add_load_case("LC")
    p.add_member_udl("LC", "M1", qz=-w)
    return p


class VerifiedOnlyTest(unittest.TestCase):

    def test_unanalysed_model_carries_no_numbers(self):
        m = build_report(full_model())
        for r in m.results:
            self.assertEqual(r.status, "missing")
            self.assertEqual(r.displacements, ())
            self.assertEqual(r.end_actions, ())
            self.assertIsNone(r.max_displacement)
        self.assertEqual(m.diagrams, ())
        self.assertTrue(all(not e.complete for e in m.envelopes))

    def test_stale_results_carry_reason_but_no_numbers(self):
        p = full_model()
        p.analyze()
        p.move_node("b2", 6.2, 0.0, 3.0)
        m = build_report(p)
        stale = [r for r in m.results if r.status == "stale"]
        self.assertEqual(len(stale), 3)
        for r in stale:
            self.assertEqual(r.displacements, ())
            self.assertEqual(r.reactions, ())
            self.assertIn("قدیمی", r.reason)
        self.assertEqual(m.diagrams, ())

    def test_failed_result_reports_engine_message_without_numbers(self):
        p = full_model()
        p.results["DL"] = {"fingerprint": p.analysis_digest(), "kind": "case", "failed": "singular test"}
        m = build_report(p)
        r = next(x for x in m.results if x.name == "DL")
        self.assertEqual(r.status, "failed")
        self.assertIn("singular test", r.reason)
        self.assertEqual(r.displacements, ())

    def test_verified_results_carry_displacements_reactions_and_end_actions(self):
        p = full_model()
        p.analyze()
        m = build_report(p)
        dl = next(r for r in m.results if r.name == "DL")
        self.assertEqual(dl.status, "verified")
        self.assertTrue(dl.displacements)
        self.assertTrue(dl.reactions)
        self.assertTrue(dl.end_actions)
        self.assertIsNotNone(dl.max_displacement)

    def test_reaction_balances_applied_loads_in_full_model(self):
        p = full_model()
        p.analyze()
        dl = next(r for r in build_report(p).results if r.name == "DL")
        total_fz = sum(vals[2] for _n, vals in dl.reactions)
        applied = 1500.0 + 800.0 * 6.0          # nodal load + UDL over the 6 m beam
        self.assertAlmostEqual(total_fz, applied, delta=1e-6)


class DiagramAndEnvelopeTest(unittest.TestCase):

    def test_diagrams_are_included_only_for_verified_results(self):
        p = full_model()
        p.analyze()
        m = build_report(p)
        names = {d.result for d in m.diagrams}
        self.assertEqual(names, {"DL", "LL", "ULS"})
        self.assertEqual({d.plane for d in m.diagrams}, {"xy", "xz"})

    def test_envelope_is_complete_for_verified_model_and_names_governing_case(self):
        p = full_model()
        p.analyze()
        m = build_report(p)
        beam = next(e for e in m.envelopes if e.member == "beam")
        self.assertTrue(beam.complete)
        mxz = next(r for r in beam.rows if r[0].startswith("|M| صفحهٔ xz"))
        self.assertEqual(mxz[3], "ULS")
        # beam b1→b2 is a cantilever from the rigid joint at b1 (free end b2): root moment = wL²/2
        self.assertAlmostEqual(mxz[1], 1.35 * 800.0 * 6.0 ** 2 / 2.0, delta=1e-6)          # 19440 N·m

    def test_simply_supported_governing_moment_and_shear_match_textbook(self):
        p = simply_supported(w=1000.0, L=4.0)
        p.analyze()
        m = build_report(p)
        env = m.envelopes[0]
        rows = {r[0]: r for r in env.rows}
        self.assertAlmostEqual(rows["|M| صفحهٔ xz"][1], 1000.0 * 4.0 ** 2 / 8.0, delta=1e-6)
        self.assertAlmostEqual(rows["|V| صفحهٔ xz"][1], 1000.0 * 4.0 / 2.0, delta=1e-6)

    def test_zero_envelope_value_carries_no_governing_case(self):
        p = simply_supported()
        p.analyze()
        env = build_report(p).envelopes[0]
        n_max = next(r for r in env.rows if r[0].startswith("N (کشش"))
        self.assertEqual(n_max[1], 0.0)
        self.assertIsNone(n_max[3])          # no fabricated load-case label for a zero force

    def test_envelope_is_refused_after_edit(self):
        p = simply_supported()
        p.analyze()
        p.move_node("B", 4.5, 0.0, 0.0)
        env = build_report(p).envelopes[0]
        self.assertFalse(env.complete)
        self.assertEqual(env.rows, ())


class SteelStatusTest(unittest.TestCase):

    def test_steel_checks_are_never_pass_or_fail_and_carry_reasons(self):
        p = full_model()
        p.analyze()
        m = build_report(p)
        beam = next(s for s in m.steel if s.member == "beam")
        self.assertEqual(beam.verdict, "NOT_VERIFIABLE")
        self.assertFalse(beam.complete is True and beam.verdict == "PASS")
        for row in beam.rows:
            self.assertEqual(row[5], "NOT_VERIFIABLE")
            self.assertIsNone(row[4])
            self.assertIn("G-29", row[6])

    def test_member_without_record_reports_missing_record(self):
        p = full_model()
        p.analyze()
        col = next(s for s in build_report(p).steel if s.member == "col")
        self.assertIsNone(col.record)
        self.assertTrue(any("رکورد فولاد" in r for r in col.reasons))
        self.assertEqual(col.verdict, "NOT_VERIFIABLE")

    def test_demand_is_shown_separately_from_capacity(self):
        p = full_model()
        p.analyze()
        beam = next(s for s in build_report(p).steel if s.member == "beam")
        flex = next(r for r in beam.rows if r[0].startswith("خمش: حالت حدی لنگر (صفحهٔ xz)"))
        self.assertIsNotNone(flex[1])
        self.assertIsNone(flex[4])


class ReproducibilityTest(unittest.TestCase):

    def test_identical_projects_give_identical_report_fingerprint(self):
        a = full_model()
        a.analyze()
        b = full_model()
        b.analyze()
        self.assertEqual(model_fingerprint(build_report(a)), model_fingerprint(build_report(b)))

    def test_changed_load_changes_report_fingerprint(self):
        a = full_model()
        a.analyze()
        b = full_model()
        b.add_nodal_load("DL", "b2", fz=-10.0)
        b.analyze()
        self.assertNotEqual(model_fingerprint(build_report(a)), model_fingerprint(build_report(b)))


if __name__ == "__main__":
    unittest.main()
