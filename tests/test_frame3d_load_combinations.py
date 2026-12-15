"""تست‌های سیستم ترکیب بار Frame3D (جمع آثار، جداسازی، بازیابی، اعتبارسنجی).

مرجع: روابط بستهٔ تیر و برهم‌نهی خطی؛ و تحلیل جداگانهٔ هر الگوی بار.

اجرا (ریشهٔ مخزن):
    PYTHONPATH=src python -m unittest discover -s tests -p "test_frame3d_load_combinations.py" -v
"""

import math
import unittest

from structpin.fem.frame3d import solve_space_frame
from structpin.model.space_model import SpaceModel
from structpin.model.structural_model import ModelError
from structpin.services.load_combinations_3d import (
    LoadCase,
    LoadCombination,
    analyze_combinations,
)

E, NU = 2.0e11, 0.3
A, IY, IZ, J = 0.01, 2.0e-5, 5.0e-5, 3.0e-5
L = 6.0


def _ss_base():
    m = SpaceModel("ss")
    m.add_material("s", E, NU)
    m.add_section("S", A, IY, IZ, J)
    m.add_node(1, 0.0, 0.0, 0.0)
    m.add_node(2, L / 2, 0.0, 0.0)
    m.add_node(3, L, 0.0, 0.0)
    m.add_member(1, 1, 2, "s", "S")
    m.add_member(2, 2, 3, "s", "S")
    m.add_restraint(1, ux=True, uy=True, uz=True, rx=True)
    m.add_restraint(3, uy=True, uz=True)
    return m


def _cases():
    return [
        LoadCase("P_mid", nodal=((2, 0.0, -1000.0, 0.0, 0.0, 0.0, 0.0),)),
        LoadCase("Q_udl", udl=((1, 0.0, -500.0, 0.0), (2, 0.0, -500.0, 0.0))),
    ]


def _rel(test, actual, expected, rel=1e-10, abs_tol=1e-14):
    test.assertTrue(
        math.isclose(actual, expected, rel_tol=rel, abs_tol=abs_tol),
        msg=f"actual={actual!r} expected={expected!r}",
    )


def _flat(result):
    out = []
    for d in (result.displacements, result.reactions, result.member_end_actions):
        for k in sorted(d):
            v = d[k]
            if isinstance(v, tuple) and v and isinstance(v[0], tuple):
                for part in v:
                    out.extend(part)
            else:
                out.extend(v)
    return out


class SuperpositionTest(unittest.TestCase):
    """جمع آثار: نتیجهٔ ترکیب = Σ ضریب × نتیجهٔ الگوی جداگانه (برای مدل خطی)."""

    def setUp(self):
        self.base = _ss_base()
        self.cases = _cases()
        self.combos = [
            LoadCombination("C1", (("P_mid", 1.0), ("Q_udl", 1.0))),
            LoadCombination("C2", (("P_mid", 1.3), ("Q_udl", -0.7))),
            LoadCombination("C3", (("Q_udl", 2.0),)),
        ]
        self.results = analyze_combinations(self.base, self.cases, self.combos)
        self.single = {}
        for case in self.cases:
            ui = SpaceModel("single")
            ui = self._single_model(case)
            self.single[case.name] = solve_space_frame(ui)

    def _single_model(self, case):
        m = _ss_base()
        for node, fx, fy, fz, mx, my, mz in case.nodal:
            m.add_nodal_load(node, fx, fy, fz, mx, my, mz)
        for member, qx, qy, qz in case.udl:
            m.add_member_udl(member, qx, qy, qz)
        for member, a, px, py, pz in case.points:
            m.add_member_point(member, a, px, py, pz)
        return m

    def test_combination_equals_factored_sum_of_individual_cases(self):
        for combo in self.combos:
            with self.subTest(combo=combo.name):
                got = _flat(self.results[combo.name])
                expected = [0.0] * len(got)
                for case_name, f in combo.factors:
                    part = _flat(self.single[case_name])
                    expected = [e + f * p for e, p in zip(expected, part)]
                for g, e in zip(got, expected):
                    _rel(self, g, e, rel=1e-10, abs_tol=1e-9)

    def test_midspan_response_matches_closed_form_superposition(self):
        aP = -1000.0 * L ** 3 / (48 * E * IZ)
        aQ = -5 * 500.0 * L ** 4 / (384 * E * IZ)
        for combo_name, (fp, fq) in {"C1": (1.0, 1.0), "C2": (1.3, -0.7), "C3": (0.0, 2.0)}.items():
            with self.subTest(combo=combo_name):
                _rel(self, self.results[combo_name].displacements[2][1], fp * aP + fq * aQ, rel=1e-9)


