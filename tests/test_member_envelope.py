"""پوشش نیازهای عضو و کنترل‌های طراحی فولاد با وضعیت NOT_VERIFIABLE (بدون ضابطهٔ آیین‌نامه‌ای)."""

import unittest

from structpin.services.member_envelope import STEEL_CHECKS, member_envelope
from structpin.services.space_project import SpaceProject, SpaceProjectError

L = 4.0


def two_cases(w1=1000.0, w2=2000.0):
    p = SpaceProject("env")
    p.add_material("S", E=200e9, nu=0.3)
    p.add_section("S1", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
    p.add_node("A", 0, 0, 0)
    p.add_node("B", L, 0, 0)
    p.add_member("M1", "A", "B", material="S", section="S1")
    p.set_restraint("A", ux=True, uy=True, uz=True, rx=True)
    p.set_restraint("B", uy=True, uz=True)
    p.add_load_case("LC1")
    p.add_member_udl("LC1", "M1", qz=-w1)
    p.add_load_case("LC2")
    p.add_member_udl("LC2", "M1", qz=-w2)
    return p


class EnvelopeValuesTest(unittest.TestCase):

    def test_envelope_is_governed_by_the_stronger_case_with_textbook_values(self):
        p = two_cases()
        p.analyze()
        env = member_envelope(p, "M1")
        self.assertTrue(env.complete)
        self.assertAlmostEqual(env.values["M_xz_max_abs"]["value"], 2000.0 * L * L / 8, delta=1e-6)
        self.assertEqual(env.values["M_xz_max_abs"]["case"], "LC2")
        self.assertAlmostEqual(env.values["Vz_max_abs"]["value"], 2000.0 * L / 2, delta=1e-6)
        self.assertEqual(env.values["Vz_max_abs"]["case"], "LC2")

    def test_torsion_demand_is_enveloped_with_governing_case_and_station(self):
        p = two_cases()
        p.add_load_case("TORSION")
        p.add_nodal_load("TORSION", "B", mx=1250.0)
        p.analyze()
        env = member_envelope(p, "M1")
        self.assertAlmostEqual(env.values["T_max_abs"]["value"], 1250.0, delta=1e-6)
        self.assertEqual(env.values["T_max_abs"]["case"], "TORSION")
        self.assertAlmostEqual(env.values["T_max_abs"]["x"], L, delta=1e-9)

    def test_axial_extremes_are_zero_for_pure_bending(self):
        p = two_cases()
        p.analyze()
        env = member_envelope(p, "M1")
        self.assertAlmostEqual(env.values["N_max"]["value"], 0.0, delta=1e-6)
        self.assertAlmostEqual(env.values["N_min"]["value"], 0.0, delta=1e-6)

    def test_combination_participates_in_the_envelope(self):
        p = two_cases()
        p.add_combination("C15", {"LC1": 3.0})          # 3000 N/m: stronger than LC2 (2000)
        p.analyze()
        env = member_envelope(p, "M1")
        self.assertEqual(env.values["M_xz_max_abs"]["case"], "C15")
        self.assertAlmostEqual(env.values["M_xz_max_abs"]["value"], 3000.0 * L * L / 8, delta=1e-6)


class EnvelopeRefusalTest(unittest.TestCase):

    def test_stale_result_prevents_an_envelope(self):
        p = two_cases()
        p.analyze()
        p.move_node("B", L + 0.5, 0, 0)
        env = member_envelope(p, "M1")
        self.assertFalse(env.complete)
        self.assertEqual(env.values, {})
        self.assertIn(("LC1", "stale"), env.not_verified)

    def test_unanalysed_project_prevents_an_envelope(self):
        env = member_envelope(two_cases(), "M1")
        self.assertFalse(env.complete)
        self.assertEqual({s for _n, s in env.not_verified}, {"missing"})

    def test_unknown_member_is_refused(self):
        with self.assertRaises(SpaceProjectError):
            member_envelope(two_cases(), "M9")


class SteelChecksTest(unittest.TestCase):

    def test_every_steel_design_check_is_not_verifiable_even_with_a_full_envelope(self):
        p = two_cases()
        p.analyze()
        env = member_envelope(p, "M1")
        codes = [c[0] for c in env.checks]
        self.assertEqual(codes, [c for c, _t in STEEL_CHECKS])
        for code, title, status, reason in env.checks:
            self.assertEqual(status, "NOT_VERIFIABLE")
            self.assertIn("G-29", reason)

    def test_checks_are_not_verifiable_when_envelope_is_refused(self):
        env = member_envelope(two_cases(), "M1")
        self.assertTrue(all(c[2] == "NOT_VERIFIABLE" for c in env.checks))


if __name__ == "__main__":
    unittest.main()


class AxialExtremesTest(unittest.TestCase):
    """N_min و N_max باید روی بار محوری فشاری و کششی علامت درست را نشان دهند (بار خالص محوری)."""

    def _bar(self):
        p = SpaceProject("axial")
        p.add_material("S", E=200e9, nu=0.3)
        p.add_section("S1", A=0.01, Iy=1e-4, Iz=1e-4, J=2e-4)
        p.add_node("A", 0, 0, 0)
        p.add_node("B", L, 0, 0)
        p.add_member("M1", "A", "B", material="S", section="S1")
        p.set_restraint("A", ux=True, uy=True, uz=True, rx=True, ry=True, rz=True)
        return p

    def test_compression_case_gives_negative_axial_minimum(self):
        p = self._bar()
        p.add_load_case("COMP")
        p.add_nodal_load("COMP", "B", fx=-1000.0)
        p.analyze()
        env = member_envelope(p, "M1")
        self.assertAlmostEqual(env.values["N_min"]["value"], -1000.0, delta=1e-6)
        self.assertAlmostEqual(env.values["N_max"]["value"], -1000.0, delta=1e-6)

    def test_tension_case_gives_positive_axial_maximum(self):
        p = self._bar()
        p.add_load_case("TENS")
        p.add_nodal_load("TENS", "B", fx=1000.0)
        p.analyze()
        env = member_envelope(p, "M1")
        self.assertAlmostEqual(env.values["N_max"]["value"], 1000.0, delta=1e-6)
        self.assertAlmostEqual(env.values["N_min"]["value"], 1000.0, delta=1e-6)

    def test_both_cases_give_correct_extremes_across_the_envelope(self):
        p = self._bar()
        p.add_load_case("COMP")
        p.add_nodal_load("COMP", "B", fx=-1000.0)
        p.add_load_case("TENS")
        p.add_nodal_load("TENS", "B", fx=400.0)
        p.analyze()
        env = member_envelope(p, "M1")
        self.assertAlmostEqual(env.values["N_max"]["value"], 400.0, delta=1e-6)
        self.assertEqual(env.values["N_max"]["case"], "TENS")
        self.assertAlmostEqual(env.values["N_min"]["value"], -1000.0, delta=1e-6)
        self.assertEqual(env.values["N_min"]["case"], "COMP")
