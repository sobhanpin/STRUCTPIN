"""مدل گزارش: واکنش‌ها و نیروهای انتهای عضو از سرویس نمای نتیجه (همان داده‌ای که رابط استفاده می‌کند)؛
برچسب I/J، گره‌ها، دستگاه‌ها، و رفتار stale/failed/missing. بدون Qt."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from full_fixture import full_model  # noqa: E402

from structpin.services.engineering_report import build_report  # noqa: E402
from structpin.services.result_view import result_view  # noqa: E402


class SharedSourceTest(unittest.TestCase):

    def setUp(self):
        self.p = full_model()
        self.p.analyze()
        self.model = build_report(self.p)
        self.dl = next(r for r in self.model.results if r.name == "DL")

    def test_report_reactions_are_exactly_the_gui_reactions(self):
        view = result_view(self.p, "DL")
        gui = {row[0]: row[1:] for row in view["reactions"]}
        rep = {n: vals for n, vals in self.dl.reactions}
        self.assertEqual(rep, {k: tuple(v) for k, v in gui.items()})

    def test_report_member_ends_are_exactly_the_gui_member_ends(self):
        view = result_view(self.p, "DL")
        gui = [(e["member"], e["end"], e["node"], e["local"], e["global"]) for e in view["member_ends"]]
        self.assertEqual(list(self.dl.member_ends), gui)

    def test_legacy_end_actions_field_is_kept_and_agrees_with_member_ends(self):
        for mid, qi, qj in self.dl.end_actions:
            i_end = next(e for e in self.dl.member_ends if e[0] == mid and e[1] == "I")
            j_end = next(e for e in self.dl.member_ends if e[0] == mid and e[1] == "J")
            self.assertEqual(i_end[3], qi)
            self.assertEqual(j_end[3], qj)


class LabelsAndNumbersTest(unittest.TestCase):

    def setUp(self):
        self.p = full_model()
        self.p.analyze()
        self.dl = next(r for r in build_report(self.p).results if r.name == "DL")

    def _end(self, mid, end):
        return next(e for e in self.dl.member_ends if e[0] == mid and e[1] == end)

    def test_every_member_has_exactly_one_I_and_one_J_end_with_its_node_ids(self):
        for mid, d in self.p.members.items():
            self.assertEqual(self._end(mid, "I")[2], d["i"])
            self.assertEqual(self._end(mid, "J")[2], d["j"])
        self.assertEqual(len(self.dl.member_ends), 2 * len(self.p.members))

    def test_base_global_end_action_is_the_support_reaction(self):
        # col I در c1 دقیقاً واکنش تکیه‌گاه c1 است (تعادل گره)
        glb = self._end("col", "I")[4]
        reaction = dict(self.dl.reactions)["c1"]
        for k in range(6):
            self.assertAlmostEqual(glb[k], reaction[k], delta=1e-6)
        self.assertAlmostEqual(glb[2], 6300.0, delta=1e-6)     # Fz: 1500 + 800×6 N
        self.assertAlmostEqual(glb[4], -14400.0, delta=1e-6)   # My: −800·6²/2 N·m

    def test_global_and_local_values_are_both_present_for_every_end(self):
        for e in self.dl.member_ends:
            self.assertEqual(len(e[3]), 6)
            self.assertEqual(len(e[4]), 6)

    def test_units_for_reactions_are_newton_and_newton_metre(self):
        from structpin.unit_names import FORCE, MOMENT
        self.assertEqual((FORCE, MOMENT), ("N", "N·m"))


class NonVerifiedStatesTest(unittest.TestCase):

    def test_stale_result_has_no_reactions_or_end_actions(self):
        p = full_model()
        p.analyze()
        p.move_node("b2", 6.2, 0.0, 3.0)
        r = next(x for x in build_report(p).results if x.name == "DL")
        self.assertEqual(r.status, "stale")
        self.assertEqual(r.reactions, ())
        self.assertEqual(r.member_ends, ())
        self.assertEqual(r.end_actions, ())

    def test_failed_result_reports_engine_reason_and_no_ends(self):
        p = full_model()
        p.results["DL"] = {"fingerprint": p.analysis_digest(), "kind": "case", "failed": "singular test"}
        r = next(x for x in build_report(p).results if x.name == "DL")
        self.assertEqual(r.status, "failed")
        self.assertIn("singular test", r.reason)
        self.assertEqual(r.member_ends, ())

    def test_missing_result_has_no_numbers(self):
        r = next(x for x in build_report(full_model()).results if x.name == "DL")
        self.assertEqual(r.status, "missing")
        self.assertEqual(r.member_ends, ())
        self.assertEqual(r.reactions, ())


if __name__ == "__main__":
    unittest.main()