class IsolationTest(unittest.TestCase):
    """جداسازی: مدل پایه بدون تغییر می‌ماند و ترتیب تحلیل ترکیب‌ها بر نتایج اثری ندارد."""

    def test_base_model_is_not_modified_by_analysis(self):
        base = _ss_base()
        before = (len(base.nodal_loads), len(base.member_udls), len(base.member_points), len(base.restraints))
        analyze_combinations(base, _cases(), [LoadCombination("C1", (("P_mid", 1.0),))])
        after = (len(base.nodal_loads), len(base.member_udls), len(base.member_points), len(base.restraints))
        self.assertEqual(before, after)

    def test_results_do_not_depend_on_order_or_other_combinations(self):
        base = _ss_base()
        c2 = LoadCombination("C2", (("P_mid", 1.3), ("Q_udl", -0.7)))
        alone = analyze_combinations(base, _cases(), [c2])["C2"]
        mixed = analyze_combinations(
            base, _cases(),
            [LoadCombination("C1", (("P_mid", 1.0), ("Q_udl", 1.0))), c2, LoadCombination("C3", (("Q_udl", 2.0),))],
        )["C2"]
        for a, b in zip(_flat(alone), _flat(mixed)):
            _rel(self, a, b, rel=1e-12, abs_tol=1e-15)

    def test_loads_placed_directly_on_base_model_are_rejected(self):
        base = _ss_base()
        base.add_nodal_load(2, fy=-1.0)
        with self.assertRaises(ModelError):
            analyze_combinations(base, _cases(), [LoadCombination("C1", (("P_mid", 1.0),))])


class MixedCaseCantileverTest(unittest.TestCase):
    """طره با سه نوع بار در یک الگو و یک الگوی دیگر: جواب بستهٔ جمع آثار.

    نوک (روی X، صفحهٔ xy، Iz):
        δ = P L³/(3EI) + Q a²(3L−a)/(6EI) + q L⁴/(8EI)
    """

    Lc = 3.0
    P, Q, a, q = 1000.0, 600.0, 1.0, 200.0

    def _base(self):
        m = SpaceModel("cant")
        m.add_material("s", E, NU)
        m.add_section("S", A, IY, IZ, J)
        m.add_node(1, 0.0, 0.0, 0.0)
        m.add_node(2, self.Lc, 0.0, 0.0)
        m.add_member(1, 1, 2, "s", "S")
        m.add_restraint(1, True, True, True, True, True, True)
        return m

    def test_mixed_load_case_matches_closed_form_superposition(self):
        cases = [
            LoadCase(
                "Mixed",
                nodal=((2, 0.0, -self.P, 0.0, 0.0, 0.0, 0.0),),
                udl=((1, 0.0, -self.q, 0.0),),
                points=((1, self.a, 0.0, -self.Q, 0.0),),
            ),
            LoadCase("Empty"),
        ]
        combos = [LoadCombination("ULT", (("Mixed", 1.5),)), LoadCombination("ZERO", (("Empty", 1.0),))]
        res = analyze_combinations(self._base(), cases, combos)
        Lc = self.Lc
        exact = self.P * Lc ** 3 / (3 * E * IZ) + self.Q * self.a ** 2 * (3 * Lc - self.a) / (6 * E * IZ) + self.q * Lc ** 4 / (8 * E * IZ)
        _rel(self, res["ULT"].displacements[2][1], -1.5 * exact, rel=1e-9)
        for v in _flat(res["ZERO"]):
            self.assertAlmostEqual(v, 0.0, places=12)


class PermutationAndNoLeakageTest(unittest.TestCase):
    """همهٔ ترتیب‌های ممکن ترکیب‌ها باید نتیجهٔ یکسان بدهند (بدون نشت بین تحلیل‌ها)."""

    def test_all_orderings_give_identical_results_for_every_combination(self):
        import itertools
        combos = [
            LoadCombination("C1", (("P_mid", 1.0), ("Q_udl", 1.0))),
            LoadCombination("C2", (("P_mid", 1.3), ("Q_udl", -0.7))),
            LoadCombination("C3", (("Q_udl", 2.0),)),
        ]
        reference = None
        for order in itertools.permutations(combos):
            res = analyze_combinations(_ss_base(), _cases(), list(order))
            snapshot = {c.name: _flat(res[c.name]) for c in combos}
            if reference is None:
                reference = snapshot
                continue
            for name in reference:
                for a, b in zip(reference[name], snapshot[name]):
                    _rel(self, b, a, rel=1e-12, abs_tol=1e-15)

    def test_repeated_analysis_with_same_inputs_is_deterministic(self):
        combo = [LoadCombination("C2", (("P_mid", 1.3), ("Q_udl", -0.7)))]
        first = _flat(analyze_combinations(_ss_base(), _cases(), combo)["C2"])
        second = _flat(analyze_combinations(_ss_base(), _cases(), combo)["C2"])
        self.assertEqual(first, second)


class RetrievalTest(unittest.TestCase):

    def test_stored_results_are_retrievable_by_name_and_are_copies(self):
        res = analyze_combinations(_ss_base(), _cases(), [LoadCombination("C1", (("P_mid", 1.0),))])
        self.assertIn("C1", res)
        self.assertEqual(res.names(), ("C1",))
        first = res["C1"]
        first.displacements[2] = (9.9,) * 6  # تغییر کپی نباید ذخیرهٔ اصلی را تغییر دهد
        second = res["C1"]
        self.assertNotEqual(second.displacements[2][1], 9.9)

    def test_unknown_combination_name_raises_clear_key_error(self):
        res = analyze_combinations(_ss_base(), _cases(), [LoadCombination("C1", (("P_mid", 1.0),))])
        with self.assertRaises(KeyError):
            res["NOPE"]


class CombinationValidationTest(unittest.TestCase):

    def _run(self, cases, combos):
        return analyze_combinations(_ss_base(), cases, combos)

    def test_duplicate_case_name_is_rejected(self):
        with self.assertRaises(ModelError):
            self._run([LoadCase("A"), LoadCase("A")], [])

    def test_duplicate_combination_name_is_rejected(self):
        with self.assertRaises(ModelError):
            self._run(_cases(), [LoadCombination("C", (("P_mid", 1.0),)), LoadCombination("C", (("Q_udl", 1.0),))])

    def test_unknown_case_reference_is_rejected(self):
        with self.assertRaises(ModelError):
            self._run(_cases(), [LoadCombination("C", (("MISSING", 1.0),))])

    def test_empty_combination_is_rejected(self):
        with self.assertRaises(ModelError):
            self._run(_cases(), [LoadCombination("C", ())])

    def test_nonfinite_factor_is_rejected(self):
        for f in (float("nan"), float("inf")):
            with self.subTest(factor=f):
                with self.assertRaises(ModelError):
                    self._run(_cases(), [LoadCombination("C", (("P_mid", f),))])

    def test_malformed_case_tuples_are_rejected(self):
        with self.assertRaises(ModelError):
            self._run([LoadCase("bad", nodal=((2, 0.0, 1.0),))], [])
        with self.assertRaises(ModelError):
            self._run([LoadCase("bad", udl=((1, 0.0, float("nan"), 0.0),))], [])


if __name__ == "__main__":
    unittest.main()
